import os
import shutil
import tempfile
import unittest

from ivr.agi import AGIHangup
from ivr.audio import AudioError
from ivr.flow import MIN_RECORDING_BYTES, OrderFlow, Settings
from ivr.gapgpt import GapGPTError
from ivr.hubspot import HubSpotError

CLEAR = {"clear": True, "title": "دو پیتزا", "summary": "دو پیتزا پپرونی", "items": ["پیتزا x2"],
         "amount": 300000}
UNCLEAR = {"clear": False, "title": "", "summary": "", "items": [], "amount": None}


class FakeAGI:
    """Plays the role of Asterisk: scripted digits, fake recordings, a log of everything played."""

    def __init__(self, digits=("1",), recording_sizes=(20000,), caller="09121234567"):
        self.env = {"agi_callerid": caller}
        self.digits = list(digits)
        self.recording_sizes = list(recording_sizes)
        self.played = []
        self.vars = {}
        self.apps = []

    def answer(self):
        pass

    def stream_file(self, path, escape=""):
        self.played.append(os.path.basename(path))
        if escape and self.digits:
            return self.digits.pop(0)
        return ""

    def wait_for_digit(self, ms):
        return self.digits.pop(0) if self.digits else ""

    def record_file(self, base, fmt, escape, timeout_ms, silence_seconds=0, beep=True):
        self.played.append("<record>")
        size = self.recording_sizes.pop(0) if self.recording_sizes else 20000
        if size:
            with open(base + ".wav", "wb") as f:
                f.write(b"\0" * size)
        return 35

    def exec_app(self, app, args=""):
        self.apps.append(app)
        return 0

    def set_variable(self, name, value):
        self.vars[name] = value


class FakeGap:
    def __init__(self, analyses=(CLEAR,), stt_error=None, tts_error=None):
        self.analyses = list(analyses)
        self.stt_error = stt_error
        self.tts_error = tts_error
        self.stt_calls = 0
        self.spoken = []

    def transcribe(self, path):
        self.stt_calls += 1
        if self.stt_error:
            raise self.stt_error
        return "دو تا پیتزا پپرونی میخوام"

    def analyze_order(self, transcript):
        return self.analyses.pop(0) if self.analyses else UNCLEAR

    def synthesize(self, text, path):
        if self.tts_error:
            raise self.tts_error
        self.spoken.append(text)
        open(path, "wb").write(b"mp3")


class FakeHub:
    def __init__(self, error=None):
        self.error = error
        self.deals = []

    def create_deal(self, title, description="", amount=None, extra=None):
        if self.error:
            raise self.error
        self.deals.append((title, description, amount))
        return "555"


