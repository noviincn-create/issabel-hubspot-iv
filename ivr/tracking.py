"""Tracking code: generated per order, stored on the Deal and read aloud to the customer."""
import secrets

_DIGIT_WORDS = {
    "0": "صفر", "1": "یک", "2": "دو", "3": "سه", "4": "چهار",
    "5": "پنج", "6": "شش", "7": "هفت", "8": "هشت", "9": "نه",
}


def generate_tracking_code(digits=6):
    """Random numeric code, e.g. '483920'. Six digits is easy to hear and write down."""
    return "".join(secrets.choice("0123456789") for _ in range(digits))


def spell_digits(code):
    """'483920' -> 'چهار، هشت، سه، نه، دو، صفر' so TTS reads each digit with a small pause."""
    return "، ".join(_DIGIT_WORDS[c] for c in str(code) if c in _DIGIT_WORDS)
