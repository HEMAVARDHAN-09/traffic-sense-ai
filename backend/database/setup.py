"""Import actual Module 7 results. Never rescore the held-out split."""
import argparse
import csv
import json
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from data_pipeline.validate_dataset import geometry
from ml.forecast_bundle import Forecast, sha
from ml.run_baselines import read_split, batch, ROOT
from .store import KEYS, connect, migrate, insert


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def number(value):
    if value == '':
        return None
    x = float(value)
    if not math.isfinite(x):
        raise ValueError('Nonfinite value')
    return x


def line(points):
    if not geometry(points):
        raise ValueError('Invalid coordinates')
    coords = [list(map(float, p.split(',')))[::-1] for p in points.split()]
    return json.dumps(dict(type='LineString', coordinates=coords))


def coverage(roads, records, total):
    counts = {r: {} for r in roads}
    for row in records:
        if row['model'] != 'Selected':
            continue
        h = int(row['minutes'])
        bucket = counts[row['road']]
        if h in bucket or int(row['windows']) <= 0:
            raise ValueError('Invalid road counts')
        bucket[h] = int(row['windows'])
    for group in counts.values():
        if group and (set(group) != {15,30,60} or len(set(group.values())) != 1):
            raise ValueError('Inconsistent horizon coverage')
    result = {r: g.get(15, 0) for r,g in counts.items()}
    if sum(result.values()) != total:
        raise ValueError('Incorrect test total')
    return result


def prepare(mode, project=ROOT):
    export = project/'artifacts/models/module7'/mode
    reports = project/'reports/evaluation/module7'/mode
    processed = project/'data/processed/v1'/mode
    ready = json.loads((processed/'ready.json').read_bytes())
    run = sha(export/'manifest.json')
    digest = sha(processed/'ready.json')
    catalog = project/'data/raw/history_v1/roads.json'
    roads = {r['link_id']:r for r in json.loads(catalog.read_bytes())}
    data = {k: [] for k in KEYS}
    for split in ['validation','test']:
        folder = reports/split
        report = json.loads((folder/'summary.json').read_bytes())
        if (report['manifest_sha256'] != run or report['ready_sha256'] != digest
                or report['mode'] != mode or report['split'] != split
                or report['windows'] != ready['summary']['split_windows'][split]):
            raise ValueError('Module 7 report mismatch')
        metrics = rows(folder/'metrics.csv')
        for model, mae in report['average_mae'].items():
            block = [r for r in metrics if r['model']==model]
            if (sorted(int(r['minutes']) for r in block) != [15,30,60]
                    or not math.isclose(sum(float(r['mae']) for r in block)/3, mae, abs_tol=1e-6)):
                raise ValueError('Invalid metrics')
            for r in block:
                if int(r['windows']) != report['windows']:
                    raise ValueError('Incorrect metric count')
                data['evaluations'].append((run,split,model,int(r['minutes']),int(r['windows']),
                    *(number(r[k]) for k in ('mae','rmse','wape_pct','r2'))))
    counts = coverage(ready['roads'], rows(reports/'test/by_road.csv'), report['windows'])
    if sum(v > 0 for v in counts.values()) != report['roads']:
        raise ValueError('Incorrect road count')
    model = Forecast(export)
    info = model.meta
    if (info['roads'] != ready['roads'] or info['mode'] != mode or info['ready_sha256'] != digest
            or info['weights'] != report['weights']):
        raise ValueError('Export mismatch')
    data['model_runs'].append((run,digest,mode,json.dumps(info['weights'],sort_keys=True),info['speed_unit']))
    for rid, count in counts.items():
        r = roads[rid]
        data['roads'].append((rid,r['link_name'],r['borough'],line(r['link_points'])))
        data['model_roads'].append((run,rid,number(info['reference'][rid]),count))
        # One historical example per road, from validation inputs only.
        d = read_split(processed,'validation',rid,ready)
        valid = np.flatnonzero(d['features'][d['origins'],1] == 0)
        if not len(valid):
            raise ValueError('Missing observed validation window for '+rid)
        idx = int(valid[-1])
        x,_ = batch(d, np.array([idx]))
        origin = pd.Timestamp(int(d['local_time_ns'][d['origins'][idx]])).to_pydatetime()
        speed = float(x[0,-1,0])*info['scaler']['std'] + info['scaler']['mean']
        if speed < -1e-5:
            raise ValueError('Negative observed speed')
        key = (rid,origin,'source_local','replay')
        data['observations'].append((*key,max(speed,0.0)))
        values = model.predict(rid,x)[0]
        for h,v,b in zip(info['horizons_minutes'],values,model.classify(rid,values)):
            data['predictions'].append((run,*key,h,number(v),str(b)))
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['pilot','full'])
    parser.add_argument('action', choices=['offline','check','apply'])
    args = parser.parse_args()
    tables = prepare(args.mode)
    print('Roads without test windows:', [r[1] for r in tables['model_roads'] if r[3] == 0])
    print('Expected rows for this run:', {k: len(v) for k,v in tables.items()})
    if args.action == 'offline':
        db = sqlite3.connect(':memory:')
        try:
            db.execute('PRAGMA foreign_keys=ON')
            for _ in range(2):
                migrate(db,False)
                insert(db,tables,False)
            if db.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Foreign key failure')
            print('OFFLINE CHECK PASSED (SQLite in memory only)')
        finally:
            db.close()
        return
    import psycopg
    try:
        with connect() as db:
            if not db.info.pgconn.ssl_in_use:
                raise ValueError('TLS required')
            migrate(db)
            insert(db,tables)
            if args.action == 'check':
                db.rollback()
        print('POSTGRES CHECK PASSED (rolled back)' if args.action=='check'
              else 'POSTGRES IMPORT VERIFIED AND COMMITTED')
    except psycopg.Error as exc:
        sys.exit(f'PostgreSQL failure: {type(exc).__name__}, SQLSTATE {exc.sqlstate or "unavailable"}. '
                 'Check the direct URL, TLS, permissions and network. Keep the connection URL private.')
    except (ValueError,UnicodeError) as exc:
        sys.exit('PostgreSQL verification failed. Check URL and stored data. '+type(exc).__name__)


if __name__ == '__main__':
    main()