def fake_wav(src, dst):
    open(dst, "wb").write(b"wav")


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.failed = os.path.join(tempfile.mkdtemp(), "failed")
        self.settings = Settings("/prompts", self.work, self.failed, operator_extension="100")

    def tearDown(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def run_flow(self, agi, gap=None, hub=None):
        gap, hub = gap or FakeGap(), hub or FakeHub()
        flow = OrderFlow(agi, self.settings, gap, hub, fake_wav)
        return flow.run(), gap, hub

    def test_happy_path(self):
        agi = FakeAGI()
        result, gap, hub = self.run_flow(agi)
        self.assertEqual(result, "DONE")
        self.assertEqual(agi.vars["IVR_RESULT"], "DONE")
        self.assertEqual(len(hub.deals), 1)
        title, description, amount = hub.deals[0]
        self.assertEqual(title, "دو پیتزا")
        self.assertEqual(amount, 300000)
        self.assertIn("Tracking code: ", description)
        self.assertIn("Caller: 09121234567", description)
        # the code in HubSpot is the code read to the customer
        code = description.split("Tracking code: ")[1].split("\n")[0]
        self.assertEqual(len(code), 6)
        self.assertEqual(len(gap.spoken), 1)
        self.assertIn("دو پیتزا", gap.spoken[0])
        self.assertEqual(agi.played[:4], ["menu", "welcome", "<record>", "please_wait"])
        self.assertEqual(agi.apps, ["StartMusicOnHold", "StopMusicOnHold"])
        self.assertEqual(os.listdir(self.work), [])  # temp files cleaned

    def test_zero_goes_to_operator(self):
        agi = FakeAGI(digits=("0",))
        result, gap, hub = self.run_flow(agi)
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(agi.vars["IVR_OPERATOR"], "100")
        self.assertEqual(hub.deals, [])
        self.assertEqual(gap.stt_calls, 0)

    def test_invalid_menu_keys_then_operator(self):
        agi = FakeAGI(digits=("5", "7", "9"))
        result, _, _ = self.run_flow(agi)
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(agi.played.count("menu"), 3)

    def test_unclear_then_clear(self):
        agi = FakeAGI(recording_sizes=(20000, 20000))
        result, gap, hub = self.run_flow(agi, FakeGap(analyses=(UNCLEAR, CLEAR)))
        self.assertEqual(result, "DONE")
        self.assertEqual(agi.played.count("unclear"), 1)
        self.assertEqual(len(hub.deals), 1)

    def test_unclear_twice_goes_to_operator_without_deal(self):
        agi = FakeAGI(recording_sizes=(20000, 20000))
        result, _, hub = self.run_flow(agi, FakeGap(analyses=(UNCLEAR, UNCLEAR)))
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(hub.deals, [])
        self.assertEqual(agi.played.count("unclear"), 1)  # only one "please explain again"

    def test_silent_recording_skips_stt(self):
        small = MIN_RECORDING_BYTES - 1
        agi = FakeAGI(recording_sizes=(small, small))
        result, gap, hub = self.run_flow(agi)
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(gap.stt_calls, 0)
        self.assertEqual(hub.deals, [])

    def test_stt_failure_keeps_recording_and_goes_to_operator(self):
        agi = FakeAGI()
        result, _, hub = self.run_flow(agi, FakeGap(stt_error=GapGPTError("down")))
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(hub.deals, [])
        self.assertEqual(len(os.listdir(self.failed)), 1)

    def test_malformed_stt_response_is_handled(self):
        agi = FakeAGI()
        result, _, _ = self.run_flow(agi, FakeGap(stt_error=ValueError("bad json")))
        self.assertEqual(result, "OPERATOR")

    def test_hubspot_failure_never_reads_a_tracking_code(self):
        agi = FakeAGI()
        result, gap, _ = self.run_flow(agi, hub=FakeHub(error=HubSpotError("500")))
        self.assertEqual(result, "OPERATOR")
        self.assertEqual(gap.spoken, [])
        self.assertFalse(any(p.startswith("digit_") for p in agi.played))
        self.assertEqual(len(os.listdir(self.failed)), 1)

    def test_tts_failure_falls_back_to_prerecorded_digits(self):
        agi = FakeAGI()
        result, _, hub = self.run_flow(agi, FakeGap(tts_error=GapGPTError("tts down")))
        self.assertEqual(result, "DONE")
        code = hub.deals[0][1].split("Tracking code: ")[1].split("\n")[0]
        digits = [p for p in agi.played if p.startswith("digit_")]
        self.assertEqual(digits, ["digit_" + d for d in code] * 2)  # code read twice
        self.assertIn("registered", agi.played)
        self.assertIn("repeat", agi.played)

    def test_audio_conversion_failure_also_falls_back(self):
        def bad_wav(src, dst):
            raise AudioError("no ffmpeg")

        agi = FakeAGI()
        flow = OrderFlow(agi, self.settings, FakeGap(), FakeHub(), bad_wav)
        self.assertEqual(flow.run(), "DONE")
        self.assertEqual(len([p for p in agi.played if p.startswith("digit_")]), 12)  # 6 digits x2
        self.assertIn("registered", agi.played)

    def test_no_operator_configured_plays_error_and_ends(self):
        self.settings.operator_extension = ""
        agi = FakeAGI(digits=("0",))
        result, _, _ = self.run_flow(agi)
        self.assertEqual(result, "ERROR")
        self.assertIn("error", agi.played)
        self.assertEqual(agi.vars["IVR_RESULT"], "ERROR")

    def test_hangup_propagates(self):
        class HangupAGI(FakeAGI):
            def record_file(self, *a, **k):
                raise AGIHangup("bye")

        with self.assertRaises(AGIHangup):
            self.run_flow(HangupAGI())


if __name__ == "__main__":
    unittest.main()
