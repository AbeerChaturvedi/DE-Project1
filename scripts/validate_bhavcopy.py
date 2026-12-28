from pathlib import Path
import csv
import hashlib
import shutil
import tempfile
import re
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR/"raw"
QUARANTINE_DIR = BASE_DIR/"quarantine"
VALIDATED_DIR = BASE_DIR / "validated"

MIN_FILE_SIZE_BYTES = 50_000
MAX_FILE_SIZE_BYTES = 500_000

EXPECTED_HEADERS = [
    "SYMBOL",
    "OPEN_PRICE",
    "HIGH_PRICE",
    "CLOSE_PRICE",
    "LOW_PRICE",
    "SERIES", "DATE1", "TTL_TRD_QNTY"
]

def validate_file_size(file_path):
    file_size = file_path.stat().st_size
    
    if file_size < MIN_FILE_SIZE_BYTES:
        raise ValueError(
            f"File size too small: {file_size} bytes"
        )
    if file_size > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File size too big: {file_size} bytes"
        )

def validate_header(file_path):
    with open(file_path, "r", encoding = "utf-8") as file:
        first_line = file.readline()
        first_line_lower = first_line.lower()
        
    if "<html" in first_line_lower or "<!doctype" in first_line_lower:
        raise ValueError("HTML content detected")

    columns = [name.strip() for name in next(csv.reader([first_line.lstrip("\ufeff")]))]
    if len(set(columns)) != len(columns):
        raise ValueError("Duplicate header")
    missing = sorted(set(EXPECTED_HEADERS) - set(columns))
    if missing:
        raise ValueError(f"Missing expected headers: {missing}")


def extract_date_from_file_name(file_path):
    match = re.fullmatch(r"cm(\d{2}[a-zA-Z]{3}\d{4})bhav", file_path.stem)
    if not match:
        raise ValueError("Expected cmDDMonYYYYbhav.csv")
    return pd.to_datetime(match[1], format="%d%b%Y").date()


def validate_date_consistency(file_path):
    expected = extract_date_from_file_name(file_path)
    df = pd.read_csv(file_path, dtype="string")
    df.columns = df.columns.str.strip()
    dates = pd.to_datetime(df["DATE1"].str.strip(), format="%d-%b-%Y", errors="coerce")
    if df.empty or dates.isna().any() or not dates.dt.date.eq(expected).all():
        raise ValueError(f"Every DATE1 must match {expected}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_to_validated(file_path):
    """Single writer. Preserve the previous accepted bytes before atomic replacement."""
    VALIDATED_DIR.mkdir(exist_ok=True)
    destination = VALIDATED_DIR / file_path.name
    fingerprint = digest(file_path)
    if destination.exists():
        previous = digest(destination)
        if previous == fingerprint:
            print(f"UNCHANGED: {file_path.name}")
            return
        archive = VALIDATED_DIR / "revisions" / previous
        archive.mkdir(parents=True, exist_ok=True)
        backup = archive / file_path.name
        if not backup.exists():
            shutil.copy2(destination, backup)
        if digest(backup) != previous:
            raise OSError("Revision backup verification failed")
    with tempfile.NamedTemporaryFile(dir=VALIDATED_DIR, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        shutil.copy2(file_path, temporary)
        if digest(temporary) != fingerprint:
            raise OSError("Input changed during copy")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"VALIDATED: {file_path.name} sha256={fingerprint}")


def quarantine_file(file_path, reason):
    QUARANTINE_DIR.mkdir(exist_ok=True)
    destination = QUARANTINE_DIR / file_path.name
    if destination.exists():
        folder = Path(tempfile.mkdtemp(dir=QUARANTINE_DIR))
        destination = folder / file_path.name
    shutil.move(str(file_path), str(destination))
    print(f"QUARANTINED: {file_path.name} ({reason})")


def process_file(file_path):
    try:
        validate_file_size(file_path)
        validate_header(file_path)
        validate_date_consistency(file_path)
    except (ValueError, csv.Error) as error:
        quarantine_file(file_path, str(error))
        return False
    copy_to_validated(file_path)
    return True


def main():
    files = sorted(RAW_DIR.glob("*.csv"))
    if not files:
        raise SystemExit("No raw CSV inputs")
    failures = sum(not process_file(path) for path in files)
    if failures:
        raise SystemExit(f"Quarantined {failures} files. Review before staging.")


if __name__ == "__main__":
    main()
