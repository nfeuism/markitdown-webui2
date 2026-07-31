#!/usr/bin/env bash
# One-command macOS installation: WebUI, local OCR model, and agent MCP clients.
set -euo pipefail
unset PYTHONPATH 2>/dev/null || true

if [ "$(uname -s)" != "Darwin" ]; then
    echo "This installer currently supports macOS. See README.md for manual setup." >&2
    exit 1
fi

SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME_DIR="${MARKITDOWN_APP_DIR:-$HOME/Library/Application Support/MarkItDownWebUI2/runtime}"
LABEL="com.$(id -un).markitdown-webui2"
DOMAIN="gui/$(id -u)"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
PORT="${PORT:-5001}"
MAX_FILE_SIZE_MB="${MAX_FILE_SIZE_MB:-500}"
MAX_BATCH_FILES="${MAX_BATCH_FILES:-20}"
MAX_BATCH_TOTAL_MB="${MAX_BATCH_TOTAL_MB:-2000}"
CLEANUP_AGE_HOURS="${CLEANUP_AGE_HOURS:-1}"
HISTORY_RETENTION_DAYS="${HISTORY_RETENTION_DAYS:-30}"
INSTALL_LOCAL_OCR="${INSTALL_LOCAL_OCR:-1}"
DOWNLOAD_OCR_MODEL="${DOWNLOAD_OCR_MODEL:-0}"
INSTALL_MCP="${INSTALL_MCP:-1}"
MARKITDOWN_OCR_MODEL="${MARKITDOWN_OCR_MODEL:-sahilchachra/unlimited-ocr-4bit-mlx}"
MARKITDOWN_OCR_MAX_TOKENS="${MARKITDOWN_OCR_MAX_TOKENS:-4096}"
MARKITDOWN_PDF_OCR_ENGINE="${MARKITDOWN_PDF_OCR_ENGINE:-tesseract}"
MARKITDOWN_PDF_OCR_DPI="${MARKITDOWN_PDF_OCR_DPI:-200}"
MARKITDOWN_TESSERACT_LANG="${MARKITDOWN_TESSERACT_LANG:-chi_sim+eng}"
MARKITDOWN_TESSERACT_TIMEOUT="${MARKITDOWN_TESSERACT_TIMEOUT:-120}"
MINERU_API_TOKEN_FILE="${MINERU_API_TOKEN_FILE:-$HOME/Library/Application Support/MarkItDownWebUI2/mineru-token}"
HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
PY="$RUNTIME_DIR/.venv/bin/python"

if ! command -v uv >/dev/null 2>&1; then
    echo "==> Installing uv Python manager ..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

if command -v brew >/dev/null 2>&1; then
    HOMEBREW_PREFIX="$(brew --prefix)"
    export PATH="$HOMEBREW_PREFIX/bin:$PATH"
    if ! command -v tesseract >/dev/null 2>&1; then
        echo "==> Installing Tesseract fallback ..."
        brew install tesseract
    fi
    if ! brew list --versions tesseract-lang >/dev/null 2>&1; then
        echo "==> Installing all Tesseract language and script models ..."
        if ! brew install tesseract-lang; then
            # A manually downloaded language file can block Homebrew's link
            # step even though the complete package was installed successfully.
            brew list --versions tesseract-lang >/dev/null 2>&1
            brew link --overwrite tesseract-lang
        fi
    elif ! tesseract --list-langs 2>/dev/null | grep -qx 'chi_tra'; then
        echo "==> Linking all installed Tesseract language models ..."
        brew link --overwrite tesseract-lang
    fi
else
    HOMEBREW_PREFIX="/opt/homebrew"
    echo "ℹ️  Homebrew not found; Unlimited-OCR will work, but Tesseract fallback is skipped."
fi
SERVICE_PATH="$RUNTIME_DIR/.venv/bin:$HOMEBREW_PREFIX/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

echo "==> Installing MarkItDown WebUI 2"
echo "    Runtime: $RUNTIME_DIR"
echo "    WebUI:   http://localhost:$PORT"

mkdir -p "$RUNTIME_DIR"
if [ "$SOURCE_DIR" != "$RUNTIME_DIR" ]; then
    rsync -a --delete \
        --exclude '.git/' \
        --exclude '.venv/' \
        --exclude 'logs/' \
        --exclude 'uploads/' \
        "$SOURCE_DIR/" "$RUNTIME_DIR/"
fi

if [ ! -x "$PY" ]; then
    echo "==> Creating Python 3.12 environment ..."
    uv venv --python 3.12 "$RUNTIME_DIR/.venv"
fi

echo "==> Installing WebUI and MCP dependencies ..."
uv pip install --python "$PY" -q -r "$RUNTIME_DIR/requirements.txt"

if [ "$INSTALL_LOCAL_OCR" = "1" ] && [ "$(uname -m)" = "arm64" ]; then
    echo "==> Installing RapidOCR PP-OCRv6 and optional Apple MLX runtime ..."
    uv pip install --python "$PY" -q -r "$RUNTIME_DIR/requirements-local-ocr.txt"
    if [ "$DOWNLOAD_OCR_MODEL" = "1" ]; then
        echo "==> Caching Unlimited-OCR MLX Int4 model (about 2.35 GB) ..."
        HF_HOME="$HF_HOME" MARKITDOWN_OCR_MODEL="$MARKITDOWN_OCR_MODEL" \
            "$PY" "$RUNTIME_DIR/scripts/preload_model.py"
    fi
