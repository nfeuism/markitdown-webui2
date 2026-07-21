#!/usr/bin/env bash
set -euo pipefail
LABEL="com.$(id -un).markitdown-webui2"
launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
echo "Stopped MarkItDown WebUI 2."
