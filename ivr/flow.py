"""The call flow: menu -> record order -> STT -> analysis -> HubSpot Deal -> read tracking code.

Rules that keep the customer experience simple:
  * unclear request  -> only the short "unclear, please explain again" prompt, then one retry,
                        then the operator;
  * any system error -> the call goes to the operator and the recording is kept for recovery;
  * a tracking code is only ever read out after the Deal really exists in HubSpot.
"""
import logging
import os
import shutil
import uuid

from ivr.agi import AGIError, AGIHangup
from ivr.audio import AudioError
from ivr.gapgpt import GapGPTError
from ivr.hubspot import HubSpotError
from ivr.prompts import confirmation_text
from ivr.tracking import generate_tracking_code

log = logging.getLogger("ivr")

MIN_RECORDING_BYTES = 8000  # ~0.5 s of 8 kHz 16-bit mono audio; anything shorter is treated as silence


class Settings:
    def __init__(self, prompts_dir, work_dir="/var/spool/asterisk/tmp",
                 failed_dir="/var/lib/issabel-hubspot-ivr/failed", max_record_seconds=60,
                 silence_seconds=6, max_unclear_retries=1, operator_extension="",
                 menu_attempts=3):
        self.prompts_dir = prompts_dir
        self.work_dir = work_dir
        self.failed_dir = failed_dir
        self.max_record_seconds = max_record_seconds
        self.silence_seconds = silence_seconds
        self.max_unclear_retries = max_unclear_retries
        self.operator_extension = operator_extension
        self.menu_attempts = menu_attempts

    @classmethod
    def from_config(cls, cfg):
        s = cfg["ivr"]
        return cls(
            prompts_dir=s["prompts_dir"],
            work_dir=s.get("work_dir", "/var/spool/asterisk/tmp"),
            failed_dir=s.get("failed_dir", "/var/lib/issabel-hubspot-ivr/failed"),
            max_record_seconds=s.getint("max_record_seconds", 60),
            silence_seconds=s.getint("silence_seconds", 6),
            max_unclear_retries=s.getint("max_unclear_retries", 1),
            operator_extension=s.get("operator_extension", ""),
            menu_attempts=s.getint("menu_attempts", 3),
        )


class OrderFlow:
    def __init__(self, agi, settings, gapgpt, hubspot, to_wav):
        self.agi = agi
        self.s = settings
        self.gapgpt = gapgpt
        self.hubspot = hubspot
        self.to_wav = to_wav
        self.caller = agi.env.get("agi_callerid", "")

    # --- small helpers -------------------------------------------------------------------
    def _say(self, name, escape=""):
        return self.agi.stream_file(os.path.join(self.s.prompts_dir, name), escape)

    def _tmp_base(self):
        return os.path.join(self.s.work_dir, "ivr-%s" % uuid.uuid4().hex)

    @staticmethod
    def _discard(*paths):
        for path in paths:
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def _keep_for_recovery(self, path):
        if not path or not os.path.exists(path):
            return
        try:
            os.makedirs(self.s.failed_dir, exist_ok=True)
            target = os.path.join(self.s.failed_dir, os.path.basename(path))
            shutil.move(path, target)
            log.warning("recording kept for recovery: %s (caller %s)", target, self.caller)
        except OSError as exc:
            log.error("could not keep recording %s: %s", path, exc)

    # --- flow ----------------------------------------------------------------------------
    def run(self):
        self.agi.answer()
        choice = self._menu()
        if choice == "1":
            return self._order()
        return self._operator()

    def _menu(self):
        for _ in range(self.s.menu_attempts):
            digit = self._say("menu", "01") or self.agi.wait_for_digit(4000)
            if digit in ("0", "1") and digit:
                return digit
        return None

    def _operator(self):
        if not self.s.operator_extension:
            self._say("error")
            self.agi.set_variable("IVR_RESULT", "ERROR")
            return "ERROR"
        self._say("transfer")
        self.agi.set_variable("IVR_OPERATOR", self.s.operator_extension)
        self.agi.set_variable("IVR_RESULT", "OPERATOR")
        return "OPERATOR"

    def _error(self, recording):
        self._keep_for_recovery(recording)
        return self._operator()

    def _record(self):
        base = self._tmp_base()
        self.agi.record_file(base, "wav", "#", self.s.max_record_seconds * 1000,
                             self.s.silence_seconds)
        path = base + ".wav"
        if not os.path.exists(path):
            return None
        if os.path.getsize(path) < MIN_RECORDING_BYTES:
            self._discard(path)
            return None
        return path

    def _hold_music(self, on):
        try:
            self.agi.exec_app("StartMusicOnHold" if on else "StopMusicOnHold")
        except AGIHangup:
            raise
        except AGIError as exc:  # hold music is cosmetic; never fail the call over it
            log.debug("hold music failed: %s", exc)

    def _order(self):
        for attempt in range(self.s.max_unclear_retries + 1):
            self._say("welcome")
            recording = self._record()
            analysis, transcript = None, ""
            if recording:
                self._say("please_wait")
                self._hold_music(True)
                try:
                    transcript = self.gapgpt.transcribe(recording)
                    analysis = self.gapgpt.analyze_order(transcript)
                except (GapGPTError, ValueError, OSError) as exc:
                    log.error("speech/analysis failed (caller %s): %s", self.caller, exc)
                    self._hold_music(False)
                    return self._error(recording)
                self._hold_music(False)
            if analysis and analysis["clear"]:
                return self._register(analysis, transcript, recording)
            log.info("unclear request (attempt %d, caller %s)", attempt + 1, self.caller)
            self._discard(recording)
            if attempt < self.s.max_unclear_retries:
                self._say("unclear")
        return self._operator()

    def _register(self, analysis, transcript, recording):
        code = generate_tracking_code()
        description = self._description(code, analysis, transcript)
        try:
            deal_id = self.hubspot.create_deal(analysis["title"], description, analysis["amount"])
        except HubSpotError as exc:
            log.error("HubSpot deal creation failed (caller %s): %s", self.caller, exc)
            return self._error(recording)
        log.info("deal %s created, tracking code %s, caller %s", deal_id, code, self.caller)
        self._discard(recording)
        self._confirm(analysis["title"], code)
        self.agi.set_variable("IVR_RESULT", "DONE")
        return "DONE"

    def _description(self, code, analysis, transcript):
        lines = ["Tracking code: %s" % code]
        if self.caller:
            lines.append("Caller: %s" % self.caller)
        if analysis["summary"]:
            lines.append("Summary: %s" % analysis["summary"])
        if analysis["items"]:
            lines.append("Items: %s" % "، ".join(analysis["items"]))
        lines.append("Transcript: %s" % transcript)
        return "\n".join(lines)

    def _confirm(self, title, code):
        base = self._tmp_base()
        mp3, wav = base + ".mp3", base + "-confirm.wav"
        try:
            self.gapgpt.synthesize(confirmation_text(title, code), mp3)
            self.to_wav(mp3, wav)
        except (GapGPTError, AudioError, ValueError, OSError) as exc:
            log.error("confirmation TTS failed, using pre-recorded digits: %s", exc)
            self._discard(mp3, wav)
            self._speak_code_fallback(code)
            return
        try:
            self.agi.stream_file(base + "-confirm", "")
        finally:
            self._discard(mp3, wav)

    def _speak_code_fallback(self, code):
        self._say("registered")
        for digit in code:
            self._say("digit_" + digit)
        self._say("repeat")
        for digit in code:
            self._say("digit_" + digit)
