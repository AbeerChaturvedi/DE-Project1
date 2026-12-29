"""Fetch an explicit, inclusive NSE date window without import-time network calls."""
import argparse
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
import tempfile
import time

RAW = Path(__file__).resolve().parents[1] / "raw"


def schedule(start, end, excluded):
    if end < start:
        raise ValueError("End date precedes start date")
    for index in range((end - start).days + 1):
        day = start + timedelta(days=index)
        if day not in excluded:
            yield day


def download(day, directory, provider, refresh=False):
    directory.mkdir(parents=True, exist_ok=True)
    name = day.strftime("cm%d%b%Ybhav.csv")
    dest = directory / name
    if dest.is_file() and dest.stat().st_size and not refresh:
        return "present"
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        provider(day, temp)
        files = list(Path(temp).glob("*.csv"))
        if len(files) != 1 or files[0].name.lower() != name.lower() or not files[0].stat().st_size:
            raise ValueError("Missing, empty or unexpected provider output")
        incoming = files[0]
        if dest.exists():
            if dest.read_bytes() == incoming.read_bytes():
                return "unchanged"
            history = directory / "revisions"
            history.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(dir=history)) / name
            backup.write_bytes(dest.read_bytes())
        incoming.replace(dest)
    return "downloaded"


def fetch_full_report(day, folder):
    # The generic endpoint can fall back to a different schema.
    from jugaad_data.nse import full_bhavcopy_raw
    text = full_bhavcopy_raw(day)
    (Path(folder) / day.strftime("cm%d%b%Ybhav.csv")).write_text(
        text, encoding="utf-8", newline=""
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=date.fromisoformat, required=True)
    parser.add_argument("--end-date", type=date.fromisoformat, required=True)
    parser.add_argument("--exclude", type=date.fromisoformat, action="append", default=[])
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    days = list(schedule(args.start_date, args.end_date, set(args.exclude)))
    if not days:
        parser.error("No days selected")
    if args.dry_run:
        for day in days:
            print(day)
        return
    counts = Counter()
    for day in days:
        try:
            result = download(day, RAW, fetch_full_report, args.refresh)
        except Exception as exc:
            counts["failed"] += 1
            print(day, "failed", type(exc).__name__)
        else:
            counts[result] += 1
            print(day, result)
            if result == "present":
                continue
        time.sleep(1)
    print(dict(counts))
    if counts["failed"]:
        raise SystemExit("Some dates failed. Review the calendar and retry before validation.")


if __name__ == "__main__":
    main()
