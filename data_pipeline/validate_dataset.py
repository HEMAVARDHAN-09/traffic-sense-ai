"""Module 2: inspect observations without assigning unverified speed units."""
import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .sources.nyc_dot import URL, fetch

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc


def timestamp(value, zone):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is not None:
        return dt.astimezone(UTC)
    first = dt.replace(tzinfo=zone, fold=0)
    if first.utcoffset() != first.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent local time")
    return first.astimezone(UTC)


def geometry(points):
    pairs = points.split()
    if len(set(pairs)) < 2:
        return False
    coords = set()
    for pair in pairs:
        lat, lon = map(float, pair.split(","))
        if not (40 <= lat <= 42 and -75 <= lon <= -73):
            return False
        coords.add((lat, lon))
    return len(coords) >= 2


def inspect_rows(rows, now):
    zone = ZoneInfo("America/New_York")
    errors, statuses = Counter(), Counter()
    seen, latest = set(), {}
    speeds = []
    for row in rows:
        flags = []
        road = str(row.get("link_id") or "").strip()
        status = str(row.get("status", "")).strip() or "missing"
        statuses[status] += 1
        if not road:
            flags.append("missing_link_id")
        try:
            travel = float(row.get("travel_time"))
            if not math.isfinite(travel) or travel <= 0:
                raise ValueError
        except (TypeError, ValueError):
            flags.append("invalid_travel_time")
        try:
            speed = float(row.get("speed"))
            if not math.isfinite(speed) or speed < 0:
                raise ValueError
        except (TypeError, ValueError):
            flags.append("invalid_speed")
        try:
            if not geometry(str(row.get("link_points") or "")):
                raise ValueError
        except ValueError:
            flags.append("invalid_geometry")
        try:
            dt = timestamp(row.get("data_as_of"), zone)
            if dt > now:
                flags.append("future_timestamp")
        except (TypeError, ValueError, OverflowError):
            flags.append("invalid_or_ambiguous_time")
        if flags:
            errors.update(flags)
            continue
        if (road, dt) in seen:
            errors["duplicate_candidate"] += 1
            continue
        seen.add((road, dt))
        latest[road] = max(dt, latest.get(road, dt))
        speeds.append(speed)
    newest = max(latest.values(), default=None)
    ages = [(now - dt).total_seconds()/60 for dt in latest.values()]
    return {
        "source": URL, "checked_utc": now.isoformat(),
        "rows_received": len(rows), "status_counts": dict(statuses),
        "review_flags_nonexclusive": dict(errors),
        "candidate_rows": len(seen), "candidate_roads": len(latest),
        "zero_speed_candidates": speeds.count(0),
        "raw_speed_range": [min(speeds), max(speeds)] if speeds else None,
        "newest_candidate_utc": newest.isoformat() if newest else None,
        "estimated_age_minutes": round(min(ages), 2) if ages else None,
        "roads_within_15_minutes": sum(age <= 15 for age in ages),
        "assumptions": "Naive times treated as America/New_York. Positive travel time required. Status informational. Speed units unverified. Sample only."
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args()
    try:
        rows = fetch(args.limit)
        now = datetime.now(UTC)
        report = inspect_rows(rows, now)
        stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        for folder, prefix, content in [
            ("data/raw", "nyc", rows),
            ("reports/data_quality", "quality", report),
        ]:
            path = ROOT / folder / f"{prefix}_{stamp}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content, indent=2, allow_nan=False), encoding="utf-8")
            print("Saved", path.relative_to(ROOT))
        print(json.dumps(report, indent=2))
        if not report["candidate_rows"]:
            print("No candidates. Review the status, timestamps and geometry.", file=sys.stderr)
            return 2
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
