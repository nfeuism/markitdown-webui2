import json
import re
import unittest
from pathlib import Path

from version import __version__


class VersionTests(unittest.TestCase):
    def test_release_versions_match(self):
        root = Path(__file__).resolve().parents[1]
        package_version = json.loads((root / "package.json").read_text())["version"]
        tauri_version = json.loads(
            (root / "src-tauri" / "tauri.conf.json").read_text()
        )["version"]
        cargo_text = (root / "src-tauri" / "Cargo.toml").read_text()
        cargo_version = re.search(
            r'^\s*version\s*=\s*"([^"]+)"',
            cargo_text,
            re.MULTILINE,
        ).group(1)
        self.assertEqual(
            {__version__, package_version, tauri_version, cargo_version},
            {__version__},
        )
        sidecar_spec = (root / "desktop_sidecar.spec").read_text()
        self.assertIn('"magika"', sidecar_spec)


if __name__ == "__main__":
    unittest.main()
