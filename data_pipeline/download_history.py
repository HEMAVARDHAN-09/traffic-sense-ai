"""TrafficSense AI historical download. Run as a module from the project root."""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .history_source import daily, URL
from .validate_dataset import geometry

START = date(2026, 8, 1)
ROOT = Path(__file__).resolve().parents[1] / "data/raw/history_v1"
FIELDS = ["row_id", "link_id", "data_as_of", "speed", "travel_time", "status"]
SCHEMA = pa.schema([(key, pa.string()) for key in FIELDS])


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def usable(row):
    try:
        speed, travel = float(row["speed"]), float(row["travel_time"])
        return math.isfinite(speed) and speed >= 0 and math.isfinite(travel) and travel > 0
    except (ValueError, TypeError, KeyError):
        return False


def rank(rows):
    slots = defaultdict(set)
    meta = {}
    for row in rows:
        road = row.get("link_id", "")
        if not road.isdecimal() or not usable(row):
            continue
        try:
            dt = datetime.fromisoformat(row["data_as_of"])
            if dt.date() != START or not geometry(row.get("link_points", "")):
                continue
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        slots[road].add(dt.hour * 12 + dt.minute // 5)
        meta[road] = {k: row.get(k) for k in ("link_id", "link_name", "borough", "link_points")}
    return [dict(meta[key], valid_slots=len(slots[key])) for key in
            sorted(slots, key=lambda k: (-len(slots[k]), k)) if len(slots[key]) >= 231]


def summarize(rows, day, roads):
    counts = Counter()
    slots = defaultdict(set)
    ids = set()
    for row in rows:
        road = row["link_id"]
        dt = datetime.fromisoformat(row["data_as_of"])
        if dt.date() != day or road not in roads or not row["row_id"] or row["row_id"] in ids:
            raise ValueError(f"Unexpected or repeated source row for {day}")
        ids.add(row["row_id"])
        counts[(road, dt)] += 1
        if usable(row):
            slots[road].add(dt.hour * 12 + dt.minute // 5)
    return dict(rows=len(rows), repeated_keys=len(rows)-len(counts),
                usable_slots={r: len(slots[r]) for r in roads})


def run(mode, verify=False, root=ROOT):
    root.mkdir(parents=True, exist_ok=True)
    catalog = root / "roads.json"
    if not catalog.exists() and not verify:
        print("Screening August 1 roads for complete geometry and >=231 usable slots", flush=True)
        ranked = rank(daily(START))
        if not ranked:
            raise ValueError("No eligible roads")
        save(catalog, ranked)
    ranked = read(catalog)
    n, days = (2, 2) if mode == "pilot" else (50, 122)
    roads = [r["link_id"] for r in ranked[:n]]
    if len(roads) < 2 or len(set(roads)) != len(roads):
        raise ValueError("Insufficient distinct roads")
    print(f"Eligible: {len(ranked)}. Selected: {len(roads)}. Days: {days}", flush=True)
    folder = root / mode
    folder.mkdir(exist_ok=True)
    plan = dict(source=URL, start=str(START), days=days, roads=roads, catalog_sha256=digest(catalog))
    manifest = folder / "manifest.json"
    if manifest.exists():
        state = read(manifest)
        if state["plan"] != plan:
            raise ValueError("Plan changed. Preserve this folder and inspect before continuing.")
    elif verify:
        raise ValueError("No existing download to verify")
    else:
        state = dict(plan=plan, files={})
    for i in range(days):
        day = START + timedelta(days=i)
        path = folder / f"{day}.parquet"
        info = state["files"].get(path.name)
        cached = info and path.exists() and digest(path) == info["sha256"]
        if cached and info.get("rows") == 0 and not verify:
            cached = False  # Recheck possible backfills on online runs.
        if not cached:
            if verify:
                raise ValueError(f"Missing or changed: {path.name}")
            rows = daily(day, roads, size=300 if mode == "pilot" else 5000)
            stats = summarize(rows, day, roads)
            table = pa.Table.from_pylist(rows, schema=SCHEMA)
            temp = path.with_suffix(".partial")
            pq.write_table(table, temp, compression="zstd")
            if not pq.read_table(temp).equals(table):
                raise ValueError("Parquet round-trip mismatch")
            temp.replace(path)
            state["files"][path.name] = dict(stats, sha256=digest(path))
            if not rows:
                state["files"][path.name]["gap"] = "confirmed_citywide_zero"
            save(manifest, state)
        else:
            table = pq.read_table(path)
            if not table.schema.equals(SCHEMA):
                raise ValueError(f"Unexpected schema: {path.name}")
            if not table.num_rows and info.get("gap") != "confirmed_citywide_zero":
                raise ValueError(f"Unconfirmed empty file: {path.name}")
            stats = summarize(table.to_pylist(), day, roads)
            if any(stats[k] != info[k] for k in stats):
                raise ValueError(f"Manifest mismatch: {path.name}")
        complete = int((i+1)*20/days)
        print(f"[{'#'*complete}{'-'*(20-complete)}] {i+1}/{days} {day} "
              f"{'verified' if cached else 'saved'} {stats['rows']} rows", flush=True)
    files = list(state["files"].values())
    coverage = {r: round(100*sum(f["usable_slots"][r] for f in files)/(days*288), 2)
                for r in roads}
    gaps = sorted(Path(k).stem for k, v in state["files"].items() if v["rows"] == 0)
    summary = dict(days_with_data=days-len(gaps), source_gap_dates=gaps, mode=mode, days=days, roads=len(roads), rows=sum(f["rows"] for f in files),
                   repeated_road_times=sum(f["repeated_keys"] for f in files),
                   nominal_usable_slot_percent=coverage,
                   parquet_bytes=sum((folder / k).stat().st_size for k in state["files"]))
    if not verify:
        save(folder / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["pilot", "full"])
    parser.add_argument("--verify", action="store_true", help="Offline integrity check")
    args = parser.parse_args()
    try:
        run(args.mode, args.verify)
    except KeyboardInterrupt:
        sys.exit("Interrupted. Run the same command again to resume.")
    except (OSError, ValueError, KeyError, RuntimeError, IndexError, TypeError) as exc:
        sys.exit(f"History check failed: {exc}")
