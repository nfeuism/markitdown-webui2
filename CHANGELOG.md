# Changelog

## Unreleased — desktop app removed, web UI only

- Removed the Tauri 2 desktop shell (`src-tauri/`), PyInstaller Python/RapidOCR
  sidecar (`desktop_sidecar.py`, `.spec`, `scripts/build_desktop_sidecar.py`),
  `desktop/loading.html`, npm tooling (`package.json`, `package-lock.json`) and
  the `desktop-release.yml` GitHub Actions workflow.
- The macOS `.app`/DMG and Windows NSIS/MSI downloads are gone. The "Mac app"
  was only a WebView pointing at `http://127.0.0.1:51245`; users now open the
  WebUI directly in a browser at `http://localhost:5001`.
- Updated CI, version tests, READMEs and release notes to match the web-only
  layout. No changes to the conversion or OCR engines.
- Added a pointer to the separate Rust single-binary rewrite
  [nfeuism/markitdown-rs](https://github.com/nfeuism/markitdown-rs).

## 1.0.1 — 2026-07-31

- Fixed the packaged desktop app opening to a blank page while RapidOCR and
  ONNX Runtime native libraries were first loaded.
- Made the document workbench render immediately and detect OCR capabilities
  asynchronously.
- Added lightweight readiness and health endpoints plus a persistent desktop
  sidecar log for startup diagnostics.
- Included the Magika file-type model required by MarkItDown conversions in
  desktop installers.

## 1.0.0 — 2026-07-31

- Added batches of up to 20 files with sequential conversion, per-file status,
  cancellation, partial-failure handling, individual Markdown downloads and ZIP
  archives.
- Preserved the input basename for every Markdown output and added deterministic
  collision suffixes.
- Added optional ordered multi-file merge with explicit source headings and
  source comments.
- Added SQLite-backed local history, retries, retained source files and unified
  Markdown comparison.
- Extracted RapidOCR, Tesseract and experimental Unlimited-OCR behind a common
  adapter interface.
- Added the Chinese/English document-workbench UI and responsive batch/history
  views.
- Added a Tauri 2 desktop shell with a PyInstaller Python/RapidOCR sidecar,
  ad-hoc-signed Apple Silicon `.app`, and GitHub Actions builds for macOS and
  Windows installers.
