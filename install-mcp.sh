#!/usr/bin/env bash
# Register the local stdio MCP server in supported agent CLIs.
set -euo pipefail

RUNTIME_DIR="${MARKITDOWN_APP_DIR:-$HOME/Library/Application Support/MarkItDownWebUI2/runtime}"
PY="$RUNTIME_DIR/.venv/bin/python"
SERVER="$RUNTIME_DIR/mcp_server.py"
NAME="markitdown-webui2"
HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
MARKITDOWN_OCR_MODEL="${MARKITDOWN_OCR_MODEL:-sahilchachra/unlimited-ocr-4bit-mlx}"
MARKITDOWN_OCR_MAX_TOKENS="${MARKITDOWN_OCR_MAX_TOKENS:-4096}"
MARKITDOWN_PDF_OCR_ENGINE="${MARKITDOWN_PDF_OCR_ENGINE:-tesseract}"
MARKITDOWN_PDF_OCR_DPI="${MARKITDOWN_PDF_OCR_DPI:-200}"
MARKITDOWN_TESSERACT_LANG="${MARKITDOWN_TESSERACT_LANG:-chi_sim+eng}"
MARKITDOWN_TESSERACT_TIMEOUT="${MARKITDOWN_TESSERACT_TIMEOUT:-120}"
MINERU_API_TOKEN_FILE="${MINERU_API_TOKEN_FILE:-$HOME/Library/Application Support/MarkItDownWebUI2/mineru-token}"
MAX_FILE_SIZE_MB="${MAX_FILE_SIZE_MB:-500}"

if [ ! -x "$PY" ] || [ ! -f "$SERVER" ]; then
    echo "MCP runtime is not installed. Run ./install.sh first." >&2
    exit 1
fi

registered=0

if command -v codex >/dev/null 2>&1; then
    codex mcp remove "$NAME" >/dev/null 2>&1 || true
    codex mcp add \
        --env "HF_HOME=$HF_HOME" \
        --env "MARKITDOWN_OCR_MODEL=$MARKITDOWN_OCR_MODEL" \
        --env "MARKITDOWN_OCR_MAX_TOKENS=$MARKITDOWN_OCR_MAX_TOKENS" \
        --env "MARKITDOWN_PDF_OCR_ENGINE=$MARKITDOWN_PDF_OCR_ENGINE" \
        --env "MARKITDOWN_PDF_OCR_DPI=$MARKITDOWN_PDF_OCR_DPI" \
        --env "MARKITDOWN_TESSERACT_LANG=$MARKITDOWN_TESSERACT_LANG" \
        --env "MARKITDOWN_TESSERACT_TIMEOUT=$MARKITDOWN_TESSERACT_TIMEOUT" \
        --env "MINERU_API_TOKEN_FILE=$MINERU_API_TOKEN_FILE" \
        --env "MAX_FILE_SIZE_MB=$MAX_FILE_SIZE_MB" \
        "$NAME" -- "$PY" "$SERVER"
    echo "✅ Codex MCP registered"
    registered=$((registered + 1))
fi

if command -v claude >/dev/null 2>&1; then
    claude mcp remove --scope user "$NAME" >/dev/null 2>&1 || true
    claude mcp add --scope user \
        --env "HF_HOME=$HF_HOME" \
        --env "MARKITDOWN_OCR_MODEL=$MARKITDOWN_OCR_MODEL" \
        --env "MARKITDOWN_OCR_MAX_TOKENS=$MARKITDOWN_OCR_MAX_TOKENS" \
        --env "MARKITDOWN_PDF_OCR_ENGINE=$MARKITDOWN_PDF_OCR_ENGINE" \
        --env "MARKITDOWN_PDF_OCR_DPI=$MARKITDOWN_PDF_OCR_DPI" \
        --env "MARKITDOWN_TESSERACT_LANG=$MARKITDOWN_TESSERACT_LANG" \
        --env "MARKITDOWN_TESSERACT_TIMEOUT=$MARKITDOWN_TESSERACT_TIMEOUT" \
        --env "MINERU_API_TOKEN_FILE=$MINERU_API_TOKEN_FILE" \
        --env "MAX_FILE_SIZE_MB=$MAX_FILE_SIZE_MB" \
        --transport stdio \
        "$NAME" -- "$PY" "$SERVER"
    echo "✅ Claude Code MCP registered"
    registered=$((registered + 1))
fi

if command -v hermes >/dev/null 2>&1; then
    if hermes mcp list 2>/dev/null | grep -q "$NAME"; then
        printf 'y\n' | hermes mcp remove "$NAME" >/dev/null
    fi
    printf '\n' | hermes mcp add "$NAME" --command "$PY" \
        --connect-timeout 120 \
        --env "HF_HOME=$HF_HOME" \
        "MARKITDOWN_OCR_MODEL=$MARKITDOWN_OCR_MODEL" \
        "MARKITDOWN_OCR_MAX_TOKENS=$MARKITDOWN_OCR_MAX_TOKENS" \
        "MARKITDOWN_PDF_OCR_ENGINE=$MARKITDOWN_PDF_OCR_ENGINE" \
        "MARKITDOWN_PDF_OCR_DPI=$MARKITDOWN_PDF_OCR_DPI" \
        "MARKITDOWN_TESSERACT_LANG=$MARKITDOWN_TESSERACT_LANG" \
        "MARKITDOWN_TESSERACT_TIMEOUT=$MARKITDOWN_TESSERACT_TIMEOUT" \
        "MINERU_API_TOKEN_FILE=$MINERU_API_TOKEN_FILE" \
        "MAX_FILE_SIZE_MB=$MAX_FILE_SIZE_MB" \
        --args "$SERVER"
    if hermes mcp list 2>/dev/null | grep -q "$NAME"; then
        echo "✅ Hermes Agent MCP registered"
        registered=$((registered + 1))
    else
        echo "⚠️  Hermes Agent MCP discovery did not finish; rerun ./install-mcp.sh"
    fi
fi

if [ "$registered" -eq 0 ]; then
    echo "ℹ️  No supported agent CLI found; WebUI installation is still complete."
else
    echo "==> Registered MCP in $registered installed agent client(s)."
fi
