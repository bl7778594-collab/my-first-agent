import codecs
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import digest_schema as ds


SAMPLE = Path(__file__).parent / "digests" / "2026-12-29.json"


class DigestTests(unittest.TestCase):
    def test_invalid_items(self):
        for field, value in [("type", "video"), ("read_status", "done"),
                             ("tags", [1]), ("pdf_url", None), ("title", "")]:
            with self.subTest(field=field):
                data = ds.load_digest(SAMPLE)
                data["items"][0][field] = value
                with self.assertRaisesRegex(ValueError, field):
                    ds.validate_digest(data)

    def test_duplicates(self):
        for field in ("id", "url"):
            with self.subTest(field=field):
                data = ds.load_digest(SAMPLE)
                data["items"][1][field] = data["items"][0][field]
                with self.assertRaisesRegex(ValueError, field):
                    ds.validate_digest(data)

    def test_counts_and_missing_field(self):
        data = ds.load_digest(SAMPLE)
        data["counts"]["papers"] += 1
        with self.assertRaisesRegex(ValueError, "counts"):
            ds.validate_digest(data)
        data = ds.load_digest(SAMPLE)
        del data["items"][3]["pdf_url"]
        with self.assertRaisesRegex(ValueError, "pdf_url"):
            ds.validate_digest(data)

    def test_csv(self):
        data = ds.load_digest(SAMPLE)
        with TemporaryDirectory(dir=SAMPLE.parent) as folder:
            path = Path(folder) / "test.csv"
            ds.export_csv(data, path)
            self.assertTrue(path.read_bytes().startswith(codecs.BOM_UTF8))
            with path.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 6)
            for row, item in zip(rows, data["items"]):
                self.assertEqual(row["Date"], data["digest_date"])
                self.assertEqual(row["PDF"], item["pdf_url"] or "")
                self.assertEqual(row["Type"], "Paper" if item["type"] == "paper" else "Blog")
                self.assertEqual(row["Topics"], ",".join(item["tags"]))
                self.assertEqual(row["Status"], item["read_status"].replace("_", " ").title())

    def test_history(self):
        a, b = ds.load_digest(SAMPLE)["items"][:2]
        with TemporaryDirectory(dir=SAMPLE.parent) as folder:
            path = Path(folder) / "seen.json"
            self.assertFalse(ds.is_seen(a, ds.load_seen(path)))
            ds.mark_seen([a], path)
            seen = ds.load_seen(path)
            self.assertTrue(ds.is_seen(dict(b, id=a["id"]), seen))
            self.assertTrue(ds.is_seen(dict(b, url=a["url"]), seen))
            self.assertFalse(ds.is_seen(b, seen))
            ds.mark_seen([a, b], path)
            self.assertEqual(ds.load_seen(path)["ids"], {a["id"], b["id"]})


if __name__ == "__main__":
    unittest.main()
