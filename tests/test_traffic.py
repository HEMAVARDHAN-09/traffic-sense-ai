"""Isolated fixtures exercise clock boundaries and outages without calling NYC or Neon."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from jobs.traffic import build, cycle, local_to_utc
from jobs.state import save, read, fresh
from jobs.writer import store
from backend.api.current import create_current
from backend.api.main import create_app

T=datetime(2026,8,1,18,tzinfo=timezone.utc)


def fixture():
    m=Mock()
    m.meta={'roads':['7'],'scaler':{'mean':1.,'std':1.}}
    m.predict.return_value=np.ones((1,3))
    m.classify.return_value=['normal']*3
    times=pd.date_range('2026-08-01 12:46',periods=15,freq='5min')
    df=pd.DataFrame(dict(link_id='7',data_as_of=times.astype(str),speed=1.,travel_time=3))
    return m,df


class FlowTests(TestCase):
    def test_closed_only(self):
        m,d=fixture()
        d.loc[len(d)]=['7','2026-08-01 14:00:00',200,10]
        results=build(d,m,T)
        self.assertEqual([r['minutes'] for r in results],[15,30,60])
        self.assertEqual(results[0]['observed_speed'],1)
        self.assertEqual(m.predict.call_args.args[1].shape,(1,12,9))

    def test_stale(self):
        fetch=Mock()
        state=cycle(Mock(),'a',lambda:T,lambda:T-timedelta(days=1),fetch)
        self.assertEqual(state['status'],'stale')
        fetch.assert_not_called()

    def test_clock(self):
        self.assertFalse(fresh(T+timedelta(seconds=1),T))
        self.assertFalse(fresh(T-timedelta(minutes=15),T))
        self.assertEqual(cycle(Mock(),'x',lambda:T,lambda:T+timedelta(hours=1))['status'],'future')

    def test_dst(self):
        for stamp in [datetime(2026,11,1,1,15),datetime(2026,3,8,2,10)]:
            with self.assertRaises(ValueError):
                local_to_utc(stamp)

    def test_missing(self):
        m,d=fixture()
        self.assertEqual(len(build(d.drop(index=8),m,T)),3)
        self.assertEqual(build(d.drop(index=[8,9]),m,T),[])

    def test_bad_latest(self):
        m,d=fixture()
        d.loc[11:,'travel_time']=0
        self.assertFalse(build(d,m,T))

    def test_connection_loss(self):
        data=cycle(Mock(),'a',lambda:T,Mock(side_effect=TimeoutError('private')))
        self.assertEqual(data['status'],'unavailable')
        self.assertNotIn('private',str(data))

    def test_no_stale_write(self):
        db=Mock()
        with self.assertRaises(ValueError):
            store(db,dict(status='stale'),T)
        db.execute.assert_not_called()

    def test_snapshot(self):
        m,d=fixture()
        state=cycle(m,'x',lambda:T,lambda:T,lambda *_:d)
        with TemporaryDirectory() as td:
            path=Path(td)/'state.json'
            save(state,path)
            self.assertEqual(len(read('x',T,path)[1]),3)
            self.assertFalse(read('x',T+timedelta(minutes=12),path)[1])
            self.assertFalse(read('other',T,path)[1])
            self.assertEqual(read('x',T+timedelta(minutes=16),path)[0],'worker_expired')
            path.write_text('{')
            self.assertFalse(read('x',T,path)[1])

    def test_routes(self):
        m,d=fixture()
        rows=build(d,m,T)
        def source():
            road=dict(road_id='7',name='fixture',borough=None,reference_speed=1.,
                      test_windows=1,has_test_coverage=True,
                      geometry=dict(type='LineString',coordinates=[[0,0],[1,1]]))
            return dict(run_id='x',speed_unit='raw speed',loaded_at=T,roads=[road],
                        predictions=rows,scores=[],weights={})
        for label,items in [('stale',[]),('fresh',rows)]:
            app=create_current(create_app(source),lambda *_:(label,items,T.isoformat()))
            with TestClient(app) as c:
                data=c.get('/traffic/7?minutes=30').json()
                self.assertEqual(data['live'],bool(items))
                self.assertEqual(len(data['items']),1)
                self.assertEqual(c.get('/traffic/8').status_code,404)
                self.assertEqual(c.get('/traffic?minutes=5').status_code,422)
                self.assertFalse(c.get('/predictions').json()['live'])
