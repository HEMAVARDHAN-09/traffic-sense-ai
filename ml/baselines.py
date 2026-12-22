"""Per-road, direct 15/30/60-minute baseline forecasts."""
import numpy as np
from sklearn.ensemble import RandomForestRegressor

MINUTE = 60_000_000_000
HORIZONS = np.array([15, 30, 60])
CAP = 4000


def unscale(x, scaler):
    return x.astype(float) * scaler["std"] + scaler["mean"]


def persistence(x, scaler):
    return np.repeat(unscale(x[:, -1, 0], scaler)[:, None], 3, axis=1)


def slot(ns):
    # 1970-01-01 was Thursday. Monday is day 0.
    return (ns // (5 * MINUTE) + 3 * 288) % 2016


def history_table(train, scaler):
    f = train["features"]
    observed = np.isfinite(f[:, 0]) & (f[:, 1] == 0)
    values = unscale(f[observed, 0], scaler)
    if not values.size:
        raise ValueError("Training history contains no observed speed")
    keys = slot(train["local_time_ns"][observed])
    def means(k, size, fallback):
        n = np.bincount(k, minlength=size)
        sums = np.bincount(k, weights=values, minlength=size)
        return np.divide(sums, n, out=fallback.copy(), where=n > 0)
    daily = means(keys % 288, 288, np.full(288, values.mean()))
    return means(keys, 2016, np.tile(daily, 7))


def historical(times, table):
    return table[slot(times[:, None] + MINUTE * HORIZONS)]


def forest_inputs(x):
    # Speed history, missing flags, current calendar and rolling features.
    return np.column_stack((x[:, :, 0], x[:, :, 1], x[:, -1, 2:]))


def fit_forest(x, y):
    model = RandomForestRegressor(n_estimators=32, max_depth=10,
        min_samples_leaf=5, max_features=0.6, n_jobs=1, random_state=42)
    return model.fit(forest_inputs(x), y)


def metrics(y, pred):
    y, pred = np.asarray(y, float), np.asarray(pred, float)
    if not y.size or y.shape != pred.shape or not np.isfinite([y, pred]).all():
        raise ValueError("Invalid or missing predictions")
    err = y - pred
    denom = np.abs(y).sum()
    variance = np.sum((y-y.mean())**2)
    return dict(mae=float(np.abs(err).mean()), rmse=float(np.sqrt(np.mean(err**2))),
                wape_pct=float(100*np.abs(err).sum()/denom) if denom else None,
                r2=float(1-np.sum(err**2)/variance) if variance else None)
