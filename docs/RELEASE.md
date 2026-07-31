# Release and rollback

## Version source

Release version `1.0.0` is kept in:

- `version.py`
- `package.json`
- `src-tauri/Cargo.toml`
- `src-tauri/tauri.conf.json`

All four values must match before a tag is created.

## Clean verification

```bash
python -m unittest discover -s tests -v
python -m compileall -q app.py batch_service.py converter_service.py \
  desktop_sidecar.py engines history_store.py local_ocr.py mcp_server.py
npm ci
node --check scripts/ui-smoke.js
```

For a local Apple Silicon desktop build:

```bash
python -m pip install "pyinstaller>=6.11,<7"
python scripts/build_desktop_sidecar.py
npm run desktop:build -- --bundles app,dmg
```

A `v*` tag starts `.github/workflows/desktop-release.yml`, which builds a macOS
app/DMG and Windows NSIS/MSI installers and attaches them to a GitHub Release.

## Data migration

SQLite migrations run automatically at startup using `PRAGMA user_version`.
Version 1 creates `batches` and `jobs`; MinerU tokens are never written to the
database.

Before an upgrade, back up the application data directory:

- macOS: `~/Library/Application Support/MarkItDownWebUI2`
- Windows: `%LOCALAPPDATA%\MarkItDownWebUI2`

## Rollback

1. Stop the app or local service.
2. Keep the data-directory backup.
3. Install the previous GitHub Release or check out the previous tag.
4. Restore the backup only if the newer version migrated data incompatibly.

The v1 schema is additive and does not modify legacy conversion files.

## Signing status

macOS local and CI builds use ad-hoc signing with the library-validation
entitlement needed by the PyInstaller sidecar. Windows installers are unsigned.
Production notarization and trusted publisher signing require owner-provided
Apple and Windows certificates in GitHub Actions secrets.
