import unittest

from version import __version__


class VersionTests(unittest.TestCase):
    def test_version_is_semver(self):
        parts = __version__.split(".")
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(all(part.isdigit() for part in parts[:3]))


if __name__ == "__main__":
    unittest.main()