elif [ "$INSTALL_LOCAL_OCR" = "1" ]; then
    echo "ℹ️  Unlimited-OCR MLX requires Apple Silicon; using Tesseract when available."
fi

mkdir -p "$RUNTIME_DIR/logs" "$RUNTIME_DIR/uploads" "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>${LABEL}</string>
<key>ProgramArguments</key><array><string>${PY}</string><string>${RUNTIME_DIR}/serve.py</string></array>
<key>WorkingDirectory</key><string>${RUNTIME_DIR}</string>
<key>EnvironmentVariables</key><dict>
<key>PATH</key><string>${SERVICE_PATH}</string>
<key>PORT</key><string>${PORT}</string>
<key>MAX_FILE_SIZE_MB</key><string>${MAX_FILE_SIZE_MB}</string>
<key>MAX_BATCH_FILES</key><string>${MAX_BATCH_FILES}</string>
<key>MAX_BATCH_TOTAL_MB</key><string>${MAX_BATCH_TOTAL_MB}</string>
<key>CLEANUP_AGE_HOURS</key><string>${CLEANUP_AGE_HOURS}</string>
<key>HISTORY_RETENTION_DAYS</key><string>${HISTORY_RETENTION_DAYS}</string>
<key>MARKITDOWN_UPLOAD_DIR</key><string>${RUNTIME_DIR}/uploads</string>
<key>MARKITDOWN_DATA_DIR</key><string>${RUNTIME_DIR}/uploads/data</string>
<key>MARKITDOWN_BATCH_DIR</key><string>${RUNTIME_DIR}/uploads/batches</string>
<key>MARKITDOWN_OCR_MODEL</key><string>${MARKITDOWN_OCR_MODEL}</string>
<key>MARKITDOWN_OCR_MAX_TOKENS</key><string>${MARKITDOWN_OCR_MAX_TOKENS}</string>
<key>MARKITDOWN_PDF_OCR_ENGINE</key><string>${MARKITDOWN_PDF_OCR_ENGINE}</string>
<key>MARKITDOWN_PDF_OCR_DPI</key><string>${MARKITDOWN_PDF_OCR_DPI}</string>
<key>MARKITDOWN_TESSERACT_LANG</key><string>${MARKITDOWN_TESSERACT_LANG}</string>
<key>MARKITDOWN_TESSERACT_TIMEOUT</key><string>${MARKITDOWN_TESSERACT_TIMEOUT}</string>
<key>MINERU_API_TOKEN_FILE</key><string>${MINERU_API_TOKEN_FILE}</string>
<key>HF_HOME</key><string>${HF_HOME}</string>
</dict>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
<key>StandardOutPath</key><string>${RUNTIME_DIR}/logs/webui.log</string>
<key>StandardErrorPath</key><string>${RUNTIME_DIR}/logs/webui.log</string>
</dict></plist>
PLIST_EOF
plutil -lint "$PLIST" >/dev/null

if launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1; then
    launchctl bootout "${DOMAIN}/${LABEL}" 2>/dev/null || true
    for _ in $(seq 1 20); do
        launchctl print "${DOMAIN}/${LABEL}" >/dev/null 2>&1 || break
        sleep 0.25
    done
fi
launchctl enable "${DOMAIN}/${LABEL}" 2>/dev/null || true
if ! launchctl bootstrap "$DOMAIN" "$PLIST" 2>/dev/null; then
    sleep 1
    launchctl bootstrap "$DOMAIN" "$PLIST"
fi

if [ "$INSTALL_MCP" = "1" ]; then
    echo "==> Registering installed agent clients ..."
    MARKITDOWN_APP_DIR="$RUNTIME_DIR" \
    HF_HOME="$HF_HOME" \
    MARKITDOWN_OCR_MODEL="$MARKITDOWN_OCR_MODEL" \
    MARKITDOWN_OCR_MAX_TOKENS="$MARKITDOWN_OCR_MAX_TOKENS" \
    MARKITDOWN_PDF_OCR_ENGINE="$MARKITDOWN_PDF_OCR_ENGINE" \
    MARKITDOWN_PDF_OCR_DPI="$MARKITDOWN_PDF_OCR_DPI" \
    MARKITDOWN_TESSERACT_LANG="$MARKITDOWN_TESSERACT_LANG" \
    MARKITDOWN_TESSERACT_TIMEOUT="$MARKITDOWN_TESSERACT_TIMEOUT" \
    MINERU_API_TOKEN_FILE="$MINERU_API_TOKEN_FILE" \
    MAX_FILE_SIZE_MB="$MAX_FILE_SIZE_MB" \
        "$RUNTIME_DIR/install-mcp.sh"
fi

URL="http://localhost:$PORT"
for _ in $(seq 1 120); do
    if curl -fsS "$URL/health" >/dev/null 2>&1; then
        echo "✅ Ready: $URL"
        echo "   OCR and MCP status: $RUNTIME_DIR/status.sh"
        exit 0
    fi
    sleep 0.5
done
echo "Installation finished, but the WebUI did not become healthy." >&2
echo "Log: $RUNTIME_DIR/logs/webui.log" >&2
exit 1
