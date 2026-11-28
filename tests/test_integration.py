"""End-to-end: run the real AGI script as a subprocess.

A fake "Asterisk" drives the AGI protocol over stdin/stdout, while mock GapGPT and HubSpot HTTP
servers answer the real HTTP clients. Needs ffmpeg (real mp3 -> wav conversion); skipped otherwise.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from ivr.tracking import spell_digits

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HAVE_FFMPEG = shutil.which("ffmpeg") is not None


def make_mp3(path):
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                           "sine=frequency=440:duration=1", path])


class Mock:
    """Mock GapGPT + HubSpot on one local port."""

    def __init__(self, mp3_bytes, analysis, stt_text="دو تا پیتزا پپرونی میخوام"):
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests.append((self.path, dict(self.headers), body))
                if self.path == "/v1/audio/transcriptions":
                    self._send(200, "application/json", json.dumps({"text": stt_text}).encode())
                elif self.path == "/v1/chat/completions":
                    reply = {"choices": [{"message": {"content": json.dumps(analysis)}}]}
                    self._send(200, "application/json", json.dumps(reply).encode())
                elif self.path == "/v1/audio/speech":
                    self._send(200, "audio/mpeg", mp3_bytes)
                elif self.path == "/crm/objects/2026-09/0-3":
                    self._send(201, "application/json", json.dumps({"id": "777"}).encode())
                else:
                    self._send(404, "text/plain", b"no")

            def _send(self, status, ctype, body):
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def bodies(self, path):
        return [json.loads(b) for p, _, b in self.requests if p == path]


def run_call(config_path, digits=("1",)):
    """Play Asterisk: run the AGI script and answer its commands. Returns (played, vars, files)."""
    env = dict(os.environ, IVR_CONFIG=config_path)
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "agi", "ivr_order.py")],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                            universal_newlines=True)
    proc.stdin.write("agi_request: ivr_order.py\nagi_callerid: 09121234567\n\n")
    proc.stdin.flush()
    digits, played, variables, confirm_files = list(digits), [], {}, []
    while True:
        line = proc.stdout.readline()
        if not line:
            break
        cmd = line.strip()
        reply = "200 result=0"
        if cmd.startswith("STREAM FILE"):
            path = re.match(r'STREAM FILE "([^"]*)" "([^"]*)"', cmd).group(1)
            name = os.path.basename(path)
            played.append(name)
            if name.endswith("-confirm"):
                wav = path + ".wav"
                confirm_files.append((os.path.exists(wav), os.path.getsize(wav) if os.path.exists(wav) else 0))
            if name == "menu" and digits:
                reply = "200 result=%d endpos=0" % ord(digits.pop(0))
        elif cmd.startswith("RECORD FILE"):
            base = re.match(r'RECORD FILE "([^"]*)"', cmd).group(1)
            with open(base + ".wav", "wb") as f:
                f.write(b"\0" * 20000)
            played.append("<record>")
            reply = "200 result=35 (dtmf) endpos=20000"
        elif cmd.startswith("SET VARIABLE"):
            m = re.match(r'SET VARIABLE (\S+) "(.*)"', cmd)
            variables[m.group(1)] = m.group(2)
            reply = "200 result=1"
        proc.stdin.write(reply + "\n")
        proc.stdin.flush()
    proc.stdin.close()
    proc.wait(timeout=20)
    return played, variables, confirm_files, proc.returncode


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not installed")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        mp3 = os.path.join(self.tmp, "t.mp3")
        make_mp3(mp3)
        self.mp3_bytes = open(mp3, "rb").read()
        self.mocks = []

    def tearDown(self):
        for m in self.mocks:
            m.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def config(self, mock):
        work, failed = os.path.join(self.tmp, "work"), os.path.join(self.tmp, "failed")
        os.makedirs(work)
        path = os.path.join(self.tmp, "config.ini")
        with open(path, "w", encoding="utf-8") as f:
            f.write("""[gapgpt]
