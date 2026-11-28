"""Spoken texts. Fixed prompts are pre-generated once; only the confirmation is built per call."""
import os

from ivr.tracking import spell_digits

FIXED_PROMPTS = {
    "menu": "برای ثبت سفارش عدد یک و برای صحبت با اپراتور عدد صفر را بگیرید.",
    "welcome":"مشتری گرامی، لطفاً بعد از شنیدن صدای بوق، سفارش خود را توضیح دهید "
               "و در پایان کلید مربع را بزنید.",
    "please_wait": "لطفاً منتظر بمانید.",
    "unclear": "درخواست شما واضح نبود. لطفاً دوباره توضیح دهید.",
    "error": "متأسفانه خطایی رخ داد. لطفاً چند دقیقه دیگر دوباره تماس بگیرید.",
    "transfer": "در حال انتقال شما به اپراتور.",
    # Fallback used when the personalised confirmation cannot be generated:
    "registered": "سفارش شما در سیستم ثبت گردید. کد رهگیری شما:",
    "repeat": "تکرار می‌کنم:",
}
for _digit in range(10):
    FIXED_PROMPTS["digit_%d" % _digit] = spell_digits(str(_digit))
del _digit


def confirmation_text(title, code):
    """Final text read to the customer: title, then the tracking code digit by digit, twice."""
    title = " ".join((title or "").split())
    spoken = spell_digits(code)
    return ("سفارش شما با عنوان %s در سیستم ثبت گردید. "
            "کد رهگیری شما: %s. تکرار می‌کنم: %s." % (title, spoken, spoken))


def generate_fixed_prompts(gapgpt, to_wav, out_dir, tmp_dir):
    """Create every fixed prompt as <out_dir>/<name>.wav. Returns the list of written paths."""
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(tmp_dir, exist_ok=True)
    written = []
    for name, text in FIXED_PROMPTS.items():
        mp3 = os.path.join(tmp_dir, name + ".mp3")
        wav = os.path.join(out_dir, name + ".wav")
        gapgpt.synthesize(text, mp3)
        to_wav(mp3, wav)
        os.unlink(mp3)
        written.append(wav)
    return written
