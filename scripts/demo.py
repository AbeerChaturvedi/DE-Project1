"""Run a deterministic DE-Project1 demonstration against a trusted local checkout.

Run from its root with: python scripts/demo.py
Or pass the checkout path as the first argument. The working data is synthetic.
The script does not install packages, apply patches or change the checkout.
"""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import date, timedelta
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
import tempfile

SOURCES = [
    "scripts/run_reconciliation_pipeline.py",
    "scripts/check_staged_nse_quality.py",
    "scripts/check_staged_yfinance_quality.py",
    "scripts/reconcile_nse_yfinance.py",
    "scripts/check_reconciliation_quality.py",
    "tests/test_reconciliation_logic.py",
    "config/yfinance_symbol_map.csv",
]
NSE = ("SYMBOL", "SERIES", "trading_date", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE",
       "CLOSE_PRICE", "TTL_TRD_QNTY", "source_file", "source")
YAHOO = ("trading_date", "nse_symbol", "yahoo_ticker", "open_price", "high_price",
         "low_price", "close_price", "adjusted_close", "volume", "source")
FAILURES = ("nse_symbol", "yahoo_ticker", "attempts", "error")
OPTIONAL_TEST = "tests/test_staged_nse_quality.py"
MANIFEST = "staged/reconciliation/latest_report_manifest.json"


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def make_data(work):
    contracts = read_csv(work / "config/yfinance_symbol_map.csv")
    if len(contracts) != 10 or len({r["nse_symbol"] for r in contracts}) != 10:
        raise RuntimeError("This fixture expects the original ten-symbol mapping.")
    labels = (["matched"] * 70 + ["price_mismatch"] * 10 +
              ["volume_mismatch"] * 10 + ["price_and_volume_mismatch"] * 10)
    left, right, expected = [], [], {}
    for i, label in enumerate(labels):
        item = contracts[i % 10]
        sym, ticker = item["nse_symbol"], item["yahoo_ticker"]
        day = i // 10
        d = (date(2026, 2, 2) + timedelta(days=day + 2 * (day // 5))).isoformat()
        value = 100 + i
        close = value + 1
        volume = 1000 + i
        left.append([sym, "EQ", d, value, value + 10, value - 10, close, volume,
                     "synthetic_" + d + ".csv", "NSE_BHAVCOPY"])
        other_price = close + (2 if 70 <= i < 80 or i >= 90 else 0)
        other_volume = volume + (20 if i >= 80 else 0)
        right.append([d, sym, ticker, value, value + 10, value - 10, other_price,
                      other_price, other_volume, "YAHOO_FINANCE"])
        expected[(sym, d)] = label
    write_csv(work / "valid.csv", NSE, left)
    write_csv(work / "other_staged.csv", YAHOO, right)
    write_csv(work / "other_failures.csv", FAILURES, [])
    left[0][NSE.index("CLOSE_PRICE")] = 115  # High is 110. One impossible bar.
    write_csv(work / "invalid.csv", NSE, left)
    return expected


def run(work, name):
    cmd = [sys.executable, "scripts/run_reconciliation_pipeline.py",
           "--nse-input", name, "--yahoo-input", "other_staged.csv"]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("PYTHONPATH", None)
    return subprocess.run(cmd, cwd=work, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=150, text=True,
                          encoding="utf-8", errors="replace", check=False)


def verify_valid(work, expected):
    result = run(work, "valid.csv")
    if result.returncode or "PIPELINE RESULT: PASS" not in result.stdout:
        raise RuntimeError("The valid input did not complete.\n" + result.stdout[-1700:])
    manifest = json.loads((work / MANIFEST).read_text(encoding="utf-8"))
    reports = {}
    for name in ("detail", "summary", "by_symbol", "by_field"):
        report = (work / manifest[name]).resolve()
        if not report.is_relative_to(work):
            raise RuntimeError("Unexpected output path outside the temporary directory.")
        reports[name] = report.read_bytes()
        if name == "detail":
            rows = read_csv(report)
            actual = {(r["nse_symbol"], r["trading_date"]): r["record_status"] for r in rows}
            if len(rows) != len(expected) or actual != expected:
                raise RuntimeError("Unexpected keys, row count or status in the detail file.")
    return reports, result.stdout


def check(repo, work):
    paths = SOURCES.copy()
    if (repo / OPTIONAL_TEST).is_file():
        paths.append(OPTIONAL_TEST)
    for relative in paths:
        dest = work / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(repo / relative, dest)

    expected = make_data(work)
    reports, log = verify_valid(work, expected)
    test_result = next((s for s in log.splitlines() if s.startswith("Ran ")), "Suite completed.")
    print("PASS   All 100 synthetic keys and classifications agree with the labels.")
    for label, count in Counter(expected.values()).items():
        print(f"       {label:<28} {count:>2}")
    print("       " + test_result)
    again, _ = verify_valid(work, expected)
    if reports != again:
        raise RuntimeError("Rerunning the same input changed at least one of four CSV reports.")
    print("PASS   All four CSV reports are byte-identical on replay.")
    missing = run(work, "absent.csv")
    if missing.returncode == 0 or (work / MANIFEST).exists():
        raise RuntimeError("Missing input left a published manifest.")
    bad = run(work, "invalid.csv")
    if bad.returncode == 0:
        print("FAIL   The pipeline accepted a close of 115 above the high of 110.")
        print("       The staged NSE checker needs to reject the invalid bar.")
        return 1
    if ("CLOSE_PRICE outside HIGH/LOW rows: 1" not in bad.stdout or
            "Check staged NSE quality failed" not in bad.stdout or
            "STEP 2/" in bad.stdout or (work / MANIFEST).exists()):
        raise RuntimeError("Expected rejection at stage 1 without a current manifest.\n"
                           + bad.stdout[-1400:])
    print("PASS   Invalid close rejected at stage 1. No current manifest survived.")
    return 0


def main():
    parser = ArgumentParser(description="Evaluate synthetic inputs in a temporary copy.")
    parser.add_argument("repo", nargs="?", type=Path, default=Path.cwd(),
                        help="Trusted DE-Project1 checkout. Defaults to the working directory.")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="nse-portfolio-") as folder:
            return check(args.repo.resolve(), Path(folder).resolve())
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print("ERROR  " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
