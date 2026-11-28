import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from ivr.gapgpt import GapGPTClient, GapGPTError, parse_analysis


class ParseAnalysisTests(unittest.TestCase):
    def test_clear_order(self):
        r = parse_analysis('{"clear": true, "title": "سفارش دو پیتزا", "summary": "دو پیتزا",'
                           ' "items": ["پیتزا x2"], "amount": 300000}')
        self.assertTrue(r["clear"])
        self.assertEqual(r["title"], "سفارش دو پیتزا")
        self.assertEqual(r["amount"], 300000)

    def test_markdown_fence(self):
        r = parse_analysis('```json\n{"clear": true, "title": "t"}\n```')
        self.assertTrue(r["clear"])

    def test_clear_without_title_is_unclear(self):
        self.assertFalse(parse_analysis('{"clear": true, "title": ""}')["clear"])

    def test_garbage_is_unclear(self):
        for raw in ("", "hello", "{bad json", None, "[1,2]"):
            self.assertFalse(parse_analysis(raw)["clear"])

    def test_bad_amount_ignored(self):
        self.assertIsNone(parse_analysis('{"clear": true, "title": "t", "amount": "abc"}')["amount"])
        self.assertIsNone(parse_analysis('{"clear": true, "title": "t", "amount": -5}')["amount"])


def make_server(handler):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            status, ctype, body = handler(self.path, self.rfile.read(n))
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def handler(path, body):
            self.calls.append((path, body))
            if path == "/v1/audio/transcriptions":
                return 200, "application/json", json.dumps({"text": " دو تا پیتزا میخوام "}).encode()
            if path == "/v1/chat/completions":
                content = json.dumps({"clear": True, "title": "دو پیتزا", "items": ["پیتزا"]})
                return 200, "application/json", json.dumps(
                    {"choices": [{"message": {"content": content}}]}).encode()
            if path == "/v1/audio/speech":
                return 200, "audio/mpeg", b"ID3fake"
            return 404, "text/plain", b"nope"

        self.srv = make_server(handler)
        self.c = GapGPTClient("http://127.0.0.1:%d/v1" % self.srv.server_port, "k")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def test_transcribe_sends_model_and_file(self):
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"RIFFdata")
        try:
            self.assertEqual(self.c.transcribe(f.name), "دو تا پیتزا میخوام")
        finally:
            os.unlink(f.name)
        body = self.calls[0][1]
        self.assertIn(b"gapgpt/whisper-1", body)
        self.assertIn(b"RIFFdata", body)

    def test_analyze_order(self):
        r = self.c.analyze_order("دو تا پیتزا میخوام")
        self.assertTrue(r["clear"])
        sent = json.loads(self.calls[0][1])
        self.assertEqual(sent["model"], "gpt-6-luna")

    def test_empty_transcript_skips_llm(self):
        self.assertFalse(self.c.analyze_order("  ")["clear"])
        self.assertEqual(self.calls, [])

    def test_synthesize_writes_file(self):
        out = os.path.join(tempfile.mkdtemp(), "o.mp3")
        self.c.synthesize("سلام", out)
        self.assertEqual(open(out, "rb").read(), b"ID3fake")

    def test_http_error_raises(self):
        c = GapGPTClient("http://127.0.0.1:%d/wrong" % self.srv.server_port, "k")
        with self.assertRaises(GapGPTError):
            c.analyze_order("سفارش من یک چای است")


if __name__ == "__main__":
    unittest.main()
