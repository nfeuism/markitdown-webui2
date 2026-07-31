#!/usr/bin/env python3
"""Build and rename the Python sidecar for Tauri's current target triple."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    subprocess.run(
        [os.fspath(Path(os.sys.executable)), "-m", "PyInstaller", "--clean", "--noconfirm", "desktop_sidecar.spec"],
        cwd=ROOT,
        check=True,
    )
    target = subprocess.check_output(
        ["rustc", "--print", "host-tuple"],
        cwd=ROOT,
        text=True,
    ).strip()
    extension = ".exe" if os.name == "nt" else ""
    source = ROOT / "dist" / f"markitdown-sidecar{extension}"
    destination = (
        ROOT
        / "src-tauri"
        / "binaries"
        / f"markitdown-sidecar-{target}{extension}"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    destination.chmod(destination.stat().st_mode | 0o111)
    print(destination)


if __name__ == "__main__":
    main()
