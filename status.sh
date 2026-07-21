#!/usr/bin/env bash
LABEL="com.$(id -un).markitdown-webui2"
DOMAIN="gui/$(id -u)"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
if [ -z "${PORT:-}" ] && [ -f "$PLIST" ]; then
    PORT="$(/usr/libexec/PlistBuddy -c 'Print :EnvironmentVariables:PORT' "$PLIST" 2>/dev/null || echo 5001)"
else
    PORT="${PORT:-5001}"
fi
echo "WebUI service:"
if launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1; then
    launchctl print "${DOMAIN}/${LABEL}" | grep -E 'state = |pid = |last exit code = ' | sed 's/^[[:space:]]*/  /'
else
    echo "  not loaded"
fi
echo "HTTP health:"
curl -fsS "http://localhost:${PORT}/health" 2>/dev/null || echo "  unavailable"
echo
echo "MCP clients:"
command -v codex >/dev/null 2>&1 && codex mcp get markitdown-webui2 2>/dev/null | sed 's/^/  Codex: /' || true
command -v claude >/dev/null 2>&1 && claude mcp get markitdown-webui2 2>/dev/null | sed 's/^/  Claude: /' || true
command -v hermes >/dev/null 2>&1 && hermes mcp list 2>/dev/null | grep markitdown-webui2 | sed 's/^/  Hermes: /' || true