base_url = http://127.0.0.1:%d/v1
api_key = test-key
[hubspot]
base_url = http://127.0.0.1:%d
token = hs-token
pipeline = default
dealstage = appointmentscheduled
[ivr]
prompts_dir = /prompts
work_dir = %s
failed_dir = %s
operator_extension = 101
log_file = %s
""" % (mock.port, mock.port, work, failed, os.path.join(self.tmp, "ivr.log")))
        return path

    def start(self, analysis):
        mock = Mock(self.mp3_bytes, analysis)
        self.mocks.append(mock)
        return mock, self.config(mock)

    def test_full_order_call(self):
        mock, cfg = self.start({"clear": True, "title": "دو پیتزا", "summary": "دو پیتزا پپرونی",
                                "items": ["پیتزا x2"], "amount": 300000})
        played, variables, confirm_files, rc = run_call(cfg)

        self.assertEqual(rc, 0)
        self.assertEqual(variables.get("IVR_RESULT"), "DONE")
        self.assertEqual(played[:4], ["menu", "welcome", "<record>", "please_wait"])

        # HubSpot got exactly one Deal with auth, pipeline/stage and the tracking code
        deals = mock.bodies("/crm/objects/2026-09/0-3")
        self.assertEqual(len(deals), 1)
        props = deals[0]["properties"]
        self.assertEqual(props["dealname"], "دو پیتزا")
        self.assertEqual(props["pipeline"], "default")
        self.assertEqual(props["dealstage"], "appointmentscheduled")
        self.assertEqual(props["amount"], "300000")
        hub_headers = [h for p, h, _ in mock.requests if p == "/crm/objects/2026-09/0-3"][0]
        self.assertEqual(hub_headers["Authorization"], "Bearer hs-token")

        # the spoken confirmation contains the same code that is stored in HubSpot
        code = re.search(r"Tracking code: (\d{6})", props["description"]).group(1)
        tts_input = mock.bodies("/v1/audio/speech")[0]["input"]
        self.assertEqual(tts_input.count(spell_digits(code)), 2)
        self.assertIn("دو پیتزا", tts_input)

        # real mp3 -> wav conversion happened before playback
        self.assertEqual(len(confirm_files), 1)
        self.assertTrue(confirm_files[0][0] and confirm_files[0][1] > 0)

        # whisper model + analysis model names reach the API
        stt_headers, stt_body = [(h, b) for p, h, b in mock.requests
                                 if p == "/v1/audio/transcriptions"][0]
        self.assertIn(b"gapgpt/whisper-1", stt_body)
        self.assertEqual(mock.bodies("/v1/chat/completions")[0]["model"], "gpt-6-luna")

        # temp files cleaned, nothing kept for recovery
        self.assertEqual(os.listdir(os.path.join(self.tmp, "work")), [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "failed")))

    def test_unclear_request_never_creates_a_deal(self):
        mock, cfg = self.start({"clear": False, "title": "", "summary": "", "items": [], "amount": None})
        played, variables, _, rc = run_call(cfg)
        self.assertEqual(rc, 0)
        self.assertEqual(variables.get("IVR_RESULT"), "OPERATOR")
        self.assertEqual(variables.get("IVR_OPERATOR"), "101")
        self.assertEqual(played.count("unclear"), 1)
        self.assertEqual(mock.bodies("/crm/objects/2026-09/0-3"), [])

    def test_operator_choice(self):
        mock, cfg = self.start({"clear": True, "title": "x"})
        played, variables, _, _ = run_call(cfg, digits=("0",))
        self.assertEqual(variables.get("IVR_RESULT"), "OPERATOR")
        self.assertEqual(mock.requests, [])

    def test_broken_config_falls_back_to_operator(self):
        played, variables, _, rc = run_call(os.path.join(self.tmp, "missing.ini"))
        self.assertEqual(rc, 0)
        self.assertEqual(variables.get("IVR_RESULT"), "OPERATOR")


if __name__ == "__main__":
    unittest.main()
