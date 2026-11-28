#!/usr/bin/env python3
"""Send one real test SMS to check the sms.ir settings.

    python3 tools/test_sms.py 09121234567 [/path/to/config.ini]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ivr.config import load_config  # noqa: E402
from ivr.sms import SmsClient, generate_tracking_code  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: test_sms.py <mobile> [config.ini]")
    cfg = load_config(sys.argv[2] if len(sys.argv) > 2 else None)
    code = generate_tracking_code()
    sent = SmsClient.from_config(cfg).send_tracking_code(sys.argv[1], code)
    print("sent code %s" % code if sent else "not a valid Iranian mobile number")


if __name__ == "__main__":
    main()
