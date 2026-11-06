# MarkItDown WebUI 2

[English](README.md) | [简体中文](README.zh-CN.md)

Local document-to-Markdown WebUI with image OCR and automatic MCP integration
for **Claude Code, Codex, and Hermes Agent**.

- Private local WebUI at `http://localhost:5001`
- Simplified Chinese by default, with a one-click English switch
- Microsoft MarkItDown for PDF, Office, HTML, data, and text files
- Automatic page-by-page OCR when a scanned PDF has no text layer
- RapidOCR PP-OCRv6 Small on macOS and Windows, with optional NVIDIA CUDA
- Tesseract fallback with all official language and script models on macOS
- Optional MinerU VLM cloud parsing with explicit upload consent
- Unlimited-OCR retained as an explicit experimental option
- Batch conversion, same-basename Markdown output, ZIP and ordered merge
- SQLite local history, retry, cancellation, and unified result comparison
- Plain local web app — open `http://localhost:5001` in a browser; no desktop `.app` or installer

## Version 1.0

Choose up to 20 files per batch. Files run sequentially so OCR does not multiply
memory usage. Each input produces a Markdown file with the same basename;
collisions receive a deterministic `(2)` suffix. Successful results remain
downloadable individually and as a ZIP. An optional `combined.md` preserves the
input order and adds an explicit source heading/comment before every document.

Local history, retained source files, retry metadata, and output paths are stored
in SQLite. Results can be compared as a unified diff. History is retained for 30
days by default; one-time MinerU tokens are never stored.

The former Tauri desktop shell (`src-tauri/`), its PyInstaller Python sidecar,
`desktop/`, the npm tooling and the desktop release workflow have been **removed**.
That "Mac app" was only a WebView pointing at a localhost page; the app is now
just the web page. Open `http://localhost:5001` in any browser — no `.app`/DMG to
install, no 20–40 second sidecar extraction, no ad-hoc signing entitlements.

