#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${MARKITDOWN_REPO_URL:-https://github.com/nfeuism/markitdown-webui2.git}"
REF="${MARKITDOWN_REPO_REF:-main}"
SOURCE_DIR="${MARKITDOWN_SOURCE_DIR:-$HOME/Library/Application Support/MarkItDownWebUI2/source}"

if ! command -v git >/dev/null 2>&1; then
    echo "git is required. Run: xcode-select --install" >&2
    exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "==> Installing uv Python manager ..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

if [ -d "$SOURCE_DIR/.git" ]; then
    echo "==> Updating MarkItDown WebUI 2 ..."
    git -C "$SOURCE_DIR" fetch origin "$REF"
    git -C "$SOURCE_DIR" checkout "$REF"
    git -C "$SOURCE_DIR" pull --ff-only origin "$REF"
elif [ -e "$SOURCE_DIR" ]; then
    echo "Install path exists but is not a Git checkout: $SOURCE_DIR" >&2
    exit 1
else
    echo "==> Downloading MarkItDown WebUI 2 ..."
    mkdir -p "$(dirname "$SOURCE_DIR")"
    git clone --branch "$REF" --depth 1 "$REPO_URL" "$SOURCE_DIR"
fi

exec "$SOURCE_DIR/install.sh"
