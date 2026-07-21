#!/usr/bin/env bash
set -euo pipefail
LABEL="com.$(id -un).markitdown-webui2"
DOMAIN="gui/$(id -u)"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
if [ ! -f "$PLIST" ]; then echo "Run ./install.sh first." >&2; exit 1; fi
if launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1; then
    launchctl kickstart -k "${DOMAIN}/${LABEL}"
else
    launchctl bootstrap "$DOMAIN" "$PLIST"
fi
echo "Started: http://localhost:${PORT:-5001}"
