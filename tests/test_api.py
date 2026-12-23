"""Small artificial HTTP contract fixtures. No cloud credentials needed."""
import unittest
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from backend.api.main import create_app
from backend.api.access import parse, ROLE


def fixture():
    t = datetime(2020,1,1)
    return dict(run_id='unit',loaded_at=datetime.now(timezone.utc),speed_unit='raw speed',
                weights={'example':1.0},
                roads=[dict(road_id='7',name='fixture',borough=None,reference_speed=10.,
                            test_windows=0,has_test_coverage=False,
                            geometry={'type':'LineString','coordinates':[[0,0],[1,1]]})],
                predictions=[dict(road_id='7',origin=t,target_time=t+timedelta(minutes=m),
                                  minutes=m,observed_speed=0,predicted_speed=1,speed_band='slow')
                             for m in (15,30,60)],
                scores=[dict(model='Selected',minutes=15,split=s,windows=1,mae=0,rmse=0,
                             wape_pct=None,r2=None) for s in ('test','validation')])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(create_app(fixture))
        self.c.__enter__()
        self.addCleanup(self.c.__exit__,None,None,None)

    def test_docs(self):
        self.assertEqual(self.c.get('/docs').status_code,200)
        self.assertIn('/analytics',self.c.get('/openapi.json').json()['paths'])

    def test_road(self):
        self.assertFalse(self.c.get('/roads/7').json()['has_test_coverage'])
        self.assertEqual(len(self.c.get('/roads').json()['items']),1)

    def test_missing(self):
        for path in ['/roads/8','/predictions/8']:
            self.assertEqual(self.c.get(path).status_code,404)

    def test_invalid(self):
        for path in ['/roads/a','/predictions?minutes=20','/models/performance?split=train']:
            self.assertEqual(self.c.get(path).status_code,422)

    def test_horizons(self):
        self.assertEqual(len(self.c.get('/predictions').json()['items']),3)
        self.assertEqual(len(self.c.get('/predictions/7?minutes=30').json()['items']),1)

    def test_replay(self):
        data=self.c.get('/analytics').json()
        self.assertFalse(data['live'])
        self.assertEqual(data['roads_without_test'],['7'])
        self.assertEqual(data['bands_by_minutes']['60']['slow'],1)

    def test_metrics(self):
        for s in ['test','validation']:
            result=self.c.get('/models/performance?split='+s).json()
            self.assertEqual([r['split'] for r in result['items']],[s])

    def test_read_only(self):
        self.assertEqual(self.c.post('/roads').status_code,405)

    def test_unavailable(self):
        def fail():
            raise RuntimeError('secret text')
        with self.assertLogs(level="ERROR"), TestClient(create_app(fail)) as c:
            self.assertEqual(c.get('/health').status_code,200)
            self.assertEqual(c.get('/ready').status_code,503)
            self.assertNotIn('secret text',c.get('/roads').text)

    def test_reject_owner(self):
        with self.assertRaises(ValueError):
            parse('postgresql://neondb_owner:test@db.neon.tech/neondb',ROLE)

    def test_origins(self):
        for origin,allowed in [('http://localhost:5173',True),('https://example.org',False)]:
            headers=self.c.get('/health',headers={'Origin':origin}).headers
            self.assertEqual('access-control-allow-origin' in headers,allowed)
