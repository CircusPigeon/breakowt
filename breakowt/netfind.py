"""Getting a friend in from somewhere else, with nothing but the standard library.

Co-op is one UDP port on the host (47474). On a home network the router drops a packet from outside unless
it's told where to send it, so a friend in another town couldn't reach you without port forwarding or a VPN.

When you host, this asks your router to forward the port to you, the way consoles do: UPnP first (most home
routers), then NAT-PMP / PCP (Apple routers and many others). If the router agrees, it also tells us your public
address, and that goes into a short join code your friend types instead of an address. Nothing here talks to any
server on the internet: the only things it sends to are your own router and, once a friend joins, your friend.

Join codes: the address and port packed into 12 letters and digits with a check letter, so a typo is caught
instead of sending you off to some stranger's address. Same-Wi-Fi codes work too (they hold your local address).
"""
from __future__ import annotations

import ipaddress
import socket
import struct
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"        # Crockford base 32: no I, L, O or U to misread
_FIX = {"I": "1", "L": "1", "O": "0", "U": "V"}
DESCRIPTION = "BREAKOWT co-op"
LEASE = 4 * 3600                                     # seconds; renewed each time you host


# ------------------------------------------------------------------------------------------------- join codes
def _checks(body: str) -> str:
    """Two check letters over the ten code letters. Odd weights in the first catch any single wrong letter;
    the second, with other weights, catches most swapped pairs."""
    s = [ALPHABET.index(ch) for ch in body]
    c1 = sum((2 * i + 1) * v for i, v in enumerate(s)) % 32
    c2 = sum(pow(3, i + 1, 32) * v for i, v in enumerate(s)) % 32
    return ALPHABET[c1] + ALPHABET[c2]


def make_code(ip: str, port: int) -> str:
    """'203.0.113.7', 47474 -> 'XXXX-XXXX-XXXX'."""
    raw = socket.inet_aton(ip) + struct.pack(">H", port)
    n = int.from_bytes(raw, "big")                   # 48 bits
    chars = []
    for _ in range(10):
        chars.append(ALPHABET[n % 32])
        n //= 32
    body = "".join(reversed(chars))
    body += _checks(body)
    return f"{body[0:4]}-{body[4:8]}-{body[8:12]}"


def read_code(s: str):
    """A join code (any case, with or without dashes or spaces) -> (ip, port), or None if it isn't one or a
    letter's wrong."""
    t = "".join(ch for ch in s.upper() if ch.isalnum())
    t = "".join(_FIX.get(ch, ch) for ch in t)
    if len(t) != 12 or any(ch not in ALPHABET for ch in t):
        return None
    if t[10:] != _checks(t[:10]):
        return None
    n = 0
    for ch in t[:10]:
        n = n * 32 + ALPHABET.index(ch)
    if n >= 1 << 48:
        return None
    raw = n.to_bytes(6, "big")
    return socket.inet_ntoa(raw[:4]), struct.unpack(">H", raw[4:])[0]


def looks_like_code(s: str) -> bool:
    t = "".join(ch for ch in s if ch.isalnum())
    return len(t) == 12 and not t.replace(".", "").isdigit()


# ------------------------------------------------------------------------------------------------- addresses
def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))           # picks the interface; nothing is sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def is_public(ip: str) -> bool:
    """A real internet address, not a home-network one or the shared kind (100.64/10) some internet providers
    hand out, which no router setting can open."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_global and a not in ipaddress.ip_network("100.64.0.0/10")


def _gateway_guesses(lip: str):
    """Where the router probably is: the system's default route on Linux, then x.x.x.1 on your network."""
    out = []
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) > 2 and parts[1] == "00000000":
                    out.append(socket.inet_ntoa(struct.pack("<L", int(parts[2], 16))))
    except OSError:
        pass
    if lip.count(".") == 3:
        out.append(lip.rsplit(".", 1)[0] + ".1")
    seen = []
    for ip in out:
        if ip not in seen and ip != "0.0.0.0":
            seen.append(ip)
    return seen


# ------------------------------------------------------------------------------------------------- UPnP
SSDP = ("239.255.255.250", 1900)
WAN_SERVICES = ("urn:schemas-upnp-org:service:WANIPConnection:2", "urn:schemas-upnp-org:service:WANIPConnection:1",
                "urn:schemas-upnp-org:service:WANPPPConnection:1")


