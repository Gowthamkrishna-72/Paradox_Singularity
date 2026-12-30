import csv
import os
import time
import zipfile
import urllib.request
import urllib.error

from datetime import date, timedelta


# ============================================================
# CONFIGURATION
# ============================================================

START_DATE = date(2021, 12, 27)
END_DATE = date(2026, 12, 26)

RAW_DIR = os.path.join("data", "raw", "historical_2021_2026")
LOG_DIR = os.path.join("data", "logs")
LOG_FILE = os.path.join(LOG_DIR, "historical_download_log.csv")

DELAY_SECONDS = 2
MAX_RETRIES = 3
TIMEOUT_SECONDS = 45


# ============================================================
# NSE DOWNLOAD URL
# ============================================================

def get_download_url(day):

    if day < date(2024, 7, 8):
        date_string = day.strftime("%d%b%Y").upper()
        month = day.strftime("%b").upper()
        year = day.strftime("%Y")

        filename = f"cm{date_string}bhav.csv.zip"

        url = (
            "https://nsearchives.nseindia.com/content/historical/"
            f"EQUITIES/{year}/{month}/{filename}"
        )
    else:
        filename = (
            "BhavCopy_NSE_CM_0_0_0_"
            f"{day.strftime('%Y%m%d')}_F_0000.csv.zip"
        )

        url = (
            "https://nsearchives.nseindia.com/content/cm/"
            f"{filename}"
        )

    return url, filename


# ============================================================
# DOWNLOAD LOG - ONE LATEST RECORD PER DATE
# ============================================================

def write_log(day, status, message):

    os.makedirs(LOG_DIR, exist_ok=True)

    rows = {}

    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                if row.get("date"):
                    rows[row["date"]] = row

    rows[day.isoformat()] = {
        "date": day.isoformat(),
        "status": status,
        "message": message
    }

    temporary_log = LOG_FILE + "." + str(os.getpid()) + ".tmp"

    try:
        with open(temporary_log, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["date", "status", "message"]
            )
            writer.writeheader()

            for key in sorted(rows):
                writer.writerow(rows[key])

            file.flush()
            os.fsync(file.fileno())

        for attempt in range(6):
            try:
                os.replace(temporary_log, LOG_FILE)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(1)

    finally:
        if os.path.exists(temporary_log):
            os.remove(temporary_log)


# ============================================================
# ZIP VALIDATION
# ============================================================

def validate_zip(zip_path):

    if not zipfile.is_zipfile(zip_path):
        return False

    try:
        with zipfile.ZipFile(zip_path, "r") as archive:

            files = [
                name for name in archive.namelist()
                if name.lower().endswith(".csv")
            ]

            if not files:
                return False

            if archive.testzip() is not None:
                return False

        return True

    except (zipfile.BadZipFile, OSError):
        return False


# ============================================================
# DOWNLOAD ONE FILE
# ============================================================

def download_file(day):

    url, filename = get_download_url(day)
    zip_path = os.path.join(RAW_DIR, filename)

    if os.path.exists(zip_path):

        if validate_zip(zip_path):
            print(f"SKIPPED: {day} - Valid file already exists")
            write_log(day, "SKIPPED", "Valid file already exists")
            return "SKIPPED"

        print(f"INVALID EXISTING FILE: {day}")
        os.remove(zip_path)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "*/*"
        }
    )

    message = "Unknown error"

    for attempt in range(1, MAX_RETRIES + 1):

        temporary_path = zip_path + ".part"

        try:
            with urllib.request.urlopen(
                request,
                timeout=TIMEOUT_SECONDS
            ) as response:
                content = response.read()

            with open(temporary_path, "wb") as file:
                file.write(content)

            if not validate_zip(temporary_path):
                raise ValueError(
                    "Downloaded file is not a valid Bhavcopy ZIP"
                )

            os.replace(temporary_path, zip_path)

            print(f"DOWNLOADED: {day}")

            write_log(
                day,
                "SUCCESS",
                "Downloaded and ZIP validated"
            )

            return "SUCCESS"

        except urllib.error.HTTPError as error:

            message = f"HTTP error {error.code}: {error.reason}"

            if error.code == 404:
                print(f"NOT AVAILABLE: {day}")
                write_log(
                    day,
                    "NOT_AVAILABLE",
                    "NSE archive returned HTTP 404"
                )
                return "NOT_AVAILABLE"

        except Exception as error:
            message = str(error)

        finally:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)

        print(
            f"ATTEMPT {attempt}/{MAX_RETRIES} FAILED: "
            f"{day} - {message}"
        )

        if attempt < MAX_RETRIES:
            time.sleep(DELAY_SECONDS * attempt)

    write_log(day, "FAILED", message)
    print(f"FAILED: {day} - {message}")

    return "FAILED"


# ============================================================
# MAIN
# ============================================================

def main():

    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

    if START_DATE > END_DATE:
        raise ValueError("START_DATE must not be after END_DATE")

    total_days = (END_DATE - START_DATE).days + 1

    trading_weekdays = sum(
        1
        for offset in range(total_days)
        if (START_DATE + timedelta(days=offset)).weekday() < 5
    )

    counts = {
        "SUCCESS": 0,
        "SKIPPED": 0,
        "NOT_AVAILABLE": 0,
        "FAILED": 0
    }

    current_date = START_DATE
    processed = 0

    print("=" * 65)
    print("NSE HISTORICAL BHAVCOPY DOWNLOADER")
    print("=" * 65)

    print(f"Start date: {START_DATE}")
    print(f"End date:   {END_DATE}")
    print(f"Weekdays:   {trading_weekdays}")
    print(f"Output:     {RAW_DIR}")

    print("\nStarting download...\n")

    try:
        while current_date <= END_DATE:

            if current_date.weekday() < 5:

                status = download_file(current_date)

                counts[status] += 1
                processed += 1

                percentage = processed / trading_weekdays * 100

                print(
                    f"PROGRESS: {processed}/{trading_weekdays} "
                    f"({percentage:.2f}%)"
                )

                time.sleep(DELAY_SECONDS)

            current_date += timedelta(days=1)

    except KeyboardInterrupt:
        print("\nDownload interrupted by user.")

    print("\n" + "=" * 65)
    print("DOWNLOAD SUMMARY")
    print("=" * 65)

    print(f"Weekdays processed: {processed}/{trading_weekdays}")

    for status, count in counts.items():
        print(f"{status:15}: {count}")

    print(f"Remaining:        {trading_weekdays - processed}")
    print(f"Download log:     {LOG_FILE}")

    print(
        "\nNOTE: Weekday checks include exchange holidays. "
        "HTTP 404 does not independently confirm an exchange holiday."
    )

    print("Valid existing ZIP files will be skipped on subsequent runs.")


if __name__ == "__main__":
    main()
