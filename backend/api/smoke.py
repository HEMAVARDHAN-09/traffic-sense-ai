"""Compare the real Neon replay with the verified Module 7 report."""
from pathlib import Path
import json
import math
from fastapi.testclient import TestClient
from .main import app

def check(client, report):
    def fetch(url):
        response = client.get(url)
        if response.status_code != 200:
            raise RuntimeError(f'{url} returned HTTP {response.status_code}')
        return response.json()

    ready = fetch('/ready')
    stats = fetch('/analytics')
    roads = fetch('/roads')['items']
    forecasts = fetch('/predictions')['items']
    scores = fetch('/models/performance')['items']
    if (stats['run_id'] != report['manifest_sha256'] or stats['live']
            or len(roads) != report['roads']+len(stats['roads_without_test'])
            or stats['test_windows'] != report['windows'] or len(forecasts)!=3*len(roads)
            or len(scores)!=21 or ready['metrics']!=42):
        raise RuntimeError('Module 7 report mismatch')
    for name, expected in report['average_mae'].items():
        vals = [s['mae'] for s in scores if s['model']==name]
        if len(vals)!=3 or not math.isclose(sum(vals)/3,expected,abs_tol=1e-6):
            raise RuntimeError('Metric mismatch')
    print('Roads without test windows:',stats['roads_without_test'])
    print('Verified roads, predictions, metrics:',len(roads),len(forecasts),ready['metrics'])


if __name__=='__main__':
    path = Path(__file__).resolve().parents[2]/'reports/evaluation/module7/full/test/summary.json'
    with TestClient(app) as client:
        check(client, json.loads(path.read_bytes()))
    print('MODULE 9 DATABASE AND API CHECK PASSED')
