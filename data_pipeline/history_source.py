"""NYC DOT daily snapshots, ordered by source row ID to break timestamp ties."""
import json
import os
import time
from datetime import timedelta
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .sources.nyc_dot import URL


def request(params):
    headers = {"Accept": "application/json", "User-Agent": "TrafficSenseAI/0.3"}
    if os.getenv("NYC_APP_TOKEN"):
        headers["X-App-Token"] = os.environ["NYC_APP_TOKEN"]
    req = Request(URL + "?" + urlencode(params), headers=headers)
    for attempt in range(4):
        delay = 2 ** (attempt + 1)
        try:
            with urlopen(req, timeout=90) as response:
                raw = response.read(25_000_001)
            if len(raw) > 25_000_000:
                raise ValueError("Response exceeds 25 MB")
            result = json.loads(raw)
            if not isinstance(result, list) or any(not isinstance(r, dict) for r in result):
                raise ValueError("Invalid API response")
            return result
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise RuntimeError(f"NYC DOT returned HTTP {exc.code}") from exc
            retry = exc.headers.get("Retry-After", "")
            if retry:
                if not retry.isdigit() or int(retry) > 90:
                    raise RuntimeError(f"Retry later: {retry}") from exc
                delay = max(delay, int(retry))
        except (URLError, TimeoutError, ConnectionError, IncompleteRead, json.JSONDecodeError):
            if attempt == 3:
                raise
        print(f"Retrying after {delay}s", flush=True)
        time.sleep(delay)


def daily(day, roads=None, size=5000):
    end = day + timedelta(days=1)
    where = f"data_as_of >= '{day}T00:00:00' AND data_as_of < '{end}T00:00:00'"
    fields = ":id as row_id,link_id,data_as_of,speed,travel_time,status"
    if roads is None:
        fields += ",link_points,link_name,borough"
    else:
        if not roads or not all(x.isdecimal() for x in roads):
            raise ValueError("Invalid road IDs")
        where += " AND link_id IN (" + ",".join(f"'{x}'" for x in roads) + ")"
    count = request({"$select": "count(*) as n", "$where": where})
    expected = int(count[0]["n"])
    if expected == 0 and roads is not None:
        # Confirm independently against all roads. Never turn HTTP failures into gaps.
        day_filter = f"data_as_of >= '{day}T00:00:00' AND data_as_of < '{end}T00:00:00'"
        check = request({"$select": "count(*) as city_rows", "$where": day_filter})
        if len(check) == 1 and str(check[0].get("city_rows")) == "0":
            print(f"{day}: confirmed citywide gap. Recording zero observations.", flush=True)
            return []
        raise ValueError(f"{day}: no selected roads but citywide gap unconfirmed")
    if not 0 < expected <= 100000:
        raise ValueError(f"{day}: unexpected daily count {expected}. Inspect source before resuming.")
    rows = []
    for offset in range(0, expected, size):
        page = request({"$select": fields, "$where": where,
                        "$order": "data_as_of,link_id,:id", "$limit": size, "$offset": offset})
        if len(page) != min(size, expected - offset):
            raise ValueError(f"{day}: incomplete page at offset {offset}")
        rows.extend(page)
        print(f"{day} [{len(rows):6}/{expected}] observations", flush=True)
    if len({r["row_id"] for r in rows}) != expected:
        raise ValueError("Overlapping pages or changing source. Run again.")
    return rows
