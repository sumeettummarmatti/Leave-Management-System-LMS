import time
import requests
from datetime import datetime, timedelta
import os
import csv
import sys

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000/login/")  # configurable
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", 10))  # seconds between checks
DURATION = int(os.getenv("DURATION", 60))  # total seconds (default 1 min for CI)
SUCCESS_THRESHOLD = float(os.getenv("SUCCESS_THRESHOLD", 99.0))  # percent threshold

LOG_FILE = "availability_log.csv"

def test_system_availability():
    """
    TC-NF-02: Verify system availability ≥ threshold
    """
    print(f" Starting availability test for {DURATION}s, interval {CHECK_INTERVAL}s ...")
    end_time = datetime.now() + timedelta(seconds=DURATION)
    total_checks = 0
    success = 0

    # Prepare CSV log
    with open(LOG_FILE, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["timestamp", "status", "http_code", "message"])

        while datetime.now() < end_time:
            total_checks += 1
            status, http_code, msg = "Fail", None, ""
            try:
                resp = requests.get(BASE_URL, timeout=5)
                http_code = resp.status_code
                if resp.status_code == 200:
                    success += 1
                    status = "Success"
                    msg = "OK"
                else:
                    msg = f"HTTP {resp.status_code}"
            except Exception as e:
                msg = str(e)

            writer.writerow([datetime.now().isoformat(), status, http_code, msg])
            print(f"[{datetime.now()}] {status} ({success}/{total_checks}) - {msg}")

            if datetime.now() < end_time:
                time.sleep(CHECK_INTERVAL)

    # Compute availability %
    availability = (success / total_checks) * 100 if total_checks else 0
    print(f"\n Availability: {availability:.2f}% ({success}/{total_checks})")

    if availability >= SUCCESS_THRESHOLD:
        print(" System availability test PASSED")
        sys.exit(0)
    else:
        print(" System availability test FAILED")
        sys.exit(1)

if __name__ == "__main__":
    test_system_availability()
