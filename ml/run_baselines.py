"""Fit on training data and score on validation only."""
import argparse
import hashlib
import json
import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import sklearn
from traffic_core.features import batch, FEATURES
from .baselines import (CAP, MINUTE, HORIZONS, persistence, historical,
                        history_table, fit_forest, forest_inputs, metrics)

ROOT = Path(__file__).resolve().parents[1]


def read_split(root, split, road, info):
    with np.load(root/split/f"{road}.npz", allow_pickle=False) as file:
        data = {k: file[k] for k in ("features","targets","origins","local_time_ns")}
    times, o = data["local_time_ns"], data["origins"]
    first, last = [pd.Timestamp(x).value for x in info["ranges"][split]]
    if (times.ndim != 1 or not len(times) or times[0] != first or times[-1] != last
            or np.any(np.diff(times) != 5*MINUTE)
            or data["features"].shape != (len(times), len(FEATURES))
            or data["targets"].shape != (len(o), 3)
            or np.any(o < 11) or np.any(o >= len(times)-12)
            or np.any(np.diff(o) <= 0)):
        raise ValueError(f"Bad Module 4 arrays: {road} {split}")
    return data


def records(road, name, y, pred):
    return [dict(road=road, model=name, minutes=int(h), windows=len(y),
                 **metrics(y[:, j], pred[:, j])) for j,h in enumerate(HORIZONS)]


def plot(frame, path, unit):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9,5), layout="constrained")
    frame.pivot(index="minutes", columns="model", values="mae").plot.bar(
        color=["#45739D","#DA8654","#248674"], ax=ax, rot=0)
    ax.set(title="Validation error by forecast horizon", xlabel="Minutes ahead",
           ylabel=f"Mean absolute error ({unit})")
    ax.legend(title=None)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(mode, project=ROOT):
    root = project/"data/processed/v1"/mode
    raw = (root/"ready.json").read_bytes()
    info = json.loads(raw)
    summary = info["summary"]
    scaler = info["scaler"]
    roads = info["roads"]
    if (summary["mode"] != mode or info["features"] != FEATURES
            or info["horizons_minutes"] != HORIZONS.tolist()
            or len(set(roads)) != summary["selected_roads"] or not roads
            or not all(r.isdecimal() for r in roads)
            or not np.isfinite([scaler["mean"],scaler["std"]]).all() or scaler["std"] <= 0
            or info["ranges"]["train"][1] >= info["ranges"]["validation"][0]
            or info["ranges"]["validation"][1] >= info["ranges"]["test"][0]):
        raise ValueError("Incompatible Module 4 metadata or overlapping splits")
    out = project/"reports/evaluation/module5"/mode
    models = project/"artifacts/models/module5"/mode
    for folder in (out, models):
        folder.mkdir(parents=True, exist_ok=True)
    marker = out/"summary.json"
    marker.unlink(missing_ok=True)
    names = ["Persistence","Historical average","Random forest"]
    preds = {n: [] for n in names}
    seconds = dict.fromkeys(names,0.0)
    targets, details, skipped = [], [], []
    training = sampled = 0
    for i, road in enumerate(roads,1):
        tr = read_split(root,"train",road,info)
        val = read_split(root,"validation",road,info)
        n = len(tr["origins"])
        training += n
        if n == 0:
            raise ValueError(f"No training windows for {road}")
        ids = np.random.default_rng(42+i).choice(n, min(CAP,n), replace=False)
        x, y = batch(tr, ids)
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("Nonfinite training batch")
        model = fit_forest(x, y)
        sampled += len(ids)
        table = history_table(tr, scaler)
        joblib.dump(dict(forest=model, history=table, scaler=scaler, road=road,
                         features=FEATURES, unit=summary["speed_unit"]),
                    models/f"{road}.joblib", compress=3)
        print(f"[{i}/{len(roads)}] road {road}: forest {len(ids)}, validation {len(val['origins'])}",flush=True)
        if not len(val["origins"]):
            skipped.append(road)
            continue
        x, y = batch(val, slice(None))
        if not np.isfinite(x).all():
            raise ValueError("Nonfinite validation batch")
        times = val["local_time_ns"][val["origins"]]
        targets.append(y)
        functions = (lambda: persistence(x, scaler), lambda: historical(times, table),
                     lambda: model.predict(forest_inputs(x)))
        for name, fn in zip(names, functions):
            start = time.perf_counter()
            prediction = fn()
            seconds[name] += time.perf_counter()-start
            preds[name].append(prediction)
            details.extend(records(road,name,y,prediction))
    if not targets:
        raise ValueError("No validation windows")
    truth = np.concatenate(targets)
    counts = summary["split_windows"]
    if training != counts["train"] or len(truth) != counts["validation"]:
        raise ValueError("Window totals do not match ready.json")
    overall = []
    for name in names:
        overall.extend(records("all",name,truth,np.concatenate(preds[name])))
    frame = pd.DataFrame(overall)
    frame.to_csv(out/"validation.csv",index=False)
    pd.DataFrame(details).to_csv(out/"by_road.csv",index=False)
    plot(frame, out/"mae.png",summary["speed_unit"])
    result = dict(mode=mode,split="validation", speed_unit=summary["speed_unit"],
                  roads=len(roads), roads_without_validation=skipped, train_windows=training,
                  forest_sampled=sampled, validation_windows=len(truth),
                  average_mae=frame.groupby("model").mae.mean().to_dict(),
                  batch_microseconds_per_window={k: v*1e6/len(truth) for k,v in seconds.items()},
                  model_bytes=sum((models/f"{road}.joblib").stat().st_size for road in roads),
                  sklearn=sklearn.__version__, ready_sha256=hashlib.sha256(raw).hexdigest())
    marker.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(frame.drop(columns="road").round(4).to_string(index=False))
    print("MODULE 5 VALIDATION COMPLETE",marker)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["pilot","full"])
    run(parser.parse_args().mode)