> Looking for a smaller rewrite? See the separate Rust single-binary implementation
> [nfeuism/markitdown-rs](https://github.com/nfeuism/markitdown-rs): one ~4 MB binary,
> no Python required, Apple Vision Chinese OCR built into macOS, plus an optional
> PaddleOCR-VL-1.6 high-accuracy engine.

## One-command install (macOS)

```bash
curl -fsSL https://raw.githubusercontent.com/nfeuism/markitdown-webui2/main/scripts/bootstrap.sh | bash
```

安装完成后打开：

```bash
open http://localhost:5001
```

The installer automatically:

1. installs `uv` when needed and creates an isolated Python 3.12 runtime;
2. installs the WebUI, MarkItDown, and MCP server dependencies;
3. installs RapidOCR PP-OCRv6 Small and the optional Apple Silicon MLX runtime;
4. leaves the approximately 2.35 GB experimental Unlimited model uncached unless requested;
5. installs all Homebrew Tesseract language and script models;
6. starts a private macOS LaunchAgent that survives login and crashes;
7. registers the MCP server in every supported agent CLI found on the Mac.

The command is safe to run again to update or repair an installation. If you
prefer to inspect scripts before executing them, clone the repository and run
`./install.sh` locally.

## One-command install (Windows)

Open **PowerShell** and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/nfeuism/markitdown-webui2/main/scripts/bootstrap.ps1 | iex"
```

Then open the WebUI:

```powershell
Start-Process http://localhost:5001
```

The installer detects `nvidia-smi`. On a supported NVIDIA system it installs
ONNX Runtime CUDA for the bundled PP-OCRv6 Small Chinese/English models. If
CUDA is unavailable or GPU inference fails, **Auto** immediately retries the
same small models on CPU. A PC without NVIDIA hardware installs the CPU runtime
directly. See the [Chinese guide](README.zh-CN.md) for prerequisites,
management commands, MCP setup, and troubleshooting.

## WebUI workflow

1. Drag in one to twenty documents, screenshots, scanned images, or PDFs.
2. Keep **OCR engine → Auto** unless you need to force an engine.
3. Choose a **Tesseract language** preset or any installed model when needed.
4. Optionally combine all files into one ordered Markdown document.
5. Download individual Markdown files or the ZIP, then retry/compare from history.

Conversions run as local background jobs. Scanned PDFs show the exact current
page and total page count, while the WebUI continuously displays elapsed time.
**Cancel conversion** stops before the next OCR page and removes temporary page
images. A non-OCR MarkItDown stage cannot be interrupted mid-parser, so a
cancel request completes as soon as that current stage returns.

**Auto** prefers RapidOCR PP-OCRv6 (CUDA where available, then CPU) and uses
Tesseract as the final fallback. Unlimited-OCR is excluded from Auto because
long-document generation can collapse into repeated text.

**MinerU Cloud** is an opt-in engine for complex layouts, tables, and formulas.
It accepts up to 200 MB and 200 PDF pages. The WebUI requires an explicit upload
confirmation. Users can paste their own token into the password field for one
task, or store it outside the repository at
`~/Library/Application Support/MarkItDownWebUI2/mineru-token` with mode `600`.
Tokens can be created and managed at
[MinerU API Management](https://mineru.net/apiManage/token).

For PDFs, MarkItDown text extraction runs first. If the result is empty, the
service renders and OCRs one page at a time, deleting each temporary image
immediately. Automatic scanned-PDF fallback defaults to Tesseract because a PDF
may contain hundreds of pages. The macOS installer provides more than 160
Tesseract language and script models; the WebUI exposes common multilingual
presets plus every installed model. Supported images are JPG, PNG, WebP, BMP,
and TIFF. Other supported inputs include PDF, Word, PowerPoint, Excel, HTML,
CSV, JSON, XML, TXT, and Markdown.

## Agent MCP integration

The same installer checks for these commands and registers a user-level stdio
server named `markitdown-webui2`:

| Client | Registration used by the installer |
|---|---|
| Codex | `codex mcp add markitdown-webui2 -- …/python …/mcp_server.py` |
| Claude Code | `claude mcp add --scope user --transport stdio markitdown-webui2 -- …` |
| Hermes Agent | `hermes mcp add markitdown-webui2 --command …/python --args …/mcp_server.py` |

Restart an already-running agent session after installation. You can then ask:

```text
Use markitdown-webui2 to OCR ~/Desktop/receipt.png and save the Markdown next to it.
```

The MCP server exposes:

| Tool | Purpose |
|---|---|
| `ocr_status` | Show available OCR engines and model-cache state. |
| `convert_file` | Convert any supported local document or image. |
| `ocr_image` | OCR an image with Auto, RapidOCR GPU/CPU, Tesseract, experimental Unlimited-OCR, or MinerU. |

Re-register installed clients at any time:

```bash
~/Library/Application\ Support/MarkItDownWebUI2/runtime/install-mcp.sh
```

On Windows:

```powershell
& "$env:LOCALAPPDATA\MarkItDownWebUI2\runtime\install-mcp.ps1"
```

This setup follows the current stdio MCP configuration documented by
[Codex](https://developers.openai.com/codex/mcp/),
[Claude Code](https://code.claude.com/docs/en/mcp), and
[Hermes Agent](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md).

## Status and controls

When installed with the one-command setup:

```bash
RUNTIME="$HOME/Library/Application Support/MarkItDownWebUI2/runtime"
"$RUNTIME/status.sh"
"$RUNTIME/restart.sh"
"$RUNTIME/stop.sh"
"$RUNTIME/start.sh"
"$RUNTIME/uninstall.sh"
```

The health endpoints are:

```bash
curl http://localhost:5001/health
curl http://localhost:5001/api/ocr-capabilities
```

## Installer options

Environment variables can change the defaults:

```bash
# Use another port and upload limit
PORT=5055 MAX_FILE_SIZE_MB=250 ./install.sh

# Install without downloading the model immediately
DOWNLOAD_OCR_MODEL=0 ./install.sh

# Skip agent MCP registration
INSTALL_MCP=0 ./install.sh

# Use another compatible MLX vision model
MARKITDOWN_OCR_MODEL=owner/model ./install.sh

# Tune automatic scanned-PDF OCR
MARKITDOWN_PDF_OCR_ENGINE=tesseract MARKITDOWN_PDF_OCR_DPI=200 ./install.sh

# Change the default Tesseract language combination
MARKITDOWN_TESSERACT_LANG=chi_tra+eng ./install.sh
```

Unlimited-OCR through MLX requires an Apple Silicon Mac. Other Macs can use
Tesseract when it is installed. The WebUI binds only to `127.0.0.1`; it is not
exposed to the LAN or internet.

## Manual development setup (macOS)

```bash
git clone https://github.com/nfeuism/markitdown-webui2.git
cd markitdown-webui2
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r requirements-local-ocr.txt
.venv/bin/python serve.py
```

Run checks:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall app.py converter_service.py local_ocr.py pdf_ocr.py mcp_server.py
bash -n install.sh install-mcp.sh scripts/bootstrap.sh
```

## Storage and privacy

- Runtime: `~/Library/Application Support/MarkItDownWebUI2/runtime`
- Source managed by the bootstrapper: `~/Library/Application Support/MarkItDownWebUI2/source`
- Model cache: `~/.cache/huggingface`
- Service log: `~/Library/Application Support/MarkItDownWebUI2/runtime/logs/webui.log`
- Temporary uploads: automatically eligible for cleanup after one hour

OCR and conversion are local by default. A file is uploaded externally only
when the user explicitly selects MinerU Cloud and confirms the upload. Tokens
entered in the WebUI are not committed or logged and are cleared from the job
after use. The optional local token file lives outside the repository.

## Scanned PDF OCR settings

| Variable | Default | Purpose |
|---|---:|---|
| `MARKITDOWN_PDF_OCR_ENGINE` | `tesseract` | Engine used when Auto encounters a textless PDF. |
| `MARKITDOWN_PDF_OCR_DPI` | `200` | Resolution used to render each PDF page. |
| `MARKITDOWN_TESSERACT_LANG` | `chi_sim+eng` | Default installed Tesseract models, joined with `+`. |
| `MARKITDOWN_TESSERACT_TIMEOUT` | `120` | Maximum Tesseract runtime per page, in seconds. |

Selecting **Unlimited** or **Tesseract** explicitly in the WebUI also applies
that engine to scanned-PDF fallback. The MCP `convert_file` and `ocr_image`
tools accept the same selection through `tesseract_languages`, for example
`chi_sim+eng`, `chi_tra+eng`, or `jpn+eng`. OCR can take several minutes for
long documents and may be inaccurate for handwriting, stamps, complex tables,
or low-resolution scans.

## MinerU cloud settings

| Variable | Default | Purpose |
|---|---:|---|
| `MINERU_API_TOKEN_FILE` | `~/Library/Application Support/MarkItDownWebUI2/mineru-token` | Optional token file outside the repository. |
| `MINERU_MODEL_VERSION` | `vlm` | MinerU model; HTML automatically uses `MinerU-HTML`. |
| `MINERU_LANGUAGE` | `ch` | MinerU document language. |
| `MINERU_POLL_TIMEOUT` | `3600` | Maximum cloud parsing wait in seconds. |

## Acknowledgements

Built around [Microsoft MarkItDown](https://github.com/microsoft/markitdown),
[Baidu Unlimited-OCR](https://huggingface.co/baidu/Unlimited-OCR),
[RapidOCR](https://github.com/RapidAI/RapidOCR), MLX, ONNX Runtime, and
Tesseract. This repository is independently maintained and is not a GitHub fork.

## License

MIT. See [LICENSE](LICENSE).
