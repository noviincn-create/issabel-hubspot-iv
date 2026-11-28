#!/usr/bin/env python3
"""List HubSpot deal pipelines and their stages, so you can fill `pipeline` and `dealstage`
in config.ini.

    python3 tools/list_pipelines.py [/path/to/config.ini]

Only needs [hubspot] base_url and token. Tries the date-versioned path first, then /crm/v3.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from ivr.config import load_config  # noqa: E402

PATHS = ("/crm/pipelines/2026-09/deals", "/crm/v3/pipelines/deals")


def fetch(base_url, token, path, timeout=20):
    req = urllib.request.Request(base_url.rstrip("/") + path, headers={
        "Authorization": "Bearer " + token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_pipelines(data):
    lines = []
    for pipeline in data.get("results", []):
        lines.append("pipeline = %s    (%s)" % (pipeline.get("id"), pipeline.get("label")))
        stages = sorted(pipeline.get("stages", []), key=lambda s: s.get("displayOrder", 0))
        for stage in stages:
            lines.append("    dealstage = %s    (%s)" % (stage.get("id"), stage.get("label")))
        lines.append("")
    return "\n".join(lines)


def main():
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    base, token = cfg["hubspot"]["base_url"], cfg["hubspot"]["token"]
    last = None
    for path in PATHS:
        try:
            print(format_pipelines(fetch(base, token, path)) or "(no pipelines returned)")
            return
        except urllib.error.HTTPError as exc:
            last = "HTTP %s on %s: %s" % (exc.code, path, exc.read().decode("utf-8", "replace")[:200])
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last = "%s on %s" % (exc, path)
    sys.exit("could not list pipelines: %s" % last)


if __name__ == "__main__":
    main()
