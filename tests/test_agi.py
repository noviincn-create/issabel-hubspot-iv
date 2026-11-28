import io
import unittest

from ivr.agi import AGI, AGIError, AGIHangup

ENV = "agi_request: ivr_order.py\nagi_callerid: 09121234567\n\n"


def make(responses):
    out = io.StringIO()
    return AGI(io.StringIO(ENV + responses), out), out


class AGITests(unittest.TestCase):
    def test_reads_environment(self):
        agi, _ = make("")
        self.assertEqual(agi.env["agi_callerid"], "09121234567")

    def test_stream_file_returns_digit(self):
        agi, out = make("200 result=49 endpos=1000\n")
        self.assertEqual(agi.stream_file("/p/menu", "01"), "1")
        self.assertEqual(out.getvalue(), 'STREAM FILE "/p/menu" "01"\n')

    def test_stream_file_no_digit(self):
        agi, _ = make("200 result=0 endpos=1000\n")
        self.assertEqual(agi.stream_file("/p/menu"), "")

    def test_stream_failure_means_hangup(self):
        agi, _ = make("200 result=-1 endpos=0\n")
        with self.assertRaises(AGIHangup):
            agi.stream_file("/p/menu")

    def test_hangup_line_raises(self):
        agi, _ = make("HANGUP\n")
        with self.assertRaises(AGIHangup):
            agi.answer()

    def test_closed_stdin_raises(self):
        agi, _ = make("")
        with self.assertRaises(AGIHangup):
            agi.answer()

    def test_bad_response_raises(self):
        agi, _ = make("510 Invalid or unknown command\n")
        with self.assertRaises(AGIError):
            agi.answer()

    def test_record_file_command(self):
        agi, out = make("200 result=35 (dtmf) endpos=48000\n")
        self.assertEqual(agi.record_file("/tmp/x", "wav", "#", 60000, 6), 35)
        self.assertEqual(out.getvalue(), 'RECORD FILE "/tmp/x" wav "#" 60000 0 BEEP s=6\n')

    def test_set_variable_quotes_value(self):
        agi, out = make("200 result=1\n")
        agi.set_variable("IVR_RESULT", 'a "b"')
        self.assertEqual(out.getvalue(), 'SET VARIABLE IVR_RESULT "a \\"b\\""\n')


if __name__ == "__main__":
    unittest.main()
