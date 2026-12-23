"""Shared snapshot contract. Standard library only, so API needs no ML dependencies."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'artifacts/runtime/traffic.json'


def utc():
    return datetime.now(timezone.utc)


def fresh(stamp, now):
    return timedelta(0) <= now-stamp < timedelta(minutes=15)


def save(data, path=STATE):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        json.dump(data,f,allow_nan=False)
    Path(f.name).replace(path)


def read(run, now, path=STATE):
    try:
        data=json.loads(path.read_bytes())
        if data['run_id'] != run:
            return 'model_mismatch', [], None
        checked=datetime.fromisoformat(data['checked_at'])
        if not fresh(checked,now):
            return 'worker_expired', [], data['checked_at']
        if data['status']!='fresh':
            return data['status'], [], data['checked_at']
        current=[p for p in data['items'] if fresh(datetime.fromisoformat(p['observed_at']),now)
                 and fresh(datetime.fromisoformat(p['origin']),now)
                 and datetime.fromisoformat(p['target_time'])>now]
        return ('fresh' if current else 'expired'),current,data['checked_at']
    except (OSError,ValueError,KeyError,TypeError):
        return 'unavailable', [], None
