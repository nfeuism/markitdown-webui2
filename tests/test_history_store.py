import tempfile
import unittest
from pathlib import Path

from history_store import HistoryStore, SCHEMA_VERSION


class HistoryStoreTests(unittest.TestCase):
    def test_schema_migration_and_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HistoryStore(Path(directory) / "history.sqlite3")
            store.create_batch(
                {
                    "id": "batch",
                    "ocr_engine": "auto",
                    "tesseract_languages": "chi_sim+eng",
                    "merge_requested": True,
                    "total_files": 1,
                }
            )
            store.create_job(
                {
                    "id": "job",
                    "batch_id": "batch",
                    "source_name": "输入.pdf",
                    "source_path": "/tmp/input.pdf",
                    "output_name": "输入.md",
                }
            )
            store.update_job("job", status="completed", output_path="/tmp/输入.md")
            payload = store.get_batch("batch")
            self.assertTrue(payload["merge_requested"])
            self.assertEqual(payload["jobs"][0]["output_name"], "输入.md")
            with store._connect() as connection:
                self.assertEqual(
                    connection.execute("PRAGMA user_version").fetchone()[0],
                    SCHEMA_VERSION,
                )


if __name__ == "__main__":
    unittest.main()
