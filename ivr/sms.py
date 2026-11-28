"""SMS tracking code via sms.ir (REST v1).

NOTE: endpoint paths and field names below follow sms.ir's v1 API as I know it
(POST /v1/send/bulk and POST /v1/send/verify, header X-API-KEY). They are configurable and
have been tested only against a mock server; verify once with a real key (tools/test_sms.py).
"""
import json
import re
import secrets
import urllib.error
import urllib.request


class SmsError(Exception):
    pass


def generate_tracking_code(digits=6):
    """Random numeric tracking code, e.g. '483920'."""
    return "".join(secrets.choice("0123456789") for _ in range(digits))


def normalize_mobile(number):
    """Return an Iranian mobile in 09xxxxxxxxx form, or None (landline, anonymous, garbage)."""
    if not number:
        return None
    digits = re.sub(r"\D", "", str(number))
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    if re.fullmatch(r"09\d{9}", digits):
        return digits
    return None


class SmsClient:
    def __init__(self, api_key, line_number="", base_url="https://api.sms.ir",
                 template_id="", template_param="CODE",
                 message_template="کد رهگیری سفارش شما: {code}", timeout=15):
        self.api_key = api_key
        self.line_number = line_number
        self.base = base_url.rstrip("/")
        self.template_id = template_id
        self.template_param = template_param
        self.message_template = message_template
        self.timeout = timeout

    @classmethod
    def from_config(cls, cfg):
        s = cfg["sms"]
        return cls(s["api_key"], s.get("line_number", ""), s.get("base_url", "https://api.sms.ir"),
                   s.get("template_id", ""), s.get("template_param", "CODE"),
                   s.get("message_template", "کد رهگیری سفارش شما: {code}"))

    def _post(self, path, payload):
        req = urllib.request.Request(
            self.base + path, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST", headers={"X-API-KEY": self.api_key,
                                    "Content-Type": "application/json",
                                    "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            raise SmsError("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            raise SmsError("network/parse error: %s" % e)
        if data.get("status") not in (None, 1):  # sms.ir reports success as status == 1
            raise SmsError("sms.ir rejected the message: %s" % data.get("message"))
        return data

    def send_tracking_code(self, mobile, code):
        """Send the code. Returns False (without raising) if the number is not a mobile."""
        mobile = normalize_mobile(mobile)
        if not mobile:
            return False
        if self.template_id:
            self._post("/v1/send/verify", {
                "mobile": mobile, "templateId": int(self.template_id),
                "parameters": [{"name": self.template_param, "value": code}]})
        else:
            self._post("/v1/send/bulk", {
                "lineNumber": int(self.line_number) if str(self.line_number).isdigit() else self.line_number,
                "messageText": self.message_template.format(code=code),
                "mobiles": [mobile]})
        return True
