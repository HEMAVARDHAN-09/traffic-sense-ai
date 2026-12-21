"""Offline TrafficSense preprocessing, validated against Module 3 manifest."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from .download_history import ROOT, read, save, digest, run
from traffic_core.features import eligible, fit, windows, FEATURES, batch

OUTPUT = ROOT.parents[1] / "processed" / "v1"


def length_km(points):
    p = np.radians(np.array([item.split(",") for item in points.split()], dtype=float))
    a = np.sin(np.diff(p[:, 0])/2)**2
    a += np.cos(p[:-1, 0])*np.cos(p[1:, 0])*np.sin(np.diff(p[:, 1])/2)**2
    return float(12742 * np.arcsin(np.sqrt(np.clip(a, 0, 1))).sum())


def clean(df):
    df = df.copy()
    for c in ["speed", "travel_time"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    dt = pd.to_datetime(df["data_as_of"], format="ISO8601", errors="coerce")
    ok = np.isfinite(df.speed) & np.isfinite(df.travel_time)
    ok &= (df.speed >= 0) & (df.travel_time > 0) & dt.notna()
    # Right edges label completed [start, end) intervals.
    df["end"] = dt.dt.floor("5min") + pd.Timedelta(minutes=5)
    return df.loc[ok].copy()


def load(mode, stats):
    folder = ROOT / mode
    state = read(folder / "manifest.json")
    plan = state["plan"]
    days = pd.date_range(plan["start"], periods=plan["days"])
    if set(state["files"]) != {f"{d.date()}.parquet" for d in days}:
        raise ValueError("Unexpected manifest dates")
    index = pd.date_range(days[0], periods=len(days)*288, freq="5min") + pd.Timedelta(minutes=5)
    grid = pd.DataFrame(np.nan, index=index, columns=plan["roads"])
    ratios = {}
    invalid = collisions = 0
    for day in days:
        path = folder / f"{day.date()}.parquet"
        df = pq.read_table(path, columns=["data_as_of","link_id","speed","travel_time"]).to_pandas()
        if df.empty:
            continue
        valid = clean(df)
        invalid += len(df) - len(valid)
        daily = valid.groupby(["end","link_id"]).speed.median().unstack()
        collisions += len(valid) - int(daily.count().sum())
        grid.loc[daily.index, daily.columns] = daily
        if day == days[0]:
            ratios = (valid.speed * valid.travel_time / 3600).groupby(valid.link_id).median().to_dict()
    # Avoid ambiguous wall times; mask both edges of the affected interval.
    start = index - pd.Timedelta(minutes=5)
    def uncertain(times):
        return times.tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT").isna()
    blocked = uncertain(index) | uncertain(start) | np.isin(start.strftime("%Y-%m-%d"), stats["source_gap_dates"])
    grid.loc[blocked] = np.nan
    audit = {}
    for road in read(ROOT / "roads.json"):
        key = road["link_id"]
        if ratios.get(key, 0) > 0:
            audit[key] = length_km(road["link_points"])/ratios[key]
    return grid, blocked, audit, invalid, collisions


def charts(train, folder, unit):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    def chart(name, title, draw):
        fig, ax = plt.subplots(figsize=(10,5), layout="constrained")
        draw(ax)
        ax.set_title(title, loc="left", fontweight="bold", pad=12)
        fig.savefig(folder / (name + ".png"), dpi=135)
        plt.close(fig)
    values = train.to_numpy().ravel()
    chart("distribution", f"Training speed distribution ({unit})",
          lambda ax: ax.hist(values[np.isfinite(values)], bins=55, color="#146b83"))
    chart("coverage", "Observed training intervals per road (%)",
          lambda ax: (train.notna().mean()*100).sort_values().plot.bar(ax=ax, color="#14745c", fontsize=8))
    hourly = train.mean(axis=1)
    weekend = train.index.dayofweek >= 5
    def profile(ax):
        for mask, label in [(~weekend, "Weekday"), (weekend, "Weekend")]:
            if mask.any():
                hourly[mask].groupby(train.index.hour[mask]).mean().plot(ax=ax, label=label, marker="o")
        ax.set(xlabel="Local hour (assumed)", ylabel=unit)
        ax.legend()
    chart("hourly", "Mean training speed by hour", profile)
    chart("trend", f"Mean training speed over time ({unit})",
          lambda ax: hourly.resample("1h").mean().plot(ax=ax, color="#146b83"))
    def heat(ax):
        mat = train.corr(min_periods=30)
        im = ax.imshow(mat, vmin=-1, vmax=1, cmap="RdBu_r")
        ticks = range(0,len(mat), max(1,len(mat)//8))
        ax.set_xticks(ticks, mat.index[list(ticks)], rotation=60)
        ax.set_yticks(ticks, mat.index[list(ticks)])
        ax.figure.colorbar(im, ax=ax)
    chart("correlation", "Training road speed correlations", heat)


def prepare(mode):
    stats = run(mode, verify=True)
    out = OUTPUT / mode
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "ready.json"
    marker.unlink(missing_ok=True)
    grid, blocked, ratios, invalid, collisions = load(mode, stats)
    # Cross-check assumed seconds and mph using August 1 only.
    support = sum(abs(v/1.609344-1) <= .15 for v in ratios.values())
    convert = len(ratios) >= 10 and support / len(ratios) >= .8
    unit = "km/h (inferred from mph)" if convert else "raw speed"
    grid *= 1.609344 if convert else 1
    days = stats["days"]
    edges = [0, int(days*.70)*288, int(days*.85)*288, len(grid)]
    if mode == "pilot":
        edges = [0, 288, 432, 576]
    train = grid.iloc[:edges[1]]
    selected = eligible(train)
    if not selected:
        raise ValueError("No roads passed the training-only coverage check")
    scale = fit(train[selected])
    table = train.describe(percentiles=[.01,.25,.5,.75,.99]).T
    spread = table["75%"] - table["25%"]
    table["low_review"] = table["25%"] - 3*spread
    table["high_review"] = table["75%"] + 3*spread
    table["flagged_count"] = ((train < table["low_review"]) | (train > table["high_review"])).sum()
    table.to_csv(out/"training_stats.csv")
    train.notna().mean().to_csv(out/"train_coverage.csv", header=["fraction"])
    save(out/"geometry_ratios.json", ratios)
    charts(train, out, unit)
    result = dict(mode=mode, source_rows=stats["rows"], rejected_rows=invalid,
                  extra_rows_in_bins=collisions, source_gaps=stats["source_gap_dates"],
                  selected_roads=len(selected), speed_unit=unit, supporting_roads=support,
                  checked_roads=len(ratios), split_windows={})
    ranges = {}
    for name, lo, hi in zip(["train","validation","test"],edges,edges[1:]):
        part = grid.iloc[lo:hi][selected]
        ranges[name] = [str(part.index[0]),str(part.index[-1])]
        folder = out / name
        folder.mkdir(exist_ok=True)
        total = 0
        for key in selected:
            data = windows(part[key], scale, blocked[lo:hi])
            path = folder / f"{key}.npz"
            np.savez_compressed(path, **data)
            with np.load(path, allow_pickle=False) as stored:
                if not all(np.array_equal(stored[k], v, equal_nan=True) for k,v in data.items()):
                    raise ValueError(f"Read-back mismatch in {path}")
                count = len(data["origins"])
                if count:
                    x,y = batch(data, slice(None))
                    if x.shape != (count,12,len(FEATURES)) or y.shape != (count,3):
                        raise ValueError("Invalid batch dimensions")
                    if not (np.isfinite(x).all() and np.isfinite(y).all()):
                        raise ValueError("Invalid sequence values")
                total += count
        if not total:
            raise ValueError("No valid windows in "+name)
        result["split_windows"][name] = total
    save(marker,dict(summary=result, roads=selected, features=FEATURES, scaler=scale,
                     ranges=ranges, horizons_minutes=[15,30,60],
                     source_manifest_sha256=digest(ROOT/mode/"manifest.json")))
    print("MODULE 4 CHECKS PASSED", out)
    print(json.dumps(result,indent=2))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["pilot","full"])
    prepare(p.parse_args().mode)
