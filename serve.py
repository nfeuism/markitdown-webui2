#!/usr/bin/env python3
"""Stable local launcher used by the macOS LaunchAgent."""

import os
import sys

# Isolate from any parent venv that may pollute sys.path (e.g. Hermes Agent's
# bundled venv with incompatible C extensions).  The project's own .venv
# site-packages must come first so that Pillow, onnxruntime, and other native
# dependencies load from the correct installation.
_VENV = os.path.dirname(os.path.dirname(sys.executable))
_SITE_PACKAGES = os.path.join(_VENV, "Lib", "site-packages") if os.name == "nt" else os.path.join(
    _VENV, "lib", f"python{sys.version_info.major}.{sys.version_info.minor}", "site-packages"
)
if os.path.isdir(_SITE_PACKAGES):
    # Remove any stale entry (in case the launcher was already on sys.path)
    while _SITE_PACKAGES in sys.path:
        sys.path.remove(_SITE_PACKAGES)
    sys.path.insert(0, _SITE_PACKAGES)

from app import app

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5001")),
        debug=False,
        use_reloader=False,
    )
