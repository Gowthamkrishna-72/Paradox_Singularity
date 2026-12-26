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
            "https://nsearchives.nseindia.com/content/"
            f"BhavCopy/{filename}"
        )

    return url, filename


# ============================================================
# DOWNLOAD LOG
# ============================================================

def write_log(day, status, message):

    os.makedirs(LOG_DIR, exist_ok=True)

    file_exists = os.path.exists(LOG_FILE)

    with open(
        LOG_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.writer(file)

        if not file_exists:
            writer.writerow([
                "date",
                "status",
                "message"
            ])

        writer.writerow([
            day.isoformat(),
            status,
            message
        ])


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

            bad_file = archive.testzip()

            if bad_file is not None:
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
            return

        print(f"INVALID EXISTING FILE: {day}")

        os.remove(zip_path)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "*/*"
        }
    )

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

                os.remove(temporary_path)

                raise ValueError("Downloaded file is not a valid Bhavcopy ZIP")

            os.replace(temporary_path, zip_path)

            print(f"DOWNLOADED: {day}")

            write_log(
                day,
                "SUCCESS",
                "Downloaded and ZIP validated"
            )

            return

        except urllib.error.HTTPError as error:

            if os.path.exists(temporary_path):
                os.remove(temporary_path)

            if error.code == 404:

                print(f"NOT AVAILABLE: {day}")

                write_log(
                    day,
                    "NOT_AVAILABLE",
                    "NSE archive returned HTTP 404"
                )

                return

            message = f"HTTP error {error.code}: {error.reason}"

        except Exception as error:

            if os.path.exists(temporary_path):
                os.remove(temporary_path)

            message = str(error)

        print(
            f"ATTEMPT {attempt}/{MAX_RETRIES} FAILED: "
            f"{day} - {message}"
        )

        if attempt < MAX_RETRIES:
            time.sleep(DELAY_SECONDS * attempt)

    write_log(day, "FAILED", message)

    print(f"FAILED: {day} - {message}")


# ============================================================
# MAIN
# ============================================================

def main():

    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

    if START_DATE > END_DATE:
        raise ValueError("START_DATE must not be after END_DATE")

    current_date = START_DATE

    total_days = 0
    trading_weekdays = 0

    print("=" * 60)
    print("NSE HISTORICAL BHAVCOPY DOWNLOADER")
    print("=" * 60)

    print(f"Start date: {START_DATE}")
    print(f"End date:   {END_DATE}")
    print(f"Output:     {RAW_DIR}")

    print("\nStarting download...\n")

    while current_date <= END_DATE:

        total_days += 1

        if current_date.weekday() < 5:

            trading_weekdays += 1

            download_file(current_date)

            time.sleep(DELAY_SECONDS)

        current_date += timedelta(days=1)

    print("\n" + "=" * 60)
    print("DOWNLOAD PROCESS COMPLETED")
    print("=" * 60)

    print(f"Calendar days processed: {total_days}")
    print(f"Weekdays checked:        {trading_weekdays}")
    print(f"Download log:            {LOG_FILE}")

    print(
        "\nNOTE: Weekday checks include exchange holidays. "
        "HTTP 404 responses are recorded as NOT_AVAILABLE."
    )


if __name__ == "__main__":
    main()