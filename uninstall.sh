#!/usr/bin/env bash
set -euo pipefail
NAME="markitdown-webui2"
LABEL="com.$(id -un).markitdown-webui2"
DOMAIN="gui/$(id -u)"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
launchctl bootout "${DOMAIN}/${LABEL}" 2>/dev/null || true
rm -f "$PLIST"
command -v codex >/dev/null 2>&1 && codex mcp remove "$NAME" >/dev/null 2>&1 || true
command -v claude >/dev/null 2>&1 && claude mcp remove --scope user "$NAME" >/dev/null 2>&1 || true
if command -v hermes >/dev/null 2>&1 && hermes mcp list 2>/dev/null | grep -q "$NAME"; then
    printf 'y\n' | hermes mcp remove "$NAME" >/dev/null || true
fi
echo "Removed the WebUI service and MCP registrations. Cached models and runtime files were kept."
