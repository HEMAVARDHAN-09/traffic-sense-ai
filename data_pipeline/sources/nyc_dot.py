"""Read a bounded sample of NYC DOT speed observations."""
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URL = "https://data.cityofnewyork.us/resource/i4gi-tjb9.json"


def fetch(limit=1000):
    if not 1 <= limit <= 5000:
        raise ValueError("Limit must be between 1 and 5000")
    query = urlencode({"$order": "data_as_of DESC, link_id ASC",
                       "$where": "data_as_of IS NOT NULL", "$limit": limit})
    headers = {"Accept": "application/json", "User-Agent": "TrafficSenseAI/0.1"}
    token = os.environ.get("NYC_APP_TOKEN")
    if token:
        headers["X-App-Token"] = token
    request = Request(URL + "?" + query, headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=35) as response:
                data = response.read(25_000_001)
            if len(data) > 25_000_000:
                raise ValueError("Response too large. Reduce --limit.")
            rows = json.loads(data)
            if not isinstance(rows, list) or not rows:
                raise ValueError("Expected a nonempty JSON list from NYC DOT")
            if not all(isinstance(row, dict) for row in rows):
                raise ValueError("Unexpected record type")
            return rows
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"NYC DOT HTTP {exc.code}: {exc.reason}") from exc
            delay = exc.headers.get("Retry-After", "")
            if delay.isdigit() and int(delay) > 60:
                raise RuntimeError(f"Rate limited. Retry after {delay} seconds.") from exc
            time.sleep(int(delay) if delay.isdigit() else 5 * (attempt + 1))
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
