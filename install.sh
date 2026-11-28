#!/bin/bash
# Installer for Issabel 5.5 (CentOS 7, Asterisk, Python 3.6). Run as root from the repo folder:
#     sudo ./install.sh
# Safe to run again: it never overwrites your config.ini or an already-installed Dialplan block.
# ROOT=/some/dir ./install.sh   installs into a sandbox (used by the tests; no reload, no chown).
set -euo pipefail

ROOT="${ROOT:-}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$ROOT/opt/issabel-hubspot-ivr"
CONF_DIR="$ROOT/etc/issabel-hubspot-ivr"
CONF="$CONF_DIR/config.ini"
AGI_DIR="$ROOT/var/lib/asterisk/agi-bin"
PROMPTS="$ROOT/var/lib/asterisk/sounds/custom/ivr"
FAILED="$ROOT/var/lib/issabel-hubspot-ivr/failed"
LOGFILE="$ROOT/var/log/issabel-hubspot-ivr.log"
EXT_CUSTOM="$ROOT/etc/asterisk/extensions_custom.conf"

say()  { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mWARN:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || die "run as root (sudo ./install.sh)"
command -v python3 >/dev/null || die "python3 not found (expected Python 3.6 on Issabel 5.5)"
python3 - <<'EOF' || die "Python 3.6 or newer is required"
import sys
sys.exit(0 if sys.version_info >= (3, 6) else 1)
EOF

# An audio converter is needed to turn TTS mp3 into 8 kHz wav.
if ! command -v ffmpeg >/dev/null && ! command -v sox >/dev/null; then
    if [ -z "$ROOT" ] && command -v yum >/dev/null; then
        say "installing sox (audio converter)"
        yum install -y sox || warn "could not install sox; install ffmpeg or sox manually"
    else
        warn "neither ffmpeg nor sox found; install one of them"
    fi
fi

say "copying application to $APP"
mkdir -p "$APP"
cp -r "$SRC/ivr" "$SRC/agi" "$SRC/tools" "$SRC/asterisk" "$SRC/config.example.ini" "$APP/"
find "$APP" -name '__pycache__' -type d -prune -exec rm -rf {} +
chmod +x "$APP/agi/ivr_order.py" "$APP"/tools/*.py

say "preparing config, folders and log"
mkdir -p "$CONF_DIR" "$PROMPTS" "$FAILED" "$AGI_DIR"
if [ ! -f "$CONF" ]; then
    cp "$SRC/config.example.ini" "$CONF"
    say "created $CONF  (fill in the CHANGE_ME values)"
else
    say "keeping existing $CONF"
fi
mkdir -p "$(dirname "$LOGFILE")"
touch "$LOGFILE"

if [ -z "$ROOT" ] && id asterisk >/dev/null 2>&1; then
    chown -R asterisk:asterisk "$CONF_DIR" "$PROMPTS" "$(dirname "$FAILED")" "$LOGFILE"
fi
chmod 700 "$CONF_DIR"
chmod 600 "$CONF"
chmod 700 "$(dirname "$FAILED")"

say "linking AGI script"
ln -sf "$APP/agi/ivr_order.py" "$AGI_DIR/ivr_order.py"

mkdir -p "$ROOT/etc/logrotate.d"
cat > "$ROOT/etc/logrotate.d/issabel-hubspot-ivr" <<'EOF_LOGROTATE'
/var/log/issabel-hubspot-ivr.log {
    weekly
    rotate 8
    compress
    missingok
    notifempty
    copytruncate
}
EOF_LOGROTATE

say "installing Dialplan"
mkdir -p "$(dirname "$EXT_CUSTOM")"
touch "$EXT_CUSTOM"
if grep -q '^\[ivr-hubspot-order\]' "$EXT_CUSTOM"; then
    say "Dialplan block already present - leaving it as is"
else
    { echo; echo "; --- issabel-hubspot-ivr (installed $(date +%F)) ---"; grep -v '^;' "$SRC/asterisk/extensions_custom.conf"; } >> "$EXT_CUSTOM"
fi

if [ -z "$ROOT" ] && command -v asterisk >/dev/null; then
    asterisk -rx "dialplan reload" >/dev/null && say "Dialplan reloaded" || warn "could not reload Dialplan; run: asterisk -rx 'dialplan reload'"
fi

cat <<NEXT

Installed. Next steps (see docs/INSTALL.md):
  1. Edit $CONF  (GapGPT key, HubSpot token, pipeline, dealstage)
       python3 $APP/tools/list_pipelines.py      # shows the pipeline/dealstage ids
  2. Generate the spoken prompts (as the asterisk user, so file ownership is right):
       sudo -u asterisk python3 $APP/tools/make_prompts.py
  3. Point an Inbound Route / Custom Destination at:  ivr-hubspot-order,s,1
  4. Place a test call and watch:  tail -f /var/log/issabel-hubspot-ivr.log
NEXT
