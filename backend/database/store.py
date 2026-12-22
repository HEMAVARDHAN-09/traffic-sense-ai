"""One transaction per import. SQLite is used only by offline tests."""
import hashlib
import os
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

MIGRATIONS = Path(__file__).parent/'migrations'


def connect():
    import psycopg
    import certifi
    url = os.getenv('DATABASE_URL') or getpass('Paste private Neon connection URL (hidden), then press Enter: ')
    parsed = urlsplit(url.strip())
    if (parsed.scheme not in ('postgres','postgresql') or not parsed.hostname
            or not parsed.username or not parsed.password or not parsed.path.strip('/')):
        raise ValueError('Expected a PostgreSQL connection URI')
    return psycopg.connect(url.strip(), sslmode='verify-full', sslrootcert=certifi.where(),
                           connect_timeout=20, application_name='trafficsense_module8')


def migrate(db, postgres=True):
    if postgres:
        db.execute('SELECT pg_advisory_xact_lock(804427)')
        db.execute('CREATE SCHEMA IF NOT EXISTS traffic_sense')
        db.execute('REVOKE ALL ON SCHEMA traffic_sense FROM PUBLIC')
        db.execute('SET LOCAL search_path TO traffic_sense')
        db.execute("SET LOCAL statement_timeout = '45s'")
    db.execute('CREATE TABLE IF NOT EXISTS schema_versions (name TEXT PRIMARY KEY, digest TEXT NOT NULL)')
    previous = dict(db.execute('SELECT name,digest FROM schema_versions').fetchall())
    files = sorted(MIGRATIONS.glob('*.sql'))
    if not files or set(previous) - {f.name for f in files}:
        raise ValueError('Missing migration')
    for path in files:
        sql = path.read_text(encoding='utf8')
        digest = hashlib.sha256(sql.encode()).hexdigest()
        if path.name in previous:
            if previous[path.name] != digest:
                raise ValueError('Applied migration changed. Add a new migration.')
            continue
        # Migration files contain simple DDL statements only.
        for statement in sql.split(';'):
            if statement.strip():
                db.execute(statement)
        db.execute('INSERT INTO schema_versions VALUES (%s,%s)' if postgres else
                   'INSERT INTO schema_versions VALUES (?,?)', (path.name, digest))


# Fixed table and column names. Values always use bound parameters.
KEYS = {'roads': 1, 'model_runs': 1, 'model_roads': 2, 'evaluations': 4,
        'observations': 4, 'predictions': 6}


def insert(db, tables, postgres=True):
    token = '%s' if postgres else '?'
    for table, keys in KEYS.items():
        rows = tables[table]
        if not rows:
            raise ValueError('Empty table: '+table)
        slots = ','.join([token]*len(rows[0]))
        cur = db.cursor()
        try:
            cur.executemany(f'INSERT INTO {table} VALUES ({slots}) ON CONFLICT DO NOTHING', rows)
            # Detect conflicting records instead of silently replacing historical data.
            columns = cur.execute(f'SELECT * FROM {table} LIMIT 0').description
            names = ','.join(item[0] for item in columns[:keys])
            params = tuple(v for row in rows for v in row[:keys])
            group = ','.join([token]*keys)
            filters = ','.join(['('+group+')']*len(rows))
            cond = f'({names}) IN ({filters})'
            found = cur.execute(f'SELECT * FROM {table} WHERE {cond}', params).fetchall()
            def normalized(row):
                return tuple(str(v) if hasattr(v, 'isoformat') else v for v in row)
            if set(map(normalized, found)) != set(map(normalized, rows)):
                raise ValueError('Stored rows differ in '+table)
        finally:
            cur.close()
