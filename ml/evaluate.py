"""Freeze on validation, then explicitly evaluate the frozen forecast on test."""
import argparse
import hashlib
import itertools
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

from .baselines import persistence, historical, forest_inputs
from .forecast_bundle import Forecast, blend, bands, sha, MODELS
from .run_baselines import ROOT, read_split, records, batch, FEATURES, HORIZONS, CAP
from .train_deep import open_model, predict


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+'\n', encoding='utf8')


def search(y, predictions):
    scores = []
    for parts in itertools.product(range(5), repeat=4):
        if sum(parts) != 4:
            continue
        weights = {k: n/4 for k, n in zip(MODELS, parts) if n}
        mae = float(np.mean(np.abs(y-blend(predictions, weights))))
        if not np.isfinite(mae):
            raise ValueError('Nonfinite validation MAE')
        scores.append(dict(mae=mae, members=len(weights), **weights))
    scores.sort(key=lambda row: (row['mae'], row['members']))
    return {k: scores[0][k] for k in MODELS if k in scores[0]}, pd.DataFrame(scores).fillna(0)


def training(root, info, nets):
    digest = hashlib.sha256((root/'ready.json').read_bytes())
    refs, blocks = {}, []
    for i, road in enumerate(info['roads']):
        digest.update((root/'train'/f'{road}.npz').read_bytes())
        data = read_split(root, 'train', road, info)
        n = len(data['origins'])
        ids = np.random.default_rng(43+i).choice(n, min(n, CAP), replace=False)
        x, y = batch(data, ids)
        f = data['features']
        speed = f[(f[:, 1] == 0) & np.isfinite(f[:, 0]), 0].astype(float)
        ref = float(np.percentile(speed, 85)*info['scaler']['std']+info['scaler']['mean'])
        bands(np.array([0.]), ref)
        refs[road] = ref
        blocks.append((x, y, np.full(len(x), i)))
    for road in info['roads']:
        digest.update((root/'validation'/f'{road}.npz').read_bytes())
    x, y, ids = map(np.concatenate, zip(*blocks))
    maes = {}
    for k, (net, cfg) in nets.items():
        if cfg['data_sha256'] != digest.hexdigest():
            raise ValueError('Training or validation inputs changed since Module 6')
        maes[k] = float(np.abs(predict(net, cfg, x, ids)-y).mean())
    return refs, maes


def collect(root, info, split, paths, nets):
    groups = []
    for i, road in enumerate(info['roads']):
        data = read_split(root, split, road, info)
        if not len(data['origins']):
            continue
        x, y = batch(data, slice(None))
        times = data['local_time_ns'][data['origins']]
        model = joblib.load(paths[f'{road}.joblib'])
        if (model['road'] != road or model['scaler'] != info['scaler']
                or model['features'] != FEATURES or not np.isfinite(x).all()):
            raise ValueError(f'Incompatible data or baseline for {road}')
        preds = {'Persistence': persistence(x, info['scaler']),
                 'Historical average': historical(times, model['history']),
                 MODELS[0]: model['forest'].predict(forest_inputs(x))}
        for k, (net, cfg) in nets.items():
            preds[k] = predict(net, cfg, x, np.full(len(x), i))
        groups.append((road, times, x, y, preds))
    if not groups or sum(len(g[3]) for g in groups) != info['summary']['split_windows'][split]:
        raise ValueError('Split window count mismatch')
    return groups


def report(out, groups, bundle, split):
    rows, detail, classes = [], [], []
    errors = []
    for road, times, x, y, preds in groups:
        pred = bundle.predict(road, x)
        np.testing.assert_allclose(pred, blend(preds, bundle.meta['weights']), atol=1e-5)
        preds['Selected'] = pred
        for name, values in preds.items():
            detail.extend(records(road, name, y, values))
        actual, forecast = (bundle.classify(road, a) for a in (y, pred))
        for j, horizon in enumerate(HORIZONS):
            classes.append(dict(road=road, minutes=horizon, windows=len(y),
                                proxy_agreement=float((actual[:, j] == forecast[:, j]).mean())))
        errors.append(pred-y)
    y = np.concatenate([g[3] for g in groups])
    for name in groups[0][4]:
        rows.extend(records('all', name, y, np.concatenate([g[4][name] for g in groups])))
    frame = pd.DataFrame(rows)
    frame.to_csv(out/'metrics.csv', index=False)
    pd.DataFrame(detail).to_csv(out/'by_road.csv', index=False)
    pd.DataFrame(classes).to_csv(out/'proxy.csv', index=False)
    road, times, _, truth, predictions = groups[0]
    fig, axes = plt.subplots(3, 1, figsize=(11, 7), layout='constrained')
    for j, ax in enumerate(axes):
        dates = pd.to_datetime(times[:288]) + pd.Timedelta(minutes=int(HORIZONS[j]))
        ax.scatter(dates, truth[:288,j], s=8, label='Observed')
        ax.scatter(dates, predictions['Selected'][:288,j], s=6, label='Forecast')
        ax.set_ylabel(f'{HORIZONS[j]} min')
    axes[0].legend(ncol=2)
    axes[-1].set_xlabel('Target time (source clock)')
    fig.suptitle(f'{split.title()} • road {road} • raw speed')
    fig.savefig(out/'forecast.png', dpi=130)
    plt.close(fig)
    fig, ax = plt.subplots(layout='constrained')
    for h, col in zip(HORIZONS, np.concatenate(errors).T):
        ax.hist(col, bins=80, histtype='step', label=f'{h} min')
    ax.set(xlabel='Forecast minus observed speed', ylabel='Windows', title=split.title())
    ax.legend()
    fig.savefig(out/'errors.png', dpi=130)
    plt.close(fig)
    return frame.groupby('model').mae.mean().to_dict()


