import unittest

from ivr.prompts import confirmation_text
from ivr.tracking import generate_tracking_code, spell_digits


class TrackingTests(unittest.TestCase):
    def test_code_shape(self):
        codes = {generate_tracking_code() for _ in range(50)}
        self.assertTrue(all(len(c) == 6 and c.isdigit() for c in codes))
        self.assertGreater(len(codes), 1)

    def test_spell_digits(self):
        self.assertEqual(spell_digits("483920"), "چهار، هشت، سه، نه، دو، صفر")

    def test_confirmation_reads_code_twice_and_has_no_sms(self):
        t = confirmation_text("  دو  پیتزا ", "123456")
        self.assertIn("با عنوان دو پیتزا در سیستم ثبت گردید", t)
        spoken = spell_digits("123456")
        self.assertEqual(t.count(spoken), 2)
        self.assertNotIn("پیامک", t)


if __name__ == "__main__":
    unittest.main()
