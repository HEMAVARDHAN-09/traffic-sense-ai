"""Load just the frozen replay once per server start. No training imports."""
import json
import os
from datetime import datetime, timedelta, timezone
from psycopg.rows import dict_row
from .access import reader, ROLE, TABLES


def load(db, mode='full', run_id=None):
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
    db.execute("SET LOCAL statement_timeout = '15s'")
    if db.execute('SELECT current_user').fetchone()[0] != ROLE:
        raise ValueError('Dedicated reader required')
    for name in TABLES:
        if db.execute("SELECT has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')",
                      ('traffic_sense.'+name,)).fetchone()[0]:
            raise ValueError('Role can modify project data')
    with db.cursor(row_factory=dict_row) as cur:
        runs = cur.execute("""SELECT run_id, weights_json, speed_unit
            FROM traffic_sense.model_runs WHERE mode=%s
            AND (%s::text IS NULL OR run_id=%s) LIMIT 2""",(mode,run_id,run_id)).fetchall()
        if len(runs) != 1:
            raise ValueError('Expected one model run. Set TRAFFIC_RUN_ID if needed.')
        run = runs[0]
        key = (run['run_id'],)
        roads = cur.execute("""SELECT r.*, m.test_windows, m.reference_speed
            FROM traffic_sense.model_roads m JOIN traffic_sense.roads r USING(road_id)
            WHERE m.run_id=%s ORDER BY r.road_id""",key).fetchall()
        forecasts = cur.execute("""SELECT p.road_id,p.origin,p.minutes,p.speed_band,
            p.predicted_speed,o.speed AS observed_speed
            FROM traffic_sense.predictions p JOIN traffic_sense.observations o
            USING (road_id,origin,clock,source)
            WHERE p.run_id=%s AND p.source='replay' AND p.clock='source_local'
            ORDER BY p.road_id,p.minutes""",key).fetchall()
        scores = cur.execute("""SELECT split,model,minutes,windows,mae,rmse,wape_pct,r2
            FROM traffic_sense.evaluations WHERE run_id=%s ORDER BY split,model,minutes""",key).fetchall()
    for r in roads:
        r['geometry'] = json.loads(r.pop('geometry_geojson'))
        r['has_test_coverage'] = r['test_windows'] > 0
    for p in forecasts:
        p['target_time'] = p['origin'] + timedelta(minutes=p['minutes'])
    expected = {(r['road_id'],h) for r in roads for h in (15,30,60)}
    if (not expected or len(forecasts)!=len(expected)
            or {(p['road_id'],p['minutes']) for p in forecasts} != expected
            or len(scores)!=42):
        raise ValueError('Incomplete Module 8 replay')
    return dict(run_id=run['run_id'], speed_unit=run['speed_unit'],
                weights=json.loads(run['weights_json']), roads=roads, predictions=forecasts,
                scores=scores, loaded_at=datetime.now(timezone.utc))


def snapshot():
    with reader() as db:
        return load(db, run_id=os.getenv('TRAFFIC_RUN_ID'))
