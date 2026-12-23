"""Optional Neon writer. Only auto-updatable views of live UTC rows are writable."""
import os
import secrets
from datetime import datetime, timezone
from psycopg import sql

from backend.api.access import connect, parse, owner_input, protect, secret_file
from .state import utc, fresh

ROLE='traffic_ingest'
VIEWS=('live_observations','live_predictions')


def setup_db(db, password):
    db.execute("SELECT set_config('traffic_setup.writer_password', %s, true)",(password,))
    db.execute("""DO $setup$
        BEGIN
            EXECUTE format('CREATE ROLE traffic_ingest LOGIN PASSWORD %L',
                           current_setting('traffic_setup.writer_password'));
        END
        $setup$;""")
    db.execute('GRANT USAGE ON SCHEMA traffic_sense TO traffic_ingest')
    for view, table in zip(VIEWS,('observations','predictions')):
        db.execute(sql.SQL("""CREATE VIEW traffic_sense.{} AS
                       SELECT * FROM traffic_sense.{} WHERE source='live' AND clock='UTC'
                       WITH CASCADED CHECK OPTION""").format(sql.Identifier(view),sql.Identifier(table)))
        db.execute(sql.SQL('GRANT SELECT, INSERT, DELETE ON traffic_sense.{} TO traffic_ingest')
                   .format(sql.Identifier(view)))


def writer_file():
    return secret_file().with_name('ingest.dpapi')


def verify(db):
    if db.execute('SELECT current_user').fetchone()[0]!=ROLE:
        raise ValueError('Wrong ingestion account')
    for v in VIEWS:
        if db.execute("SELECT has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')",
                      ('traffic_sense.'+v[5:],)).fetchone()[0]:
            raise ValueError('Writer must not modify base tables directly')
        db.execute(sql.SQL('SELECT 1 FROM traffic_sense.{} LIMIT 0').format(sql.Identifier(v)))


def provision():
    url=owner_input()
    if not url:
        raise SystemExit('Cancelled')
    host=parse(url,'neondb_owner')['host']
    path=writer_file()
    pending=path.with_suffix('.pending')
    if input(f'Create or verify live views and traffic_ingest on {host}? Type YES: ')!='YES':
        raise SystemExit('Cancelled')
    path.parent.mkdir(exist_ok=True,parents=True)
    with connect(url,'neondb_owner') as db:
        exists=db.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(ROLE,)).fetchone()
        for p in (pending,path):
            if p.exists() and parse(protect(p.read_text(),True),ROLE)['host']!=host:
                raise SystemExit('Different saved endpoint. No changes.')
        if not exists:
            password=secrets.token_urlsafe(36)
            target=f'postgresql://{ROLE}:{password}@{host}/neondb'
            encrypted=protect(target)
            if protect(encrypted,True)!=target:
                raise ValueError('Credential verification failed')
            setup_db(db,password)
            pending.write_text(encrypted,encoding='ascii')
    file=pending if pending.exists() else path
    if not file.exists():
        raise SystemExit('Existing role has no matching credential. No role modified.')
    with connect(protect(file.read_text(),True),ROLE) as db:
        verify(db)
    if file==pending:
        pending.replace(path)
    print('Live-only writer login verified. No forecasts inserted.')


def store(db, state, now):
    if state['status']!='fresh' or not state['items']:
        raise ValueError('Fresh data required')
    if not fresh(datetime.fromisoformat(state['checked_at']),now):
        raise ValueError('Expired check')
    observations={}
    forecasts=[]
    for p in state['items']:
        origin=datetime.fromisoformat(p['origin']).astimezone(timezone.utc)
        if not fresh(origin,now) or not fresh(datetime.fromisoformat(p['observed_at']),now):
            raise ValueError('Expired observation')
        key=(p['road_id'],origin.replace(tzinfo=None))
        observations[key]=p['observed_speed']
        forecasts.append((state['run_id'],*key,p['minutes'],p['predicted_speed'],p['speed_band']))
    if len(forecasts)!=3*len(observations):
        raise ValueError('Incomplete horizons')
    db.execute("SET LOCAL statement_timeout='20s'")
    db.execute('SELECT pg_advisory_xact_lock(804430)')
    for view in reversed(VIEWS):
        db.execute(sql.SQL("""DELETE FROM traffic_sense.{} WHERE origin <
                   (CURRENT_TIMESTAMP AT TIME ZONE 'UTC') - INTERVAL '48 hours'""")
                   .format(sql.Identifier(view)))
    with db.cursor() as cur:
        cur.executemany("""INSERT INTO traffic_sense.live_observations
            (road_id,origin,clock,source,speed) VALUES (%s,%s,'UTC','live',%s)
            ON CONFLICT DO NOTHING""", [(*k,v) for k,v in observations.items()])
        cur.executemany("""INSERT INTO traffic_sense.live_predictions
            (run_id,road_id,origin,clock,source,minutes,predicted_speed,speed_band)
            VALUES (%s,%s,%s,'UTC','live',%s,%s,%s) ON CONFLICT DO NOTHING""",forecasts)


    rows=db.execute('''SELECT p.road_id,p.origin,p.minutes,p.predicted_speed,p.speed_band,o.speed
        FROM traffic_sense.live_predictions p JOIN traffic_sense.live_observations o
        USING (road_id,origin,source,clock)
        WHERE p.run_id=%s AND p.origin >= %s''',
        (state['run_id'],min(k[1] for k in observations))).fetchall()
    stored={(r,t,h):(v,b,s) for r,t,h,v,b,s in rows}
    for _,r,t,h,v,b in forecasts:
        if stored.get((r,t,h))!=(v,b,observations[r,t]):
            raise ValueError('Conflicting forecast for an already stored origin')


def persist(state):
    url=os.getenv('TRAFFIC_WRITER_URL') or protect(writer_file().read_text(),True)
    with connect(url,ROLE) as db:
        verify(db)
        store(db,state,utc())


if __name__=='__main__':
    try:
        provision()
    except Exception as exc:
        raise SystemExit(f'Writer setup failed: {type(exc).__name__} {getattr(exc,"sqlstate",None)}') from None
