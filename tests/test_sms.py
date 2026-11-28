import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from ivr.sms import SmsClient, SmsError, generate_tracking_code, normalize_mobile


class HelperTests(unittest.TestCase):
    def test_tracking_code_shape(self):
        codes = {generate_tracking_code() for _ in range(50)}
        self.assertTrue(all(len(c) == 6 and c.isdigit() for c in codes))
        self.assertGreater(len(codes), 1)

    def test_normalize_mobile(self):
        for raw in ("09121234567", "+989121234567", "00989121234567", "9121234567", "0912 123 4567"):
            self.assertEqual(normalize_mobile(raw), "09121234567", raw)
        for raw in ("02188776655", "", None, "anonymous", "12345"):
            self.assertIsNone(normalize_mobile(raw), raw)


def server(status=200, body=None):
    seen = []
    body = {"status": 1, "message": "ok"} if body is None else body

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            seen.append((self.path, dict(self.headers), json.loads(self.rfile.read(n))))
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


class SmsClientTests(unittest.TestCase):
    def test_bulk_mode(self):
        srv, seen = server()
        c = SmsClient("key", "30001234", "http://127.0.0.1:%d" % srv.server_port)
        self.assertTrue(c.send_tracking_code("+989121234567", "123456"))
        path, headers, body = seen[0]
        self.assertEqual(path, "/v1/send/bulk")
        self.assertEqual(headers["X-Api-Key"], "key")
        self.assertEqual(body["mobiles"], ["09121234567"])
        self.assertIn("123456", body["messageText"])
        srv.shutdown()

    def test_verify_mode(self):
        srv, seen = server()
        c = SmsClient("key", base_url="http://127.0.0.1:%d" % srv.server_port, template_id="77")
        c.send_tracking_code("09121234567", "654321")
        path, _, body = seen[0]
        self.assertEqual(path, "/v1/send/verify")
        self.assertEqual(body["templateId"], 77)
        self.assertEqual(body["parameters"], [{"name": "CODE", "value": "654321"}])
        srv.shutdown()

    def test_landline_is_skipped_without_request(self):
        srv, seen = server()
        c = SmsClient("key", "1", "http://127.0.0.1:%d" % srv.server_port)
        self.assertFalse(c.send_tracking_code("02188776655", "111111"))
        self.assertEqual(seen, [])
        srv.shutdown()

    def test_rejected_status_raises(self):
        srv, _ = server(body={"status": 0, "message": "bad line"})
        c = SmsClient("key", "1", "http://127.0.0.1:%d" % srv.server_port)
        with self.assertRaises(SmsError):
            c.send_tracking_code("09121234567", "111111")
        srv.shutdown()

    def test_http_error_raises(self):
        srv, _ = server(status=401, body={"message": "unauthorized"})
        c = SmsClient("bad", "1", "http://127.0.0.1:%d" % srv.server_port)
        with self.assertRaises(SmsError):
            c.send_tracking_code("09121234567", "111111")
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()
