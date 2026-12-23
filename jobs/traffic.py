"""Module 10. Only a fresh full run can publish live forecasts."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from data_pipeline.history_source import request
from data_pipeline.prepare_dataset import clean
from ml.forecast_bundle import Forecast, sha
from traffic_core.features import FEATURES, features
from jobs.state import save, fresh, utc, ROOT

NY = ZoneInfo('America/New_York')
UTC = timezone.utc
STEP = timedelta(minutes=5)


def local_to_utc(dt):
    if dt.tzinfo is not None:
        raise ValueError('Expected a source-local timestamp')
    early, late = [dt.replace(tzinfo=NY,fold=f).astimezone(UTC) for f in (0,1)]
    if early != late:
        raise ValueError('Ambiguous or nonexistent source time')
    return early


def latest():
    rows = request({'$select':'max(data_as_of) as latest'})
    stamp = datetime.fromisoformat(rows[0]['latest'])
    return local_to_utc(stamp)


def recent(roads, end):
    if not roads or not all(r.isdecimal() for r in roads):
        raise ValueError('Invalid road IDs')
    start = end - timedelta(minutes=100)
    links = ','.join("'"+r+"'" for r in roads)
    where = (f"link_id IN ({links}) AND data_as_of >= '{start.isoformat()}' "
             f"AND data_as_of < '{end.isoformat()}'")
    result = request({'$select':'link_id,speed,travel_time,data_as_of',
                      '$where':where, '$order':'data_as_of,link_id,:id','$limit':5001})
    if len(result) > 5000:
        raise ValueError('Response exceeds the safe row limit')
    return pd.DataFrame(result)


def build(frame, model, now):
    """Build the same closed, median five-minute bins and 9 features as Module 4."""
    if frame.empty:
        return []
    if not {'speed','travel_time','data_as_of','link_id'}.issubset(frame.columns):
        raise ValueError('Unexpected NYC columns')
    now_local = now.astimezone(NY).replace(tzinfo=None)
    df = clean(frame)
    df = df[(df.end <= now_local) & (df.end > now_local-timedelta(minutes=100))]
    items = []
    for road, group in df.groupby('link_id'):
        if road not in model.meta['roads']:
            continue
        med = group.groupby('end').speed.median().sort_index()
        end = med.index[-1].to_pydatetime()
        idx = pd.date_range(end=end,periods=15,freq='5min')
        last = pd.to_datetime(group[group.end==end].data_as_of,format='ISO8601').max().to_pydatetime()
        try:
            origin = local_to_utc(end)
            observed_at = local_to_utc(last)
            start = local_to_utc(idx[0].to_pydatetime())
        except ValueError:
            continue
        if origin-start != 14*STEP or not fresh(observed_at,now) or not fresh(origin,now):
            continue
        x = features(med.reindex(idx),model.meta['scaler'],np.zeros(len(idx),dtype=bool))[-12:]
        if not np.isfinite(x).all() or x[-1,1] != 0:
            continue
        speeds = model.predict(road,x[None])[0]
        if not np.isfinite(speeds).all() or (speeds < 0).any():
            continue
        for minutes, speed, band in zip((15,30,60),speeds,model.classify(road,speeds)):
            items.append(dict(road_id=road,origin=origin.isoformat(),
                              observed_at=observed_at.isoformat(),minutes=minutes,
                              target_time=(origin+timedelta(minutes=minutes)).isoformat(),
                              observed_speed=float(med.iloc[-1]),predicted_speed=float(speed),
                              speed_band=str(band)))
    return items


def cycle(model, key, clock=utc, check=latest, fetch=recent):
    now = clock()
    data = dict(run_id=key, checked_at=now.isoformat(),items=[],status='unavailable')
    try:
        stamp = check()
        data['latest_utc'] = stamp.isoformat()
        data['age_minutes'] = round((now-stamp).total_seconds()/60,2)
        if not fresh(stamp,now):
            data['status'] = 'future' if stamp>now else 'stale'
            return data
        end = pd.Timestamp(now.astimezone(NY).replace(tzinfo=None)).floor('5min').to_pydatetime()
        frame = fetch(model.meta['roads'],end)
    except Exception as exc:
        data['problem'] = type(exc).__name__
        return data
    try:
        data['items'] = build(frame,model,clock())
    except (KeyError,ValueError,TypeError,AttributeError) as exc:
        data['status']='invalid_data'
        data['problem']=type(exc).__name__
        return data
    data['status'] = 'fresh' if data['items'] else 'insufficient_history'
    return data


def validate(mode, model):
    """Compare replay predictions from real raw inputs to the corresponding Module 4 windows."""
    root = ROOT/'data/processed/v1'/mode/'train'
    raw = ROOT/'data/raw/history_v1'/mode
    frame = pq.read_table(raw/'2026-08-01.parquet').to_pandas()
    # Use a training-day origin so this does not touch held-out arrays.
    for hour in (18,12,9,21):
        local = datetime(2026,8,1,hour)
        values = build(frame,model,local_to_utc(local))
        if not values:
            continue
        checked = 0
        for row in values[::3]:
            road = row['road_id']
            t = datetime.fromisoformat(row['origin']).astimezone(NY).replace(tzinfo=None)
            with np.load(root/f'{road}.npz',allow_pickle=False) as d:
                k = np.flatnonzero(d['local_time_ns']==pd.Timestamp(t).value)[0]
                x = d['features'][k-11:k+1]
            forecast = model.predict(road,x[None])[0]
            actual = [v['predicted_speed'] for v in values if v['road_id']==road]
            np.testing.assert_allclose(actual, forecast,atol=1e-5,rtol=1e-6)
            checked += 1
        print('Historical parity passed:',checked,'roads,',len(values),'forecasts. No live writes.')
        return
    raise ValueError('No valid historical comparison window')


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['probe','replay','once','watch'])
    parser.add_argument('--mode',choices=['pilot','full'],default='full')
    parser.add_argument('--persist',action='store_true')
    parser.add_argument('--cycles',type=int,default=12)
    args = parser.parse_args()
    if args.action=='probe':
        try:
            stamp=latest()
        except Exception as exc:
            raise SystemExit('Source unavailable: '+type(exc).__name__) from None
        now=utc()
        print('Latest inferred UTC:',stamp.isoformat(),'Age minutes:',round((now-stamp).total_seconds()/60,1))
        print('Timestamp fresh:',fresh(stamp,now),'(assuming America/New_York)')
        return
    folder = ROOT/'artifacts/models/module7'/args.mode
    key = sha(folder/'manifest.json')
    report = json.loads((ROOT/'reports/evaluation/module7'/args.mode/'validation/summary.json').read_bytes())
    if report['manifest_sha256']!=key:
        raise ValueError('Frozen selection mismatch')
    model = Forecast(folder)
    if model.meta['features'] != FEATURES or model.meta['horizons_minutes'] != [15,30,60]:
        raise ValueError('Incompatible model')
    if args.action=='replay':
        return validate(args.mode,model)
    if args.mode!='full' or not 1<=args.cycles<=72:
        parser.error('Use full mode and 1-72 cycles for polling')
    count = args.cycles if args.action=='watch' else 1
    for i in range(count):
        start = time.monotonic()
        state = cycle(model,key)
        state['database']='skipped'
        if args.persist and state['items']:
            from jobs.writer import persist
            try:
                persist(state)
                state['database']='committed'
            except Exception as exc:
                state['database']='failed'
                state['db_error']=type(exc).__name__
                state['sqlstate']=getattr(exc,'sqlstate',None)
        save(state)
        print(json.dumps({k:v for k,v in state.items() if k!='items'}),flush=True)
        print('Current forecasts:',len(state['items']),flush=True)
        if state['database']=='failed':
            raise SystemExit('Database write failed. Inspect the safe error code above.')
        if i+1<count:
            time.sleep(max(1,300-(time.monotonic()-start)))


if __name__=='__main__':
    with threadpool_limits(limits=1):
        run()
