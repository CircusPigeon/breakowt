"""Tests for joining from somewhere else (breakowt/netfind.py): join codes, and asking a router to forward the
co-op port, against a fake router on localhost (UPnP: an SSDP answer, a description page and SOAP calls;
NAT-PMP: the UDP protocol). No game engine and no real network needed:  python -m unittest tools.test_netfind"""
import socket
import struct
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt import netfind, netproto  # noqa: E402


class FakeUPnPRouter:
    """Answers an SSDP search with its description page, and takes AddPortMapping / GetExternalIPAddress /
    DeletePortMapping over SOAP, remembering what it was asked."""

    def __init__(self, external="203.0.113.7", refuse_lease=False):
        self.external = external
        self.refuse_lease = refuse_lease
        self.calls = []
        router = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                port = self.server.server_address[1]
                xml = (f'<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0">'
                       f'<URLBase>http://127.0.0.1:{port}/</URLBase><device><deviceList><device><deviceList><device>'
                       '<serviceList><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>'
                       '<controlURL>/ctl/IPConn</controlURL></service></serviceList>'
                       '</device></deviceList></device></deviceList></device></root>').encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/xml")
                self.end_headers()
                self.wfile.write(xml)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode()
                action = self.headers["SOAPAction"].strip('"').split("#")[1]
                router.calls.append((action, body))
                if action == "AddPortMapping" and router.refuse_lease and "<NewLeaseDuration>0<" not in body:
                    self.send_response(500)
                    self.end_headers()
                    return
                out = ""
                if action == "GetExternalIPAddress":
                    out = f"<NewExternalIPAddress>{router.external}</NewExternalIPAddress>"
                resp = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                        f'<s:Body><u:{action}Response xmlns:u="x">{out}</u:{action}Response></s:Body></s:Envelope>')
                self.send_response(200)
                self.end_headers()
                self.wfile.write(resp.encode())

        self.http = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.ssdp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.ssdp.bind(("127.0.0.1", 0))
        self.ssdp.settimeout(0.2)
        self.running = True
        threading.Thread(target=self._answer, daemon=True).start()

    @property
    def search_target(self):
        return self.ssdp.getsockname()

    def _answer(self):
        while self.running:
            try:
                data, addr = self.ssdp.recvfrom(2048)
            except (socket.timeout, OSError):
                continue
            if b"M-SEARCH" in data:
                loc = f"http://127.0.0.1:{self.http.server_address[1]}/desc.xml"
                self.ssdp.sendto(("HTTP/1.1 200 OK\r\nST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n"
                                  f"LOCATION: {loc}\r\n\r\n").encode(), addr)

    def close(self):
        self.running = False
        self.http.shutdown()
        self.ssdp.close()


class FakeNatPmpRouter:
    def __init__(self, external="198.51.100.9"):
        self.external = external
        self.maps = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.2)
        self.running = True
        threading.Thread(target=self._answer, daemon=True).start()

    def _answer(self):
        while self.running:
            try:
                data, addr = self.sock.recvfrom(64)
            except (socket.timeout, OSError):
                continue
            if data[:2] == b"\x00\x00":
                self.sock.sendto(struct.pack(">BBHI", 0, 128, 0, 1) + socket.inet_aton(self.external), addr)
            elif data[:2] == b"\x00\x01":
                _, _, _, inner, ext, life = struct.unpack(">BBHHHI", data[:12])
                self.maps.append((inner, ext, life))
                self.sock.sendto(struct.pack(">BBHIHHI", 0, 129, 0, 1, inner, ext, life), addr)

    def close(self):
        self.running = False
        self.sock.close()


def wait(opener, secs=8.0):
    t0 = time.time()
    while opener.result is None and time.time() - t0 < secs:
        time.sleep(0.05)
    return opener.result


NO_UPNP = ("127.0.0.1", 9)      # nothing answers there: the UPnP search finds no router


