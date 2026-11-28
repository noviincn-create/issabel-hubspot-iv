"""Minimal Asterisk AGI client (stdlib only, Python 3.6 compatible).

stdout is the command channel to Asterisk, so never print() anything else in an AGI script;
log to a file or stderr instead.
"""
import re
import sys


class AGIError(Exception):
    pass


class AGIHangup(AGIError):
    """The caller hung up (or Asterisk closed the channel)."""


def _quote(value):
    return '"%s"' % str(value).replace("\\", "\\\\").replace('"', '\\"')


class AGI:
    def __init__(self, stdin=None, stdout=None):
        self.stdin = stdin or sys.stdin
        self.stdout = stdout or sys.stdout
        self.env = {}
        self._read_env()

    def _read_env(self):
        while True:
            line = self.stdin.readline()
            if not line:
                raise AGIHangup("stdin closed before AGI environment was complete")
            line = line.strip()
            if not line:
                return
            if ":" in line:
                key, value = line.split(":", 1)
                self.env[key.strip()] = value.strip()

    def command(self, *parts):
        """Send one command; return (result_int, raw_response_line)."""
        self.stdout.write(" ".join(parts) + "\n")
        self.stdout.flush()
        line = self.stdin.readline()
        if not line:
            raise AGIHangup("channel closed")
        line = line.strip()
        if line.startswith("HANGUP"):
            raise AGIHangup("caller hung up")
        match = re.match(r"(\d+)\s+result=(-?\d+)", line)
        if not match or int(match.group(1)) != 200:
            raise AGIError("unexpected AGI response: %r" % line)
        return int(match.group(2)), line

    # --- helpers -------------------------------------------------------------------------
    def answer(self):
        result, _ = self.command("ANSWER")
        if result == -1:
            raise AGIHangup("could not answer")

    def stream_file(self, path_without_ext, escape_digits=""):
        """Play a sound file. Returns the pressed escape digit, or '' if none."""
        result, _ = self.command("STREAM FILE", _quote(path_without_ext), _quote(escape_digits))
        if result == -1:
            raise AGIHangup("playback failed or caller hung up: %s" % path_without_ext)
        return chr(result) if result > 0 else ""

    def wait_for_digit(self, timeout_ms):
        result, _ = self.command("WAIT FOR DIGIT", str(timeout_ms))
        if result == -1:
            raise AGIHangup("caller hung up")
        return chr(result) if result > 0 else ""

    def record_file(self, path_without_ext, fmt="wav", escape_digits="#", timeout_ms=60000,
                    silence_seconds=0, beep=True):
        """Record the caller. Ends on an escape digit, timeout or silence."""
        parts = ["RECORD FILE", _quote(path_without_ext), fmt, _quote(escape_digits),
                 str(timeout_ms), "0"]
        if beep:
            parts.append("BEEP")
        if silence_seconds:
            parts.append("s=%d" % silence_seconds)
        result, _ = self.command(*parts)
        if result == -1:
            raise AGIHangup("recording failed or caller hung up")
        return result

    def exec_app(self, app, args=""):
        result, _ = self.command("EXEC", app, _quote(args) if args else "")
        return result

    def set_variable(self, name, value):
        self.command("SET VARIABLE", name, _quote(value))

    def verbose(self, message, level=1):
        self.command("VERBOSE", _quote(message), str(level))