def _ssdp_find(timeout=1.5, target=SSDP):
    """Ask the network for an internet gateway device; returns the description URLs that answered."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    s.settimeout(timeout)
    found = []
    try:
        for st in ("urn:schemas-upnp-org:device:InternetGatewayDevice:1",) + WAN_SERVICES[:2]:
            msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\n"
                   f"MX: 1\r\nST: {st}\r\n\r\n").encode()
            s.sendto(msg, target)
        while True:
            try:
                data, _ = s.recvfrom(4096)
            except (socket.timeout, OSError):
                break
            for line in data.decode("latin-1").split("\r\n"):
                if line.lower().startswith("location:"):
                    loc = line.split(":", 1)[1].strip()
                    if loc not in found:
                        found.append(loc)
    finally:
        s.close()
    return found


def _control_url(location, timeout=2.0):
    with urllib.request.urlopen(location, timeout=timeout) as r:      # the router, on your own network
        root = ET.fromstring(r.read())
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"
    base = root.findtext(f"{ns}URLBase") or location
    for svc in root.iter(f"{ns}service"):
        st = svc.findtext(f"{ns}serviceType") or ""
        if st in WAN_SERVICES:
            return urllib.parse.urljoin(base, svc.findtext(f"{ns}controlURL") or ""), st
    return None, None


def _soap(url, service, action, args, timeout=3.0):
    body = "".join(f"<{k}>{v}</{k}>" for k, v in args)
    env = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
           f'<u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body></s:Envelope>').encode()
    req = urllib.request.Request(url, data=env, headers={"Content-Type": 'text/xml; charset="utf-8"',
                                                         "SOAPAction": f'"{service}#{action}"'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return ET.fromstring(r.read())


def upnp_map(port, lip, search_target=SSDP):
    """Forward UDP port to this computer on the router; returns (public ip or "", undo function) or None."""
    for loc in _ssdp_find(target=search_target):
        try:
            url, svc = _control_url(loc)
            if not url:
                continue
            args = [("NewRemoteHost", ""), ("NewExternalPort", port), ("NewProtocol", "UDP"),
                    ("NewInternalPort", port), ("NewInternalClient", lip), ("NewEnabled", 1),
                    ("NewPortMappingDescription", DESCRIPTION)]
            try:
                _soap(url, svc, "AddPortMapping", args + [("NewLeaseDuration", LEASE)])
            except Exception:
                _soap(url, svc, "AddPortMapping", args + [("NewLeaseDuration", 0)])    # some only take 0
            ext = ""
            try:
                r = _soap(url, svc, "GetExternalIPAddress", [])
                ext = next((e.text for e in r.iter() if e.tag.endswith("NewExternalIPAddress")), "") or ""
            except Exception:
                pass

            def undo(url=url, svc=svc):
                try:
                    _soap(url, svc, "DeletePortMapping", [("NewRemoteHost", ""), ("NewExternalPort", port),
                                                          ("NewProtocol", "UDP")], timeout=1.5)
                except Exception:
                    pass
            return ext, undo
        except Exception:
            continue
    return None


# ------------------------------------------------------------------------------------------------- NAT-PMP
def natpmp_map(port, gateways, nat_port=5351, timeout=1.0):
    """The same through NAT-PMP (RFC 6886, which PCP routers answer too); returns (public ip, undo) or None."""
    for gw in gateways:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(timeout)
        try:
            s.sendto(b"\x00\x00", (gw, nat_port))
            data, _ = s.recvfrom(64)
            if len(data) < 12 or data[1] != 128 or struct.unpack(">H", data[2:4])[0] != 0:
                continue
            ext = socket.inet_ntoa(data[8:12])
            s.sendto(struct.pack(">BBHHHI", 0, 1, 0, port, port, LEASE), (gw, nat_port))
            data, _ = s.recvfrom(64)
            if len(data) < 16 or data[1] != 129 or struct.unpack(">H", data[2:4])[0] != 0:
                continue
            mapped = struct.unpack(">H", data[10:12])[0]

            def undo(gw=gw):
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    u.sendto(struct.pack(">BBHHHI", 0, 1, 0, port, 0, 0), (gw, nat_port))
                except OSError:
                    pass
                finally:
                    u.close()
            return (ext if mapped == port else f"{ext}:{mapped}"), undo
        except (socket.timeout, OSError):
            continue
        finally:
            s.close()
    return None


# ------------------------------------------------------------------------------------------------- hosting
class PortOpener:
    """Runs in the background while you host. result: None while it's trying, then a dict:
    {"code", "address", "reach": "internet" / "lan", "how", "note"}."""

    def __init__(self, port, upnp_target=SSDP, natpmp_gateways=None, natpmp_port=5351):
        self.port = port
        self.result = None
        self._undo = None
        self._args = (upnp_target, natpmp_gateways, natpmp_port)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        port = self.port
        lip = local_ip()
        upnp_target, gws, nat_port = self._args
        got, how = None, ""
        try:
            got = upnp_map(port, lip, upnp_target)
            how = "UPnP"
        except Exception:
            got = None
        if got is None:
            try:
                got = natpmp_map(port, gws if gws is not None else _gateway_guesses(lip), nat_port)
                how = "NAT-PMP"
            except Exception:
                got = None
        lan = {"code": make_code(lip, port), "address": f"{lip}:{port}", "reach": "lan", "how": ""}
        if got is None:
            lan["note"] = ("Your router didn't agree to open the co-op port, so this code works on the same "
                           "Wi-Fi only. From somewhere else: forward UDP port %d to this computer, or both use "
                           "Tailscale." % port)
            self.result = lan
            return
        ext, self._undo = got
        eport = port
        if ":" in ext:
            ext, eport = ext.split(":")[0], int(ext.split(":")[1])
        if not ext or not is_public(ext):
            lan["note"] = ("Your router opened the port, but your internet provider shares one public address "
                           "between customers, so nobody outside can reach it. Same Wi-Fi works; from somewhere "
                           "else, both use Tailscale.")
            self.result = lan
            return
        self.result = {"code": make_code(ext, eport), "address": f"{ext}:{eport}", "reach": "internet",
                       "how": how, "lan_code": lan["code"],
                       "note": "Your router opened the co-op port. This code works from anywhere."}

    def close(self):
        if self._undo is not None:
            u, self._undo = self._undo, None
            threading.Thread(target=u, daemon=True).start()
