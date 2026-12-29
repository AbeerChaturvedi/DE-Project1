"""Exercise the actual exit behavior the pipeline runner relies on."""
import contextlib
import csv
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import check_staged_nse_quality as quality


class StagedNseQualityTests(unittest.TestCase):
    def run_check(self, edits=None, *, copies=1, drop=None):
        row = dict(
            SYMBOL="EXAMPLE", SERIES="EQ", trading_date="2026-02-02",
            OPEN_PRICE=100, HIGH_PRICE=110, LOW_PRICE=90, CLOSE_PRICE=101,
            TTL_TRD_QNTY=1000, source_file="synthetic.csv", source="NSE_BHAVCOPY",
        )
        row.update(edits or {})
        if drop:
            del row[drop]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(row))
                writer.writeheader()
                writer.writerows([row] * copies)
            argv = ["check_staged_nse_quality.py", "--input", str(path)]
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                quality.main()

    def reject(self, *args, **kwargs):
        with self.assertRaises(SystemExit) as caught:
            self.run_check(*args, **kwargs)
        self.assertNotIn(caught.exception.code, (None, 0))

    def test_valid_limits_and_optional_null_pass(self):
        self.run_check({"OPEN_PRICE": 90, "CLOSE_PRICE": 110, "unused": ""})

    def test_close_above_high_fails(self):
        self.reject({"CLOSE_PRICE": 115})

    def test_other_impossible_prices_fail(self):
        for bad in ({"HIGH_PRICE": 80}, {"OPEN_PRICE": 89}, {"CLOSE_PRICE": 89}):
            with self.subTest(bad=bad):
                self.reject(bad)

    def test_non_positive_volume_fails(self):
        for volume in (0, -1):
            with self.subTest(volume=volume):
                self.reject({"TTL_TRD_QNTY": volume})

    def test_invalid_contract(self):
        for bad in ({"SYMBOL": " example "}, {"source": "other"}, {"SERIES": "BE"},
                    {"LOW_PRICE": 0}, {"LOW_PRICE": -1}, {"TTL_TRD_QNTY": 0.5},
                    {"trading_date": "2026-02-30"}, {"trading_date": "20260202"}):
            with self.subTest(bad=bad):
                self.reject(bad)

    def test_duplicate_key_fails(self):
        self.reject(copies=2)

    def test_missing_or_invalid_required_values_fail(self):
        for bad in ({"trading_date": "bad"}, {"SYMBOL": "  "}, {"source_file": ""},
                    {"HIGH_PRICE": "inf"}, {"CLOSE_PRICE": "xyz"}, {"LOW_PRICE": ""}):
            with self.subTest(bad=bad):
                self.reject(bad)

    def test_empty_file_with_header_fails(self):
        self.reject(copies=0)

    def test_missing_column_still_fails(self):
        with self.assertRaisesRegex(ValueError, "Missing required columns"):
            self.run_check(drop="SYMBOL")


if __name__ == "__main__":
    unittest.main()
