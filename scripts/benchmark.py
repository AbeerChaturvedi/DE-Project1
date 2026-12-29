"""Repeat the controlled pipeline in disposable directories, excluding unit test time."""
import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from shutil import copyfile

import pandas as pd
from demo import SOURCES, make_data, MANIFEST, read_csv

root = Path(__file__).resolve().parents[1]


def once():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        for relative in SOURCES:
            dest = work / relative
            dest.parent.mkdir(exist_ok=True, parents=True)
            copyfile(root / relative, dest)
        expected = make_data(work)
        start = time.perf_counter()
        subprocess.run([sys.executable, "scripts/run_reconciliation_pipeline.py",
                        "--nse-input", "valid.csv", "--yahoo-input", "other_staged.csv",
                        "--skip-tests"], cwd=work, check=True, stdout=subprocess.DEVNULL)
        elapsed = time.perf_counter() - start
        paths = json.loads((work / MANIFEST).read_text())
        rows = read_csv(work / paths["detail"])
        if len(rows) != len(expected) or {
            (row["nse_symbol"], row["trading_date"]): row["record_status"] for row in rows
        } != expected:
            raise RuntimeError("Benchmark output differs from expected data")
        return round(elapsed, 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    runs = parser.parse_args().runs
    if runs < 1:
        parser.error("Specify at least one run")
    times = [once() for _ in range(runs)]
    print(json.dumps(dict(platform=platform.system(), python=platform.python_version(),
                          pandas=pd.__version__, keys=100, seconds=times,
                          median_seconds=statistics.median(times))))
