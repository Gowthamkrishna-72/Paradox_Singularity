import csv
import hashlib
import os
import tempfile
import zipfile
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[2]

SOURCE_DIR = PROJECT_ROOT / "data" / "raw" / "historical_2021_2026"
OUTPUT_DIR = SOURCE_DIR / "extracted"

LOG_DIR = PROJECT_ROOT / "data" / "logs"
LOG_FILE = LOG_DIR / "historical_extraction_log.csv"


def file_hash(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def log_result(archive, status, message):
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    exists = LOG_FILE.exists()

    with open(LOG_FILE, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        if not exists:
            writer.writerow([
                "timestamp", "archive", "status", "message"
            ])

        writer.writerow([
            datetime.now().isoformat(timespec="seconds"),
            archive,
            status,
            message
        ])


def validate_archive(path):
    if not zipfile.is_zipfile(path):
        return False, "Invalid ZIP archive"

    try:
        with zipfile.ZipFile(path, "r") as archive:

            csv_files = [
                item for item in archive.infolist()
                if not item.is_dir()
                and item.filename.lower().endswith(".csv")
            ]

            if not csv_files:
                return False, "No CSV files found"

            if archive.testzip() is not None:
                return False, "Corrupted ZIP member"

            return True, csv_files

    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        return False, str(error)


def extract_archive(path):
    valid, result = validate_archive(path)

    if not valid:
        log_result(path.name, "FAILED", result)
        return 0, 1

    extracted = 0
    failed = 0

    with zipfile.ZipFile(path, "r") as archive:

        csv_files = result

        names = [Path(item.filename).name for item in csv_files]

        if (
            any(not name or name in (".", "..") for name in names)
            or len(names) != len(set(names))
        ):
            log_result(
                path.name,
                "FAILED",
                "Unsafe or duplicate CSV filenames"
            )
            return 0, 1

        for item in csv_files:

            filename = Path(item.filename).name
            destination = OUTPUT_DIR / filename
            temporary_path = None

            try:
                with tempfile.NamedTemporaryFile(
                    dir=OUTPUT_DIR,
                    suffix=".part",
                    delete=False
                ) as temporary:

                    temporary_path = Path(temporary.name)

                    with archive.open(item) as source:
                        for chunk in iter(
                            lambda: source.read(1024 * 1024),
                            b""
                        ):
                            temporary.write(chunk)

                if destination.exists():

                    if file_hash(destination) == file_hash(temporary_path):
                        log_result(
                            path.name,
                            "SKIPPED",
                            f"{filename} already exists and matches"
                        )
                    else:
                        log_result(
                            path.name,
                            "CONFLICT",
                            f"{filename} exists with different content"
                        )
                        failed += 1

                else:
                    os.replace(temporary_path, destination)
                    temporary_path = None

                    log_result(
                        path.name,
                        "SUCCESS",
                        f"Extracted {filename}"
                    )

                    extracted += 1

            except Exception as error:
                log_result(path.name, "FAILED", str(error))
                failed += 1

            finally:
                if temporary_path and temporary_path.exists():
                    temporary_path.unlink()

    return extracted, failed


def main():
    print("\nSINGULARITY HISTORICAL DATA EXTRACTION")
    print("--------------------------------------")

    if not SOURCE_DIR.exists():
        print(f"ERROR: Directory not found: {SOURCE_DIR}")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    archives = sorted(SOURCE_DIR.glob("*.zip"))

    if not archives:
        print("No ZIP archives found.")
        return

    total_extracted = 0
    total_failed = 0

    print(f"Archives found: {len(archives)}")

    for index, path in enumerate(archives, start=1):

        print(f"\n[{index}/{len(archives)}] {path.name}")

        extracted, failed = extract_archive(path)

        total_extracted += extracted
        total_failed += failed

    print("\nEXTRACTION SUMMARY")
    print("------------------")
    print(f"Archives processed: {len(archives)}")
    print(f"Files extracted: {total_extracted}")
    print(f"Failures/conflicts: {total_failed}")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Log file: {LOG_FILE}")


if __name__ == "__main__":
    main()