import os
import tempfile
import unittest
from unittest import mock

from ivr import audio
from ivr.prompts import FIXED_PROMPTS, confirmation_text, generate_fixed_prompts


class AudioTests(unittest.TestCase):
    def test_prefers_ffmpeg(self):
        with mock.patch("ivr.audio.shutil.which", side_effect=lambda n: "/x/" + n):
            cmd = audio.build_command("a.mp3", "a.wav")
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertIn("8000", cmd)
        self.assertIn("pcm_s16le", cmd)

    def test_falls_back_to_sox(self):
        with mock.patch("ivr.audio.shutil.which", side_effect=lambda n: "/x/sox" if n == "sox" else None):
            cmd = audio.build_command("a.mp3", "a.wav")
        self.assertEqual(cmd[0], "sox")
        self.assertEqual(cmd[-1], "a.wav")

    def test_no_converter_raises(self):
        with mock.patch("ivr.audio.shutil.which", return_value=None):
            with self.assertRaises(audio.AudioError):
                audio.build_command("a.mp3", "a.wav")


class PromptTests(unittest.TestCase):
    def test_confirmation_contains_title_and_sms_notice(self):
        t = confirmation_text("  دو  پیتزا ")
        self.assertIn("با عنوان دو پیتزا در سیستم ثبت گردید", t)
        self.assertIn("پیامک", t)

    def test_generate_fixed_prompts_writes_every_prompt(self):
        class FakeTTS:
            def __init__(self):
                self.texts = []

            def synthesize(self, text, path):
                self.texts.append(text)
                open(path, "wb").write(b"mp3")

        def fake_wav(src, dst):
            open(dst, "wb").write(b"wav")

        out, tmp = tempfile.mkdtemp(), tempfile.mkdtemp()
        tts = FakeTTS()
        written = generate_fixed_prompts(tts, fake_wav, out, tmp)
        self.assertEqual(sorted(os.path.basename(p) for p in written),
                         sorted(n + ".wav" for n in FIXED_PROMPTS))
        self.assertEqual(os.listdir(tmp), [])  # temp mp3 files cleaned up


if __name__ == "__main__":
    unittest.main()