class JoinCodeTests(unittest.TestCase):
    def test_round_trip(self):
        for ip, port in (("203.0.113.7", 47474), ("192.168.1.20", 47474), ("10.0.0.5", 50000), ("1.2.3.4", 1)):
            code = netfind.make_code(ip, port)
            self.assertRegex(code, r"^[0-9A-Z]{4}-[0-9A-Z]{4}-[0-9A-Z]{4}$")
            self.assertEqual(netfind.read_code(code), (ip, port))
            self.assertEqual(netfind.read_code(code.lower().replace("-", " ")), (ip, port))

    def test_misread_letters(self):
        code = netfind.make_code("203.0.113.7", 47474)
        self.assertEqual(netfind.read_code(code.replace("1", "I").replace("0", "O")), ("203.0.113.7", 47474))

    def test_a_typo_is_caught(self):
        code = netfind.make_code("203.0.113.7", 47474).replace("-", "")
        caught = 0
        for i in range(12):
            for ch in "0123456789ABCDEFGHJKMNPQRSTVWXYZ":
                if ch == code[i]:
                    continue
                bad = code[:i] + ch + code[i + 1:]
                caught += netfind.read_code(bad) is None
        self.assertEqual(caught, 12 * 31)          # every single wrong letter is caught

    def test_addresses_still_work(self):
        self.assertFalse(netfind.looks_like_code("192.168.1.20"))
        self.assertFalse(netfind.looks_like_code("192.168.1.20:47474"))
        self.assertTrue(netfind.looks_like_code(netfind.make_code("203.0.113.7", 47474)))

    def test_public_addresses(self):
        self.assertTrue(netfind.is_public("8.8.8.8"))
        self.assertFalse(netfind.is_public("192.168.1.1"))
        self.assertFalse(netfind.is_public("100.72.1.2"))     # shared by an internet provider (CGNAT)


class PortOpenerTests(unittest.TestCase):
    def setUp(self):
        self._orig = netfind.is_public
        netfind.is_public = lambda ip: ip.startswith(("203.0.113.", "198.51.100."))     # stand-ins for real ones

    def tearDown(self):
        netfind.is_public = self._orig

    def test_upnp(self):
        r = FakeUPnPRouter()
        try:
            op = netfind.PortOpener(47474, upnp_target=r.search_target, natpmp_gateways=[])
            res = wait(op)
            self.assertIsNotNone(res)
            self.assertEqual(res["reach"], "internet")
            self.assertEqual(res["how"], "UPnP")
            self.assertEqual(netfind.read_code(res["code"]), ("203.0.113.7", 47474))
            add = [b for a, b in r.calls if a == "AddPortMapping"][0]
            self.assertIn("<NewProtocol>UDP</NewProtocol>", add)
            self.assertIn("<NewExternalPort>47474</NewExternalPort>", add)
            self.assertIn(f"<NewInternalClient>{netfind.local_ip()}</NewInternalClient>", add)
            op.close()
            time.sleep(0.5)
            self.assertIn("DeletePortMapping", [a for a, _ in r.calls])
        finally:
            r.close()

    def test_upnp_that_only_takes_permanent_leases(self):
        r = FakeUPnPRouter(refuse_lease=True)
        try:
            res = wait(netfind.PortOpener(47474, upnp_target=r.search_target, natpmp_gateways=[]))
            self.assertEqual(res["reach"], "internet")
        finally:
            r.close()

    def test_natpmp(self):
        r = FakeNatPmpRouter()
        try:
            op = netfind.PortOpener(47474, upnp_target=NO_UPNP, natpmp_gateways=["127.0.0.1"],
                                    natpmp_port=r.sock.getsockname()[1])
            res = wait(op)
            self.assertEqual(res["reach"], "internet")
            self.assertEqual(res["how"], "NAT-PMP")
            self.assertEqual(netfind.read_code(res["code"]), ("198.51.100.9", 47474))
            self.assertEqual(r.maps[0][:2], (47474, 47474))
            op.close()
            time.sleep(0.3)
            self.assertEqual(r.maps[-1][2], 0)      # lifetime 0: the mapping's taken off again
        finally:
            r.close()

    def test_shared_address_from_the_provider(self):
        r = FakeUPnPRouter(external="100.72.1.2")
        try:
            res = wait(netfind.PortOpener(47474, upnp_target=r.search_target, natpmp_gateways=[]))
            self.assertEqual(res["reach"], "lan")
            self.assertIn("Tailscale", res["note"])
        finally:
            r.close()

    def test_no_router_help(self):
        res = wait(netfind.PortOpener(47474, upnp_target=NO_UPNP, natpmp_gateways=[]))
        self.assertEqual(res["reach"], "lan")
        self.assertEqual(netfind.read_code(res["code"]), (netfind.local_ip(), 47474))

    def test_joining_by_code(self):
        """A host, and a guest that joins with the host's (same-machine) join code instead of an address."""
        host = netproto.NetCore("host", ("127.0.0.1", 0), name="host")
        port = host.sock.getsockname()[1]
        code = netfind.make_code("127.0.0.1", port)
        guest = netproto.NetCore("join", netfind.read_code(code), name="guest")
        try:
            for _ in range(40):
                host.poll()
                guest.poll()
                time.sleep(0.03)
                if guest.connected:
                    break
            self.assertTrue(guest.connected)
        finally:
            host.close()
            guest.close()


if __name__ == "__main__":
    unittest.main()
