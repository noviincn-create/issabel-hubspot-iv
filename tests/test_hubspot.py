import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from ivr.hubspot import HubSpotClient, HubSpotError


def make_server(responses):
    """responses: list of (status, body_dict); records requests in .seen."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            seen.append((self.path, dict(self.headers), json.loads(self.rfile.read(n))))
            status, body = responses[min(len(seen) - 1, len(responses) - 1)]
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


class HubSpotTests(unittest.TestCase):
    def client(self, srv, **kw):
        return HubSpotClient("http://127.0.0.1:%d" % srv.server_port, "tok",
                             dealstage="stage1", retries=kw.pop("retries", 2), **kw)

    def test_create_deal_ok(self):
        srv, seen = make_server([(201, {"id": "123"})])
        c = self.client(srv)
        self.assertEqual(c.create_deal("سفارش تست", "توضیح", amount=5000), "123")
        path, headers, body = seen[0]
        self.assertEqual(path, "/crm/objects/2026-09/0-3")
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(body["properties"]["dealname"], "سفارش تست")
        self.assertEqual(body["properties"]["dealstage"], "stage1")
        self.assertEqual(body["properties"]["amount"], "5000")
        srv.shutdown()

    def test_retry_on_500_then_ok(self):
        srv, seen = make_server([(500, {}), (201, {"id": "9"})])
        c = self.client(srv)
        import ivr.hubspot as m
        m.time.sleep = lambda s: None
        self.assertEqual(c.create_deal("x"), "9")
        self.assertEqual(len(seen), 2)
        srv.shutdown()

    def test_no_retry_on_400(self):
        srv, seen = make_server([(400, {"message": "bad"})])
        c = self.client(srv)
        with self.assertRaises(HubSpotError):
            c.create_deal("x")
        self.assertEqual(len(seen), 1)
        srv.shutdown()

    def test_empty_title_rejected(self):
        c = HubSpotClient("http://x", "t")
        with self.assertRaises(HubSpotError):
            c.create_deal("")


if __name__ == "__main__":
    unittest.main()
