"""Getting a friend in from somewhere else, with nothing but the standard library.

Co-op is one UDP port on the host (47474). On a home network the router drops a packet from outside unless
it's told where to send it, so a friend in another town couldn't reach you without port forwarding or a VPN.

When you host, this asks your router to forward the port to you, the way consoles do: UPnP first (most home
routers), then NAT-PMP / PCP (Apple routers and many others). If the router agrees, it also tells us your public
address, and that goes into a short join code your friend types instead of an address. Nothing here talks to any
server on the internet: the only things it sends to are your own router and, once a friend joins, your friend.

Join codes are as short as what they have to hold. Friends on the same Wi-Fi get four letters (K7QM): the end of your
address, since they're on the same network. From anywhere else it takes seven (7K2-Q9XM): your whole public address.
Only a port that isn't ours needs the long kind, twelve. Most typos are caught; one that isn't finds nobody at home.
"""
from __future__ import annotations

import ipaddress
import os
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .netproto import DEFAULT_PORT

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"        # Crockford base 32: no I, L, O or U to misread
_FIX = {"I": "1", "L": "1", "O": "0", "U": "V"}
DESCRIPTION = "BREAKOWT co-op"
LEASE = 4 * 3600                                     # seconds; renewed each time you host


def this_computer_only() -> bool:
    """BREAKOWT_NET_LOCAL=1 (the test tools set it): host where only this computer can join, and leave the router
    alone. A test run has no business opening ports on somebody's home network."""
    return os.environ.get("BREAKOWT_NET_LOCAL") == "1"


# ------------------------------------------------------------------------------------------------- join codes
SHORT, FAR, LONG = 4, 7, 12                          # how many letters: the same Wi-Fi, anywhere, and any port


def _stir(n: int, bits: int, back=False) -> int:
    """Shuffle a number so that one wrong letter changes all of it, and so that a code doesn't start with the same
    letters for everybody. back: undo it."""
    mask, mul, half = (1 << bits) - 1, 0x9E3779B1, (bits + 1) // 2
    if back:
        mul = pow(mul, -1, 1 << bits)
    for _ in range(2):                  # (twice: once left a wrong first letter nowhere near the check at the other end)
        if back:
            n = (n ^ n >> half) * mul & mask
        else:
            n = n * mul & mask
            n ^= n >> half
    return n


def _letters(n: int, count: int) -> str:
    return "".join(ALPHABET[n >> 5 * k & 31] for k in reversed(range(count)))


def _number(t: str) -> int:
    n = 0
    for ch in t:
        n = n * 32 + ALPHABET.index(ch)
    return n


def _family(ip: str):
    """The first half of a home network's address, as the short code has it: 0 is 192.168, 1 is 10.0, and 3 is whatever
    yours starts with (2 is nothing, so it's a typo)."""
    return {"192.168": 0, "10.0": 1}.get(ip.rsplit(".", 2)[0], 3)


def _checks(body: str) -> str:
    """Two check letters over the ten code letters. Odd weights in the first catch any single wrong letter;
    the second, with other weights, catches most swapped pairs."""
    s = [ALPHABET.index(ch) for ch in body]
    c1 = sum((2 * i + 1) * v for i, v in enumerate(s)) % 32
    c2 = sum(pow(3, i + 1, 32) * v for i, v in enumerate(s)) % 32
    return ALPHABET[c1] + ALPHABET[c2]


def make_code(ip: str, port: int, near=False) -> str:
    """'203.0.113.7', 47474 -> 'XXX-XXXX'; near (for somebody on the same Wi-Fi) -> 'XXXX'."""
    addr = int.from_bytes(socket.inet_aton(ip), "big")
    if port == DEFAULT_PORT and near:
        return _letters(_stir((addr & 0xFFFF) << 4 | _family(ip) << 2, 20), SHORT)
    if port == DEFAULT_PORT:
        t = _letters(_stir(addr << 3, 35), FAR)
        return f"{t[:3]}-{t[3:]}"
    body = _letters(addr << 16 | port, 10)
    body += _checks(body)
    return f"{body[0:4]}-{body[4:8]}-{body[8:12]}"


