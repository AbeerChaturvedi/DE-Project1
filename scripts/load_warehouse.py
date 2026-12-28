"""Load a single published pipeline snapshot. Connection settings use libpq PG* variables."""
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "staged/reconciliation/latest_report_manifest.json"


def snapshot(path=MANIFEST):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    meta = manifest["lineage"]
    if meta["contract"] != "nse-yahoo-v1":
        raise ValueError("Unknown contract")
    for kind in ("detail", "summary", "by_field", "by_symbol"):
        report = Path(manifest[kind]).resolve()
        if report.parent != path.parent.resolve():
            raise ValueError("Unexpected report location")
        contents = report.read_bytes()
        if hashlib.sha256(contents).hexdigest() != meta["reports"][kind]:
            raise ValueError(f"Report changed after publication: {kind}")
        if kind == "detail":
            rows = list(csv.DictReader(io.StringIO(contents.decode("utf-8-sig"))))
    return meta, rows


def main():
    import psycopg
    from psycopg.types.json import Jsonb

    meta, rows = snapshot()
    with psycopg.connect() as conn:
        conn.execute((ROOT / "sql/warehouse.sql").read_text(encoding="utf-8"))
        count = conn.execute("SELECT reconciliation.ingest(%s, %s)",
                             (Jsonb(meta), Jsonb(rows))).fetchone()[0]
    print(f"Committed {count} observations")


if __name__ == "__main__":
    main()
