# Release and rollback

> **Desktop packaging was removed.** The Tauri shell (`src-tauri/`), PyInstaller
> sidecar (`desktop_sidecar.py` / `.spec`), `desktop/`, npm tooling and
> `.github/workflows/desktop-release.yml` no longer exist. The "Mac app" was just
> a WebView pointing at the localhost WebUI, so the product is now the web page
> itself — users open `http://localhost:5001` in a browser.

## Version source

Release version `1.0.1` is kept in a single place:

- `version.py`

## Clean verification

```bash
python -m unittest discover -s tests -v
python -m compileall -q app.py batch_service.py converter_service.py \
  engines history_store.py local_ocr.py mcp_server.py
node --check scripts/ui-smoke.js
bash -n install.sh install-mcp.sh scripts/bootstrap.sh
```

No `npm ci`, no Tauri CLI, no desktop bundle build.

## Release contents

A release is the source archive / installer scripts only. It no longer attaches
macOS `.app`/DMG or Windows NSIS/MSI installers, and there is no signing or
notarization step to configure.

## Data migration

SQLite migrations run automatically at startup using `PRAGMA user_version`.
Version 1 creates `batches` and `jobs`; MinerU tokens are never written to the
database.

Before an upgrade, back up the application data directory:

- macOS: `~/Library/Application Support/MarkItDownWebUI2`
- Windows: `%LOCALAPPDATA%\MarkItDownWebUI2`

## Rollback

1. Stop the local service (`stop.sh` / `stop.ps1`).
2. Keep the data-directory backup.
3. Check out the previous tag and run `install.sh` / `install.ps1` again.
4. Restore the backup only if the newer version migrated data incompatibly.

The v1 schema is additive and does not modify legacy conversion files.
