#!/usr/bin/env python3
"""AGI entry point: called from the Dialplan as AGI(ivr_order.py).

Install (see M7): symlink this file into /var/lib/asterisk/agi-bin/ and make it executable.
Result is reported to the Dialplan in ${IVR_RESULT}: DONE | OPERATOR | ERROR.
"""
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))

from ivr.agi import AGI, AGIHangup  # noqa: E402
from ivr.audio import to_asterisk_wav  # noqa: E402
from ivr.config import load_config  # noqa: E402
from ivr.flow import OrderFlow, Settings  # noqa: E402
from ivr.gapgpt import GapGPTClient  # noqa: E402
from ivr.hubspot import HubSpotClient  # noqa: E402

log = logging.getLogger("ivr")


def setup_logging(cfg):
    fmt = "%(asctime)s %(levelname)s %(message)s"
    path = cfg["ivr"].get("log_file", "") if cfg is not None and "ivr" in cfg else ""
    try:
        if not path:
            raise OSError("no log file configured")
        logging.basicConfig(filename=path, level=logging.INFO, format=fmt)
    except OSError:
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format=fmt)  # never stdout


def main():
    agi = AGI()  # must exist before anything else: it owns the conversation with Asterisk
    cfg = None
    try:
        cfg = load_config()
        setup_logging(cfg)
        settings = Settings.from_config(cfg)
        flow = OrderFlow(agi, settings, GapGPTClient.from_config(cfg),
                         HubSpotClient.from_config(cfg), to_asterisk_wav)
        log.info("call started, caller=%s", agi.env.get("agi_callerid", ""))
        result = flow.run()
        log.info("call finished: %s", result)
    except AGIHangup:
        setup_logging(cfg)
        log.info("caller hung up")
    except Exception:  # never leave Asterisk hanging: log it and let the Dialplan fall back
        setup_logging(cfg)
        log.exception("unexpected failure")
        try:
            agi.set_variable("IVR_RESULT", "OPERATOR")
        except Exception:
            pass


if __name__ == "__main__":
    main()
