"""Save one race's raw OpenF1 JSON. Usage: python ingestion/openf1.py 10006"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://api.openf1.org/v1"
ENDPOINTS = ["sessions", "drivers", "laps", "stints", "pit", "weather", "race_control"]
SECONDS_BETWEEN_CALLS = 2  # the free tier allows 30 requests a minute


def fetch(endpoint, key, value, attempts=4):
    """Return the response body exactly as sent, after checking it is a non-empty JSON list."""
    request = urllib.request.Request(
        f"{BASE_URL}/{endpoint}?{key}={value}", headers={"User-Agent": "f1-pit-strategy"}
    )
    for attempt in range(1, attempts + 1):
        time.sleep(SECONDS_BETWEEN_CALLS)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
            break
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == attempts:
                raise
            time.sleep(15 * attempt)
    rows = json.loads(body)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{endpoint} returned no rows for {key}={value}")
    return body


def save(endpoint, key, value, folder):
    """Download one file unless it is already saved. Return its path."""
    path = Path(folder) / endpoint / f"{value}.json"
    if path.exists():
        print(f"have   {path}")
        return path
    body = fetch(endpoint, key, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    # rename at the end, so an interrupted run never leaves half a file
    partial = path.with_suffix(".partial")
    partial.write_bytes(body)
    partial.replace(path)
    print(f"saved  {path}")
    return path


def save_race(session_key, folder="data/raw"):
    for endpoint in ENDPOINTS:
        path = save(endpoint, "session_key", session_key, folder)
        if endpoint == "sessions":
            meeting_key = json.loads(path.read_bytes())[0]["meeting_key"]
    save("meetings", "meeting_key", meeting_key, folder)


if __name__ == "__main__":
    save_race(int(sys.argv[1]))