def read_code(s: str, mine: str = ""):
    """A join code (any case, with or without dashes or spaces) -> (ip, port), or None if it isn't one or a
    letter's wrong. mine: this computer's own address, if it isn't to be looked up (a short code can lean on it)."""
    t = "".join(ch for ch in s.upper() if ch.isalnum())
    t = "".join(_FIX.get(ch, ch) for ch in t)
    if any(ch not in ALPHABET for ch in t):
        return None
    if len(t) == SHORT:
        n = _stir(_number(t), 20, back=True)
        family = n >> 2 & 3
        if n & 3 or family == 2:
            return None
        start = {0: "192.168", 1: "10.0"}.get(family) or (mine or local_ip()).rsplit(".", 2)[0]
        return f"{start}.{n >> 12}.{n >> 4 & 255}", DEFAULT_PORT
    if len(t) == FAR:
        n = _stir(_number(t), 35, back=True)
        return None if n & 7 else (socket.inet_ntoa((n >> 3).to_bytes(4, "big")), DEFAULT_PORT)
    if len(t) != LONG or t[10:] != _checks(t[:10]):
        return None
    n = _number(t[:10])
    if n >= 1 << 48:
        return None
    raw = n.to_bytes(6, "big")
    return socket.inet_ntoa(raw[:4]), struct.unpack(">H", raw[4:])[0]


def looks_like_code(s: str) -> bool:
    """Rather than an address (those have dots in them)."""
    return "." not in s and ":" not in s and sum(ch.isalnum() for ch in s) in (SHORT, FAR, LONG)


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


def upnp_map(port, lip, search_target=SSDP, go=lambda: True):
    """Forward UDP port to this computer on the router; returns (public ip or "", undo function) or None.
    go: asked right before each request to open the port; False (you've stopped hosting) means don't."""
    for loc in _ssdp_find(target=search_target):
        try:
            url, svc = _control_url(loc)
            if not url:
                continue
            args = [("NewRemoteHost", ""), ("NewExternalPort", port), ("NewProtocol", "UDP"),
                    ("NewInternalPort", port), ("NewInternalClient", lip), ("NewEnabled", 1),
                    ("NewPortMappingDescription", DESCRIPTION)]

            def undo(url=url, svc=svc):
                try:
                    _soap(url, svc, "DeletePortMapping", [("NewRemoteHost", ""), ("NewExternalPort", port),
                                                          ("NewProtocol", "UDP")], timeout=1.5)
                except Exception:
                    pass
            if not go():
                return None
            opened = unsure = False
            for lease in (LEASE, 0):                # some routers only take 0 (for good)
                try:
                    _soap(url, svc, "AddPortMapping", args + [("NewLeaseDuration", lease)])
                    opened = True
                    break
                except urllib.error.HTTPError:
                    pass                # a plain no (it may be another computer's forward: leave that alone)
                except Exception:
                    unsure = True       # no answer isn't a no: it may have opened it all the same
                if not go():
                    break
            if not opened:
                if unsure:
                    undo()
                continue
            ext = ""
            try:
                r = _soap(url, svc, "GetExternalIPAddress", [])
                ext = next((e.text for e in r.iter() if e.tag.endswith("NewExternalIPAddress")), "") or ""
            except Exception:
                pass
            return ext, undo
        except Exception:
            continue
    return None


# ------------------------------------------------------------------------------------------------- NAT-PMP
def natpmp_map(port, gateways, nat_port=5351, timeout=1.0, go=lambda: True):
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

            def undo(gw=gw):
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    u.sendto(struct.pack(">BBHHHI", 0, 1, 0, port, 0, 0), (gw, nat_port))
                except OSError:
                    pass
                finally:
                    u.close()
            if not go():
                return None
            s.sendto(struct.pack(">BBHHHI", 0, 1, 0, port, port, LEASE), (gw, nat_port))
            try:
                data, _ = s.recvfrom(64)
            except OSError:
                undo()                  # no answer isn't a no: it may have opened it all the same
                continue
            if len(data) < 16 or data[1] != 129 or struct.unpack(">H", data[2:4])[0] != 0:
                continue
            mapped = struct.unpack(">H", data[10:12])[0]
            return (ext if mapped == port else f"{ext}:{mapped}"), undo
        except (socket.timeout, OSError):
            continue
        finally:
            s.close()
    return None


