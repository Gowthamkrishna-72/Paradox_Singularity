import csv
import os
import time
import zipfile
import urllib.request
from datetime import date, timedelta


START_DATE = date(2024, 7, 1)
END_DATE = date(2024, 7, 5)

RAW_DIR = "data/raw"
LOG_DIR = "data/logs"

LOG_FILE = os.path.join(LOG_DIR, "download_log.csv")

DELAY_SECONDS = 2


def get_download_url(day):

    date_string = day.strftime("%d%b%Y").upper()
    month = day.strftime("%b").upper()
    year = day.strftime("%Y")

    if day < date(2024, 7, 8):

        filename = f"cm{date_string}bhav.csv.zip"

        url = (
            "https://nsearchives.nseindia.com/content/historical/"
            f"EQUITIES/{year}/{month}/{filename}"
        )

    else:

        filename = (
            f"BhavCopy_NSE_CM_0_0_0_"
            f"{day.strftime('%Y%m%d')}_F_0000.csv.zip"
        )

        url = (
            "https://nsearchives.nseindia.com/content/"
            f"BhavCopy/{filename}"
        )

    return url, filename


def write_log(day, status, message):

    file_exists = os.path.exists(LOG_FILE)

    with open(LOG_FILE, "a", newline="", encoding="utf-8") as file:

        writer = csv.writer(file)

        if not file_exists:
            writer.writerow(["date", "status", "message"])

        writer.writerow([day.isoformat(), status, message])


def download_file(day):

    url, filename = get_download_url(day)

    zip_path = os.path.join(RAW_DIR, filename)

    if os.path.exists(zip_path):

        print(f"SKIPPED: {day} - File already exists")
        write_log(day, "SKIPPED", "File already exists")
        return

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    try:

        with urllib.request.urlopen(request, timeout=30) as response:

            content = response.read()

        with open(zip_path, "wb") as file:
            file.write(content)

        if not zipfile.is_zipfile(zip_path):

            os.remove(zip_path)

            print(f"FAILED: {day} - Invalid ZIP file")
            write_log(day, "FAILED", "Invalid ZIP file")
            return

        print(f"DOWNLOADED: {day}")
        write_log(day, "SUCCESS", "Downloaded successfully")

    except Exception as error:

        if os.path.exists(zip_path):
            os.remove(zip_path)

        print(f"FAILED: {day} - {error}")
        write_log(day, "FAILED", str(error))


def main():

    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

    current_date = START_DATE

    while current_date <= END_DATE:

        if current_date.weekday() < 5:

            download_file(current_date)
            time.sleep(DELAY_SECONDS)

        current_date += timedelta(days=1)

    print("\nHISTORICAL DOWNLOAD TEST COMPLETED")


if __name__ == "__main__":
    main()