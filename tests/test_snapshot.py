import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.load_warehouse import snapshot


class SnapshotTests(unittest.TestCase):
    def test_changed_summary_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            manifest = root / "latest_report_manifest.json"
            hashes = {}
            meta = {"lineage": {"reports": hashes, "contract": "nse-yahoo-v1"}}
            for kind in ("detail", "summary", "by_symbol", "by_field"):
                path = root / (kind + ".csv")
                path.write_bytes(b"nse_symbol\nXYZ\n")
                meta[kind] = str(path)
                hashes[kind] = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest.write_text(json.dumps(meta))
            self.assertEqual(snapshot(manifest)[1], [{"nse_symbol": "XYZ"}])
            (root / "summary.csv").write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "changed after publication"):
                snapshot(manifest)