# ------------------------------------------------------------------------------------------------- hosting
class PortOpener:
    """Runs in the background while you host. result: None while it's trying, then a dict:
    {"code", "address", "reach": "internet" / "lan", "how", "note"}.

    close() always leaves the port shut, whenever it comes: before the router's been asked (it never is), while
    it's answering (the forward comes straight off again) or after. Hosting again right away is safe too: an old
    opener only ever takes off a forward that's still its own."""

    _lock = threading.Lock()        # guards every opener's _asked / _closed and _owner
    _owner: dict = {}               # port -> the opener whose forward is on the router now
    _live: set = set()              # openers that may still have something on the router

    def __init__(self, port, upnp_target=SSDP, natpmp_gateways=None, natpmp_port=5351):
        self.port = port
        self.result = None
        self._undo = None
        self._closed = False
        self._asked = False             # the router's been asked to open the port, so it may be open
        self._ready = False             # it's answered, one way or the other
        self._shut = threading.Event()  # nothing of ours is left on the router
        if this_computer_only():
            lip = local_ip()
            self.result = {"code": make_code(lip, port, near=True), "address": f"{lip}:{port}", "reach": "lan", "how": "",
                           "note": "BREAKOWT_NET_LOCAL: this computer only, the router wasn't asked."}
            self._ready = True
            return
        self._args = (upnp_target, natpmp_gateways, natpmp_port)
        with self._lock:
            self._live.add(self)
        threading.Thread(target=self._run, daemon=True).start()

    def _go(self):
        """About to ask the router: not if you've stopped hosting, and not while the last game's forward is still
        coming off (its "close" could land after our "open" and shut us out)."""
        with self._lock:
            last = self._owner.get(self.port)
        if last is not None and last is not self and last._closed:
            last._shut.wait(4.0)
        with self._lock:
            if self._closed:
                return False
            self._asked = True
            self._owner[self.port] = self
            return True

    def _run(self):
        try:
            self._ask()
        finally:
            with self._lock:
                late = self._closed     # close() came while the router was still answering: it's ours to undo
                self._ready = True
            if late:
                self._take_off()

    def _take_off(self):
        with self._lock:
            u, self._undo = self._undo, None
            mine = self._owner.get(self.port) is self
        try:
            if u is not None and mine:
                u()
        finally:
            with self._lock:
                if self._owner.get(self.port) is self:
                    del self._owner[self.port]
                self._live.discard(self)
            self._shut.set()

    def _ask(self):
        port = self.port
        lip = local_ip()
        upnp_target, gws, nat_port = self._args
        got, how = None, ""
        try:
            got = upnp_map(port, lip, upnp_target, go=self._go)
            how = "UPnP"
        except Exception:
            got = None
        if got is None:
            try:
                got = natpmp_map(port, gws if gws is not None else _gateway_guesses(lip), nat_port,
                                 go=self._go)
                how = "NAT-PMP"
            except Exception:
                got = None
        lan = {"code": make_code(lip, port, near=True), "address": f"{lip}:{port}", "reach": "lan", "how": ""}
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
        """Take the port forward off the router again, in the background."""
        with self._lock:
            first, self._closed = not self._closed, True
            ready = self._ready
        if first and ready:
            threading.Thread(target=self._take_off, daemon=True).start()

    @classmethod
    def close_all(cls, wait):
        """The program's ending, and the background work with it: close every opener (one you'd just stopped
        hosting with may still be at it) and give the router up to `wait` seconds to answer. Not hosting, or
        the router not asked yet: no wait at all."""
        with cls._lock:
            live = list(cls._live)
        for op in live:
            op.close()
        end = time.monotonic() + wait
        for op in live:
            if op._asked:
                op._shut.wait(max(0.0, end - time.monotonic()))
