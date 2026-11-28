#!/usr/bin/env python3
"""Generate the fixed IVR prompts. Run once on the Issabel server (and after editing the texts).

    python3 tools/make_prompts.py [/path/to/config.ini]
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ivr.audio import to_asterisk_wav  # noqa: E402
from ivr.config import load_config  # noqa: E402
from ivr.gapgpt import GapGPTClient  # noqa: E402
from ivr.prompts import generate_fixed_prompts  # noqa: E402


def main():
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    out_dir = cfg["ivr"]["prompts_dir"]
    client = GapGPTClient.from_config(cfg)
    with tempfile.TemporaryDirectory() as tmp:
        for path in generate_fixed_prompts(client, to_asterisk_wav, out_dir, tmp):
            print("wrote", path)


if __name__ == "__main__":
    main()
