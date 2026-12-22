"""Train three shared road-conditioned models on Module 4 windows."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from traffic_core.features import FEATURES, batch
from .run_baselines import ROOT, read_split, records, CAP, HORIZONS
from .neural import Model, KINDS, update


def save(path, **values):
    temp = path.with_suffix('.tmp')
    with temp.open('wb') as f:
        np.savez(f, **values)
    temp.replace(path)


def load(path):
    with np.load(path, allow_pickle=False) as f:
        return dict(f)


def open_model(path):
    values = load(path)
    meta = json.loads(str(values.pop('metadata')))
    model = Model(meta['kind'], len(meta['roads']))
    if values.keys() != model.p.keys() or any(
        v.shape != model.p[k].shape or not np.isfinite(v).all()
        for k, v in values.items()
    ):
        raise ValueError("Invalid model arrays")
    model.p = values
    return model, meta


def windows(root, info, split, digest):
    if split not in ('train', 'validation'):
        raise ValueError("Only train and validation are allowed")
    parts = []
    count = 0
    for i, road in enumerate(info['roads']):
        digest.update((root/split/f'{road}.npz').read_bytes())
        data = read_split(root, split, road, info)
        n = len(data['origins'])
        count += n
        ids = np.arange(n)
        if split == 'train':
            if not n:
                raise ValueError(f"No training windows for {road}")
            ids = np.random.default_rng(43+i).choice(n, min(n, CAP), replace=False)
        x, y = batch(data, ids)
        if not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError(f"Non-finite windows for {road}")
        parts.append((x.astype('f'), np.full(len(ids), i), y.astype('f')))
    if not count or count != info['summary']['split_windows'][split]:
        raise ValueError(f"Window count mismatch for {split}")
    return tuple(np.concatenate(a) for a in zip(*parts))


def predict(model, meta, x, ids):
    scale = meta['scaler']
    preds = [model.forward(x[j:j+512], ids[j:j+512])[0] for j in range(0, len(x), 512)]
    return np.concatenate(preds).astype(float)*scale['std'] + scale['mean']


def fit(meta, train, val, folder, epochs):
    kind = meta['kind']
    checkpoint = folder/f'{kind}.resume.npz'
    best = folder/f'{kind}.npz'
    signature = json.dumps(meta, sort_keys=True)
    model = Model(kind, len(meta['roads']))
    state = {'step': np.array(0)}
    for k, w in model.p.items():
        for prefix in ('m_', 'v_'):
            state[prefix+k] = np.zeros_like(w)
    log = []
    if checkpoint.exists():
        saved = load(checkpoint)
        if str(saved['signature']) != signature:
            raise ValueError(f"Inputs changed. Archive {folder} before a fresh run.")
        log = json.loads(str(saved['log']))
        if epochs < len(log):
            raise ValueError("Epoch limit below completed epoch count")
        for k in state:
            state[k] = saved[k]
        for k in model.p:
            model.p[k] = saved['current_'+k]
        best_params = {k: saved['best_'+k] for k in model.p}
        print(kind, 'restored epoch', len(log))
    x, ids, y = train
    vx, vi, vy = val
    target = (y-meta['scaler']['mean'])/meta['scaler']['std']
    best_epoch = min(range(len(log)), key=lambda i: log[i]['mae'])+1 if log else 0
    for epoch in range(len(log)+1, epochs+1):
        if len(log)-best_epoch >= 3:
            break
        order = np.random.default_rng(1000+epoch).permutation(len(x))
        total = 0.
        for j in range(0, len(order), 512):
            b = order[j:j+512]
            total += len(b)*update(model, state, x[b], ids[b], target[b])
        mae = float(np.mean(np.abs(predict(model, meta, vx, vi)-vy)))
        if not np.isfinite(mae):
            raise ValueError("Non-finite predictions")
        if not log or mae < log[best_epoch-1]['mae']:
            best_epoch = epoch
            best_params = {k: v.copy() for k, v in model.p.items()}
        log.append(dict(epoch=epoch, loss=total/len(x), mae=mae))
        save(checkpoint, signature=signature, log=json.dumps(log), **state,
             **{'current_'+k: w for k, w in model.p.items()},
             **{'best_'+k: w for k, w in best_params.items()})
        print(f"{kind} epoch {epoch}/{epochs} validation MAE {mae:.5f}", flush=True)
    save(best, metadata=json.dumps(dict(meta, best_epoch=best_epoch)), **best_params)
    restored, config = open_model(best)
    start = time.perf_counter()
    pred = predict(restored, config, vx, vi)
    us = (time.perf_counter()-start)*1e6/len(vx)
    if not np.isclose(np.abs(pred-vy).mean(), log[best_epoch-1]['mae'], atol=1e-6):
        raise ValueError("Reloaded model failed validation")
    return pred, log, best_epoch, us


def run(mode, epochs, project=ROOT):
    root = project/'data/processed/v1'/mode
    raw = (root/'ready.json').read_bytes()
    info = json.loads(raw)
    roads, scale, ranges = info['roads'], info['scaler'], info['ranges']
    if (epochs < 1 or info['summary']['mode'] != mode or not roads
            or len(set(roads)) != len(roads) or not all(r.isdecimal() for r in roads)
            or info['features'] != FEATURES or info['horizons_minutes'] != HORIZONS.tolist()
            or not np.isfinite([scale['mean'], scale['std']]).all() or scale['std'] <= 0
            or ranges['train'][1] >= ranges['validation'][0]
            or ranges['validation'][1] >= ranges['test'][0]):
        raise ValueError("Invalid metadata, split boundaries or epoch count")
    digest = hashlib.sha256(raw)
    ready = digest.hexdigest()
    train = windows(root, info, 'train', digest)
    val = windows(root, info, 'validation', digest)
    _, vi, y = val
    meta = dict(mode=mode, roads=roads, features=FEATURES, scaler=scale,
                horizons_minutes=HORIZONS.tolist(), speed_unit=info['summary']['speed_unit'],
                ready_sha256=ready, data_sha256=digest.hexdigest(), version=1)
    report = project/'reports/evaluation/module6'/mode
    models = project/'artifacts/models/module6'/mode
    for folder in (report, models):
        folder.mkdir(parents=True, exist_ok=True)
    baseline = report.parents[1]/'module5'/mode/'summary.json'
    comparison = {}
    if baseline.exists():
        ref = json.loads(baseline.read_bytes())
        if (ref['ready_sha256'] != ready or ref['split'] != 'validation'
                or ref['validation_windows'] != len(y) or ref['forest_sampled'] != len(train[0])):
            raise ValueError("Module 5 results don't match. Recheck Module 4 and 5 outputs.")
        comparison.update(ref['average_mae'])
    marker = report/'summary.json'
    marker.unlink(missing_ok=True)
    rows, detail, history, best, timing = [], [], [], {}, {}
    for kind in KINDS:
        pred, log, best[kind], timing[kind] = fit(dict(meta, kind=kind), train, val, models, epochs)
        history.extend(dict(model=kind, **entry) for entry in log)
        rows.extend(records('all', kind, y, pred))
        comparison[kind] = float(np.abs(pred-y).mean())
        for i, road in enumerate(roads):
            keep = vi == i
            if keep.any():
                detail.extend(records(road, kind, y[keep], pred[keep]))
    pd.DataFrame(rows).to_csv(report/'validation.csv', index=False)
    pd.DataFrame(detail).to_csv(report/'by_road.csv', index=False)
    frame = pd.DataFrame(history)
    frame.to_csv(report/'history.csv', index=False)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout='constrained')
    for ax, col, title in zip(axes, ['loss', 'mae'], ['Training smooth L1 (z)', 'Validation MAE (raw speed)']):
        frame.pivot(index='epoch', columns='model', values=col).plot(ax=ax, title=title)
    fig.savefig(report/'learning.png', dpi=140)
    plt.close(fig)
    result = dict(mode=mode, split='validation', speed_unit=meta['speed_unit'],
                  ready_sha256=ready, roads=len(roads), train_sampled=len(train[0]),
                  validation_windows=len(y), best_epoch=best, average_mae=comparison,
                  batch_microseconds_per_window=timing)
    marker.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf8')
    print(marker.read_text(encoding='utf8'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['pilot', 'full'])
    parser.add_argument('--epochs', type=int, default=12)
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        run(args.mode, args.epochs)