def run(mode, stage, project=ROOT):
    root = project/'data/processed/v1'/mode
    models = project/'artifacts/models'
    reports = project/'reports/evaluation'
    out = reports/'module7'/mode
    export = models/'module7'/mode
    split = {'select':'validation', 'test':'test'}[stage]
    marker = out/'test'/'summary.json'
    if marker.exists():
        raise ValueError('Test already evaluated. Read the saved report.')
    info = json.loads((root/'ready.json').read_bytes())
    ready = sha(root/'ready.json')
    roads = info['roads']
    if (info['summary']['mode'] != mode or info['features'] != FEATURES
            or info['horizons_minutes'] != HORIZONS.tolist()
            or not all(r.isdecimal() for r in roads) or len(roads) != len(set(roads))
            or info['ranges']['train'][1] >= info['ranges']['validation'][0]
            or info['ranges']['validation'][1] >= info['ranges']['test'][0]):
        raise ValueError('Invalid Module 4 metadata')
    paths = {f'{r}.joblib': models/'module5'/mode/f'{r}.joblib' for r in roads}
    paths.update({f'{k}.npz': models/'module6'/mode/f'{k}.npz' for k in MODELS[1:]})
    sources = {name: sha(path) for name, path in paths.items()}
    lock = out/'validation'/'summary.json'
    if stage == 'test':
        frozen = json.loads(lock.read_bytes())
        if (frozen['manifest_sha256'] != sha(export/'manifest.json')
                or frozen['sources'] != sources or frozen['ready_sha256'] != ready):
            raise ValueError('Frozen inputs changed')
        bundle = Forecast(export)
    elif lock.exists() or export.exists():
        raise ValueError('Selection already frozen. Check validation/summary.json.')
    nets = {k: open_model(paths[f'{k}.npz']) for k in MODELS[1:]}
    for k, (_, cfg) in nets.items():
        if cfg['ready_sha256'] != ready or cfg['kind'] != k or cfg['roads'] != roads:
            raise ValueError('Neural metadata mismatch')
    refs, train_mae = training(root, info, nets)
    groups = collect(root, info, split, paths, nets)
    folder = out/split
    folder.mkdir(parents=True, exist_ok=True)
    if stage == 'select':
        y = np.concatenate([g[3] for g in groups])
        preds = {k: np.concatenate([g[4][k] for g in groups]) for k in groups[0][4]}
        val = {k: float(np.abs(y-p).mean()) for k,p in preds.items()}
        for module, names in [('module5', list(preds)[:3]), ('module6', MODELS[1:])]:
            ref = json.loads((reports/module/mode/'summary.json').read_bytes())
            if ref['ready_sha256'] != ready or ref['validation_windows'] != len(y):
                raise ValueError('Incompatible validation reports')
            for name in names:
                np.testing.assert_allclose(val[name], ref['average_mae'][name], atol=1e-5)
        weights, grid = search(y, preds)
        grid.to_csv(folder/'grid.csv', index=False)
        pd.DataFrame([dict(model=k, sampled_train_mae=v, validation_mae=val[k],
                           gap=val[k]-v) for k,v in train_mae.items()]).to_csv(folder/'gaps.csv',index=False)
        export.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=export.parent) as temp:
            package = Path(temp)/'bundle'
            package.mkdir()
            files = {}
            for name, path in paths.items():
                key = MODELS[0] if name.endswith('.joblib') else path.stem
                if key in weights:
                    shutil.copyfile(path, package/name)
                    files[name] = sources[name]
            write(package/'manifest.json', dict(weights=weights, reference=refs, files=files,
                  sklearn=sklearn.__version__, roads=roads, features=FEATURES, scaler=info['scaler'],
                  horizons_minutes=HORIZONS.tolist(), speed_unit=info['summary']['speed_unit'],
                  ready_sha256=ready, mode=mode))
            bundle = Forecast(package)
            scores = report(folder, groups, bundle, split)
            package.rename(export)
    else:
        scores = report(folder, groups, bundle, split)
    summary = dict(mode=mode, split=split, windows=sum(len(g[3]) for g in groups),
                   roads=len(groups), weights=bundle.meta['weights'], average_mae=scores,
                   ready_sha256=ready, manifest_sha256=sha(export/'manifest.json'), sources=sources)
    write(folder/'summary.tmp', summary)
    (folder/'summary.tmp').replace(folder/'summary.json')
    print(json.dumps({k:v for k,v in summary.items() if k != 'sources'}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['pilot','full'])
    parser.add_argument('stage', choices=['select','test'])
    parser.add_argument('--confirm-heldout', action='store_true')
    args = parser.parse_args()
    if args.stage == 'test' and args.mode == 'full' and not args.confirm_heldout:
        parser.error('Review the frozen validation report before using --confirm-heldout')
    with threadpool_limits(limits=1):
        run(args.mode, args.stage)
