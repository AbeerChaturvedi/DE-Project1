import argparse
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import validate_bhavcopy as raw, stage_nse_bhavcopy as staging
from scripts import check_staged_yfinance_quality as yahoo
from scripts.reconcile_nse_yfinance import non_negative_float


class InputTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "cm01Apr2022bhav.csv"
        self.header = "SYMBOL,SERIES,OPEN_PRICE,HIGH_PRICE,LOW_PRICE,CLOSE_PRICE,TTL_TRD_QNTY,DATE1\n"
        self.row = "XYZ,EQ,10,11,9,10,100,01-Apr-2022\n"
        self.path.write_text(self.header + self.row)
        self.dest = self.path.parent / "validated"
        mock = patch.multiple(raw, VALIDATED_DIR=self.dest, MIN_FILE_SIZE_BYTES=1,
                              QUARANTINE_DIR=self.path.parent / "quarantine")
        mock.start()
        self.addCleanup(mock.stop)

    def test_later_date_and_repeated_quarantine(self):
        for version in ("02-Apr-2022", "bad"):
            self.path.write_text(self.header + self.row + self.row.replace("01-Apr-2022", version))
            self.assertFalse(raw.process_file(self.path))
        self.assertEqual(len(list(self.path.parent.glob("quarantine/**/*.csv"))), 2)

    def test_exact_headers(self):
        for bad in ("NOT_SYMBOL", "SERIES", "<html>"):
            self.path.write_text(self.header.replace("SYMBOL", bad))
            with self.assertRaises(ValueError):
                raw.validate_header(self.path)

    def test_replay_then_correct(self):
        original = self.path.read_bytes()
        for _ in range(2):
            self.assertTrue(raw.process_file(self.path))
        self.assertFalse((self.dest / "revisions").exists())
        self.path.write_text(self.header + self.row.replace("100,", "200,"))
        self.assertTrue(raw.process_file(self.path))
        self.assertEqual((self.dest / self.path.name).read_bytes(), self.path.read_bytes())
        self.assertEqual(next(self.dest.glob("revisions/*/*.csv")).read_bytes(), original)

    def test_io_failure_preserves_source(self):
        with patch.object(raw, "copy_to_validated", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                raw.process_file(self.path)
        self.assertTrue(self.path.exists())

    def test_missing_symbol_stays_missing(self):
        self.path.write_text(self.header + self.row.replace("XYZ", ""))
        self.assertTrue(pd.isna(staging.stage_single_file(self.path).SYMBOL.iloc[0]))

    def test_invalid_tolerances(self):
        for value in ("nan", "inf", "-inf", "-1"):
            with self.assertRaises(argparse.ArgumentTypeError):
                non_negative_float(value)

    def test_yahoo_bad_values(self):
        mapping = pd.read_csv(yahoo.DEFAULT_MAPPING_PATH)
        rows = [["2026-02-02", sym, ticker, 10, 11, 9, 10, 10, 100, "YAHOO_FINANCE"]
                for sym, ticker in mapping.itertuples(index=False)]
        df = pd.DataFrame(rows, columns=yahoo.EXPECTED_COLUMNS)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(yahoo.run_quality_checks(df, mapping))
            for key, value in (("high_price", float("inf")), ("volume", 0.5), ("low_price", 0)):
                self.assertTrue(yahoo.run_quality_checks(df.assign(**{key: value}), mapping))
