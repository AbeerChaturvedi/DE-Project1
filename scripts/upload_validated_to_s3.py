from pathlib import Path
import argparse
import pandas as pd
import hashlib
import os

BASE_DIR = Path(__file__).resolve().parent.parent # scripts/ -> project root
VALIDATED_DIR = BASE_DIR / "validated"

BUCKET_NAME = os.getenv("NSE_S3_BUCKET")
AWS_PROFILE = os.getenv("AWS_PROFILE", "project1-s3")

DEFAULT_MAX_FILES_TO_UPLOAD = 50

def positive_int(value):
    value = int(value)
    if value <= 0:
        raise argparse.ArgumentTypeError("Limit must be a positive integer")
    return value

def parse_args():
    parser = argparse.ArgumentParser(
        description = "Upload validated NSE Bhavcopy files to date-partitioned S3 paths."
    )
    parser.add_argument(
        "--limit",
        type = positive_int,
        default = DEFAULT_MAX_FILES_TO_UPLOAD,
        help = f"Maximum number of validated files to consider for upload. Default: {DEFAULT_MAX_FILES_TO_UPLOAD}",
    )

    parser.add_argument("--revision", action="store_true",
                        help="Store content-addressed corrections separately from canonical keys")
    parser.add_argument("--dry-run", action="store_true", help="Print selected keys without AWS access")
    parser.add_argument("--after", help="Resume after this exact filename in filename order")
    return parser.parse_args()

def extract_date_from_file_name(file_path):
    filename = file_path.stem
    date_portion = filename[2:11]

    return pd.to_datetime(
        date_portion,
        format="%d%b%Y"
    ).date()


def build_s3_key(file_path):
    file_date = extract_date_from_file_name(file_path)

    return (
        f"validated/nse_bhavcopy/"
        f"year={file_date.year}/"
        f"month={file_date.month:02d}/"
        f"day={file_date.day:02d}/"
        f"{file_path.name}"
    )


def selected_files(directory, limit, after=None):
    files = sorted(directory.glob("*.csv"), key=lambda path: path.name)
    if after:
        if not any(path.name == after for path in files):
            raise ValueError("Cursor not found in validated files")
        files = [path for path in files if path.name > after]
    return files[:limit]


def revision_key(path, data):
    partition = build_s3_key(path).split("/", 2)[2].rsplit("/", 1)[0]
    digest = hashlib.sha256(data).hexdigest()
    return f"validated/nse_revisions/{partition}/sha256={digest}/{path.name}"


def object_exists(s3_client, bucket_name, s3_key):
    from botocore.exceptions import ClientError
    try:
        s3_client.head_object(
            Bucket=bucket_name,
            Key=s3_key
        )
        return True

    except ClientError as error:
        error_code = error.response["Error"]["Code"]

        if error_code == "404":
            return False

        raise


def upload_file_to_s3(s3_client, file_path, revision=False):
    data = file_path.read_bytes()
    s3_key = revision_key(file_path, data) if revision else build_s3_key(file_path)

    if object_exists(s3_client, BUCKET_NAME, s3_key):
        print(f"Already exists, skipping: s3://{BUCKET_NAME}/{s3_key}")
        return "Skipped"

    s3_client.put_object(
        Bucket=BUCKET_NAME, Key=s3_key, Body=data, IfNoneMatch="*",
        Metadata={"sha256": hashlib.sha256(data).hexdigest()},
    )

    print(f"Uploaded: {file_path.name}")
    print(f"S3 path: s3://{BUCKET_NAME}/{s3_key}")

    return "Uploaded"

def main():
    args = parse_args()
    upload_limit = args.limit

    files_to_upload = selected_files(VALIDATED_DIR, upload_limit, args.after)
    if not files_to_upload:
        print("No selected files")
        return
    if args.dry_run:
        for path in files_to_upload:
            print(revision_key(path, path.read_bytes()) if args.revision else build_s3_key(path))
        print("Last selected:", files_to_upload[-1].name)
        return
    if not BUCKET_NAME:
        raise SystemExit("Set NSE_S3_BUCKET for an authorized live upload or use --dry-run")
    import boto3
    session = boto3.Session(profile_name=AWS_PROFILE)
    s3_client = session.client("s3")

    uploaded_count = 0
    skipped_count = 0
    failed_count = 0


    print(f"Upload limit: {upload_limit}")
    print(f"Selected {len(files_to_upload)} files for upload.")

    for file_path in files_to_upload:
        try:
            result = upload_file_to_s3(s3_client, file_path, args.revision)

            if result == "Uploaded":
                uploaded_count += 1
            elif result == "Skipped":
                skipped_count += 1

        except Exception as error:
            failed_count += 1
            print(f"FAILED: {file_path.name}")
            print(f"Error type: {type(error).__name__}")

    print("Upload summary")
    print(f"Uploaded: {uploaded_count}")
    print(f"Skipped: {skipped_count}")
    print(f"Failed: {failed_count}")
    if failed_count:
        raise SystemExit("Retry this batch before advancing the cursor")
    print("Last selected:", files_to_upload[-1].name)

if __name__ == "__main__":
    main()
