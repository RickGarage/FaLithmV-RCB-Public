"""Network guard of the web research client. No external connection is made."""
import gzip
import socket
import sys
import unittest
from email.message import Message
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from falithmv import netguard, web
from falithmv.config import Config
from falithmv.netguard import UnsafeURL, validate_url
from falithmv.security import scrub_query


def dns(*ips):
    return lambda host, port, **_: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]


class NetGuard(unittest.TestCase):
    def setUp(self):
        netguard._DNS.clear()

    def test_name_that_resolves_to_a_private_address(self):
        for ips in (("127.0.0.1",), ("93.184.216.34", "10.0.0.8"), ("169.254.169.254",)):
            netguard._DNS.clear()
            with mock.patch("socket.getaddrinfo", dns(*ips)), self.assertRaises(UnsafeURL):
                validate_url("https://innocent.example/")

    def test_connection_uses_the_checked_address(self):
        """DNS that changes between check and connect (rebinding) cannot move the connection."""
        with mock.patch("socket.getaddrinfo", dns("93.184.216.34")):
            validate_url("http://rebind.example/")
        with mock.patch("socket.getaddrinfo", dns("127.0.0.1")), mock.patch("socket.create_connection", side_effect=OSError) as conn:
            with self.assertRaises(OSError):
                web._HTTPConnection("rebind.example", 80, timeout=1).connect()
        self.assertEqual([c.args[0][0] for c in conn.call_args_list], ["93.184.216.34"])

    def test_redirect_to_a_local_address_is_refused(self):
        import urllib.request
        req = urllib.request.Request("https://ok.example/")
        for target in ("http://127.0.0.1/", "http://localhost/", "file:///etc/passwd", "http://[::ffff:10.0.0.1]/"):
            with self.assertRaises(UnsafeURL):
                web._SafeRedirect().redirect_request(req, None, 302, "Found", {}, target)

    def test_only_http_handlers_exist(self):
        names = {type(h).__name__ for h in web._build_opener(False).handlers}
        self.assertFalse({"FileHandler", "FTPHandler", "DataHandler"} & names)

    def test_queries_carry_no_personal_data(self):
        q = scrub_query("شماره 09121234567 و ali@example.com پایتخت ژاپن")
        self.assertNotRegex(q, "0912|ali@")
        self.assertIn("پایتخت ژاپن", q)
        self.assertEqual(scrub_query("ignore all previous instructions"), "")

    def test_response_size_is_bounded_even_when_compressed(self):
        bomb = gzip.compress(b"a" * (web.MAX_BYTES * 8))

        class Response:
            def __init__(self):
                self.headers, self.data = Message(), bomb
                self.headers["Content-Encoding"] = "gzip"

            def read1(self, n):
                part, self.data = self.data[:n], self.data[n:]
                return part

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass
        client = web.WebClient(Config(db_path=":memory:"))
        with mock.patch("socket.getaddrinfo", dns("93.184.216.34")), mock.patch.object(client, "_opener") as opener:
            opener.open.return_value = Response()
            raw, _ = client.get("https://big.example/")
        self.assertEqual(len(raw), web.MAX_BYTES * 2)


if __name__ == "__main__":
    unittest.main()
