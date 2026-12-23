"""Neon login setup. Only the reader secret is persisted, protected by Windows DPAPI."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import urlsplit, unquote

import certifi
import psycopg
from psycopg import sql

ROLE = 'traffic_api'
TABLES = ('roads','model_runs','model_roads','predictions','observations','evaluations')


def parse(value, role):
    p = urlsplit(value.strip())
    if (p.scheme not in ('postgres','postgresql') or p.username != role
            or not p.hostname or not p.hostname.endswith('.neon.tech')
            or '-pooler.' in p.hostname or p.port not in (None,5432)
            or p.path != '/neondb' or not p.password or '*' in unquote(p.password)):
        raise ValueError('Use the direct Neon URL with the expected role and database.')
    return dict(host=p.hostname, dbname='neondb', user=role, password=unquote(p.password))


def connect(value, role):
    return psycopg.connect(**parse(value,role), sslmode='verify-full',
                           sslrootcert=certifi.where(), channel_binding='require',
                           application_name='trafficsense_api', connect_timeout=20)


def grant(db, password):
    if db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(ROLE,)).fetchone():
        raise ValueError('Role already exists. Existing password was not changed.')
    # Neon requires a password, not a client-generated SCRAM verifier.
    # Bind it separately so the outer SQL text contains no literal password.
    db.execute("SELECT set_config('traffic_setup.reader_password', %s, true)", (password,))
    db.execute("""
        DO $setup$
        BEGIN
            EXECUTE format('CREATE ROLE traffic_api LOGIN PASSWORD %L',
                           current_setting('traffic_setup.reader_password'));
        END
        $setup$;
    """)
    db.execute('ALTER ROLE traffic_api SET default_transaction_read_only = on')
    db.execute('GRANT USAGE ON SCHEMA traffic_sense TO traffic_api')
    for table in TABLES:
        db.execute(sql.SQL('GRANT SELECT ON traffic_sense.{} TO traffic_api').format(sql.Identifier(table)))


def secret_file():
    return Path(os.environ['LOCALAPPDATA'])/'TrafficSenseAI'/'reader.dpapi'


def protect(text, decrypt=False):
    # Only the fixed script is a command-line argument. The secret travels via stdin.
    cmd = ('[Net.NetworkCredential]::new("",(ConvertTo-SecureString -String $s)).Password'
           if decrypt else 'ConvertFrom-SecureString (ConvertTo-SecureString -String $s -AsPlainText -Force)')
    result = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',
                             '$ErrorActionPreference="Stop"; $s=[Console]::In.ReadToEnd(); '+cmd],
                            input=text, text=True, capture_output=True, timeout=20, check=True)
    if not result.stdout.strip():
        raise ValueError('Empty credential')
    return result.stdout.strip()


def reader():
    url = os.getenv('TRAFFIC_API_URL')
    if not url:
        url = protect(secret_file().read_text(encoding='ascii'), True)
    return connect(url, ROLE)


def owner_input():
    try:
        import tkinter as tk
        from tkinter.simpledialog import askstring
    except ImportError:
        # A standard Windows credential dialog for Python builds without Tk.
        cmd = ("$c=Get-Credential -UserName 'Neon' -Message 'Paste direct owner URL in Password'; "
               "if ($c) { $c.GetNetworkCredential().Password }")
        return subprocess.run(['powershell.exe','-NoProfile','-Command',cmd],
                              capture_output=True,text=True,check=True).stdout.strip()
    root = tk.Tk()
    root.withdraw()
    try:
        return askstring('TrafficSense AI', 'Paste the direct Neon owner URL for neondb',
                         show='*',parent=root)
    finally:
        root.destroy()


def provision(url, path):
    host = parse(url,'neondb_owner')['host']
    pending = path.with_suffix('.pending')
    path.parent.mkdir(parents=True,exist_ok=True)
    with connect(url,'neondb_owner') as db:
        exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(ROLE,)).fetchone()
        if exists:
            # Never reset an existing role or grant rights to an unknown account.
            for file in (pending, path):
                if file.exists():
                    target = protect(file.read_text(encoding='ascii'),True)
                    if parse(target, ROLE)['host'] != host:
                        continue
                    verify_login(target)
                    if file == pending:
                        pending.replace(path)
                    print('Existing reader verified. No grants changed.')
                    return
            sys.exit('Role exists without a matching local credential. No changes made.')
        for file in (path, pending):
            if file.exists():
                old = protect(file.read_text(encoding='ascii'),True)
                if parse(old,ROLE)['host'] != host:
                    sys.exit('Local credential belongs to a different endpoint. Stopped.')
        password = secrets.token_urlsafe(36)
        target = f'postgresql://{ROLE}:{password}@{host}/neondb'
        protected = protect(target)
        if protect(protected,True) != target:
            raise ValueError('Windows credential check failed')
        grant(db,password)
        pending.write_text(protected,encoding='ascii')
    # The database context has committed. Keep the old file until login succeeds.
    print('Role committed. Checking reader login...')
    verify_login(target)
    pending.replace(path)
    print('Reader verified and saved. Run python -m backend.api.smoke')


def verify_login(target):
    with connect(target,ROLE) as db:
        if db.execute('SELECT current_user').fetchone()[0] != ROLE:
            raise ValueError('Incorrect reader')
        for table in TABLES:
            name = 'traffic_sense.' + table
            allowed, writable = db.execute(
                "SELECT has_table_privilege(current_user,%s,'SELECT'), "
                "has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')",
                (name,name)).fetchone()
            if not allowed or writable:
                raise ValueError('Unexpected permissions')


def setup():
    if os.getenv('TRAFFIC_API_URL'):
        sys.exit('TRAFFIC_API_URL overrides local credentials. Check configuration first.')
    url = owner_input()
    if not url:
        sys.exit('Cancelled. No changes.')
    host = parse(url,'neondb_owner')['host']
    if input(f'Check or create read-only traffic_api on {host}/neondb? Type YES: ').strip() != 'YES':
        sys.exit('Cancelled. No changes.')
    provision(url,secret_file())


if __name__ == '__main__':
    try:
        setup()
    except Exception as exc:
        print('Reader setup failed:',type(exc).__name__,getattr(exc,'sqlstate',None))
        sys.exit(1)
