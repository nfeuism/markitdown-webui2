#!/usr/bin/env python3
"""Stable local launcher used by the macOS LaunchAgent."""

import os

from app import app

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5001")),
        debug=False,
        use_reloader=False,
    )
