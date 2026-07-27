import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from mineru_cloud import MineruError, convert_with_mineru


class FakeResponse:
    def __init__(self, *, payload=None, content=b"", status_code=200):
        self._payload = payload
        self.content = content
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, archive):
        self.archive = archive
        self.posts = []
        self.puts = []
        self.gets = []

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        return FakeResponse(
            payload={
                "code": 0,
                "data": {
                    "batch_id": "batch-1",
                    "file_urls": ["https://upload.example/file"],
                },
            }
        )

    def put(self, url, **kwargs):
        self.puts.append((url, kwargs))
        return FakeResponse()

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        if "extract-results" in url:
            return FakeResponse(
                payload={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {
                                "state": "done",
                                "full_zip_url": "https://download.example/result.zip",
                            }
                        ]
                    },
                }
            )
        return FakeResponse(content=self.archive)


def result_archive(markdown="# MinerU result"):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("document/full.md", markdown)
    return output.getvalue()


class MineruCloudTests(unittest.TestCase):
    def test_requires_user_token_or_local_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.png"
            source.write_bytes(b"image")
            with patch("mineru_cloud.get_mineru_token", return_value=None):
                with self.assertRaisesRegex(MineruError, "not configured"):
                    convert_with_mineru(source)

    def test_uploads_and_reads_full_markdown(self):
        session = FakeSession(result_archive("# Cloud Markdown"))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.png"
            source.write_bytes(b"image")
            markdown, engine = convert_with_mineru(
                source,
                api_token="test-token",
                session=session,
            )

        self.assertEqual(markdown, "# Cloud Markdown")
        self.assertEqual(engine, "MinerU Cloud (vlm)")
        request = session.posts[0][1]
        self.assertEqual(request["json"]["files"][0]["name"], "scan.png")
        self.assertTrue(request["json"]["files"][0]["is_ocr"])
        self.assertEqual(
            request["headers"]["Authorization"],
            "Bearer test-token",
        )
        self.assertNotIn("headers", session.puts[0][1])


if __name__ == "__main__":
    unittest.main()
