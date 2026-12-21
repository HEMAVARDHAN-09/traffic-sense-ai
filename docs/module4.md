# Module 4 | Offline preprocessing
From the repository root in the active Python 3.11 environment:

    python -m pip install -r requirements/preprocessing.txt
    python -m pip check
    python -m unittest discover -s tests -v
    python -m data_pipeline.prepare_dataset pilot
    python -m data_pipeline.prepare_dataset full

Requires the Module 3 gap fix and existing downloads. Each mode runs the offline manifest verification before reading data. No network or API use after installation. Outputs are under data/processed/v1/<mode>/. Use ready.json only after exit 0. It records the source manifest checksum, selected roads, scaling, features and split ranges. Use only listed roads, never glob older files. Raw inputs stay unchanged. Pilot is for execution checks only. Full uses 85/18/19 days of intervals. End timestamps label the preceding [start,end) bucket. No window crosses a split.

Quality and assumptions:
- Reject invalid time, negative/nonfinite speed and nonpositive/nonfinite travel time. Keep genuine zero speeds. Aggregate multiple valid readings by median. Clock labels are provisionally New York local time. Mask ambiguous DST intervals and confirmed empty source days. Other gaps can use one prior value for the first missed input; later missing rows break the sequence. No filled target. No future interpolation.
- August 1 geometry length divided by median speed times assumed travel seconds / 3600 is a diagnostic only. If at least ten roads are available and 80% match 1.609344 within 15%, scale speeds by that factor with an inferred label. Otherwise retain raw numbers. Neither unit nor timezone is officially confirmed. Do not combine runs with differing units.
- Training coverage >=90% before filling. Fit a global mean and population std on observed eligible training speeds only. Training charts cover all screened roads before selection. Training_stats flags speeds outside quartiles plus/minus 3 IQR for review, never deletes them. Hourly weekday/weekend comparisons require both groups; pilot training has only Saturday.
- Model data: one compressed NumPy archive per road per split. Load with allow_pickle=False. Features outside valid windows may contain NaNs. local_time_ns is timezone-naive wall time, not UTC. Scaled inputs, unscaled speed targets. Evaluation needs per-road counts, baselines and held-out scores before production. Do not tune on test.

Example for future batch loading, from the project root:

    import json
    import numpy as np
    from pathlib import Path
    from traffic_core.features import batch
    root = Path("data/processed/v1/full")
    info = json.loads((root / "ready.json").read_text())
    for road in info["roads"]:
        with np.load(root / "train" / (road + ".npz"), allow_pickle=False) as f:
            if len(f["origins"]):
                X, y = batch(f, slice(0, 32))
                print(X.shape, y.shape)
                break

Expected shapes: (batch size, 12, 9) and (batch size, 3). Forecast order 15, 30, 60 minutes.
