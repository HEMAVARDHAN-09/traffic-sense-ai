"""Feature contract: end of five-minute bucket, oldest input first."""
import numpy as np
import pandas as pd

HISTORY = 12
HORIZONS = (3, 6, 12)
FEATURES = ["speed_z", "filled", "hour_sin", "hour_cos", "week_sin",
            "week_cos", "weekend", "mean_15m_z", "std_15m_z"]


def eligible(training, threshold=0.90):
    return list(training.columns[training.notna().mean().ge(threshold)])


def fit(training):
    values = training.to_numpy(dtype=float)
    mean, std = float(np.nanmean(values)), float(np.nanstd(values))
    if not np.isfinite(mean + std) or std <= 0:
        raise ValueError("Training speed must be finite and variable")
    return {"mean": mean, "std": std}


def features(series, scale, blocked):
    # Only isolated one-step carry-forward. No backfill or future interpolation.
    clean = series.mask(blocked)
    values = clean.ffill(limit=1).mask(blocked)
    z = (values - scale["mean"]) / scale["std"]
    hour = (series.index.hour + series.index.minute / 60) * np.pi / 12
    week = series.index.dayofweek * 2 * np.pi / 7
    rolling = z.rolling(3, min_periods=1)
    return np.column_stack([z, clean.isna(), np.sin(hour), np.cos(hour),
                            np.sin(week), np.cos(week), series.index.dayofweek >= 5,
                            rolling.mean(), rolling.std(ddof=0)]).astype("float32")


def windows(series, scale, blocked):
    """One road and split only. Store features once plus valid forecast origins."""
    if not series.index.equals(pd.date_range(series.index[0], periods=len(series), freq="5min")):
        raise ValueError("Expected a continuous five-minute index")
    x = features(series, scale, blocked)
    y = series.mask(blocked).to_numpy(dtype="float32")
    origins = np.arange(HISTORY-1, len(y)-max(HORIZONS), dtype="int32")
    valid = np.isfinite(x).all(axis=1)
    missing = np.r_[0, np.cumsum(~valid)]
    keep = missing[origins+max(HORIZONS)+1] == missing[origins-HISTORY+1]
    keep &= np.isfinite(y[origins[:, None]+np.array(HORIZONS)]).all(axis=1)
    origins = origins[keep]
    return dict(features=x, origins=origins,
                targets=y[origins[:, None]+np.array(HORIZONS)],
                local_time_ns=series.index.asi8)


def batch(data, indices):
    origin = data["origins"][indices]
    return (data["features"][origin[..., None]+np.arange(1-HISTORY, 1)],
            data["targets"][indices])
