import time
import requests
from datetime import datetime, timedelta

BASE_URL = "http://127.0.0.1:8000/api/leave/apply"
HEADERS = {"Authorization": "Bearer <your_token_here>"}
tomorrow = (datetime.now().date() + timedelta(days=1)).isoformat()
day_after = (datetime.now().date() + timedelta(days=2)).isoformat()
DATA = {
    "leave_type": "Casual",
    "from_date": tomorrow,
    "to_date": day_after,
    "reason": "Personal"
}

def test_leave_submission_performance():
    """
    TC-NF-01: Verify leave submission response time <= 5s for 90% of trials
    """
    times = []
    for i in range(10):
        start = time.time()
        response = requests.post(BASE_URL, json=DATA, headers=HEADERS)
        end = time.time()
        elapsed = end - start
        times.append(elapsed)
        print(f"Trial {i+1}: {elapsed:.2f}s (Status: {response.status_code})")

    fast = sum(1 for t in times if t <= 5)
    ratio = fast / len(times)
    print(f"\n{ratio*100:.1f}% of requests ≤ 5s")

    assert ratio >= 0.9, "Less than 90 percent of requests responded within 5s"
