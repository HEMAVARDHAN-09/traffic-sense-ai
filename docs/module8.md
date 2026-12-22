# Module 8 — PostgreSQL storage

Use the project root in VS Code with Python 3.11 and the existing virtual environment. Keep the original private Module 7 exports. Only load trusted, locally trained joblib files. No separate Docker or psql installation is needed.

## Local checks

Run these commands separately and stop on errors.

```powershell
python -m unittest discover -s tests -v
python -m backend.database.setup pilot offline
python -m backend.database.setup full offline
python -m pip install --timeout 120 --retries 5 -r requirements/database.txt
python -m pip check
python -c "import psycopg; print(psycopg.__version__, psycopg.pq.version())"
```

Offline mode runs the shared DDL and writes twice to an in-memory SQLite database with foreign keys enabled. It does not connect to PostgreSQL. Expect two pilot roads and 36 full roads. The program identifies missing test coverage by reconciling per-road test counts across the three horizons. It does not rerun test evaluation. Investigate missing coverage separately.

## PostgreSQL

Use a new dedicated free Neon project. Choose Free in the console and skip paid options. Open Connect and choose the direct, non-pooled PostgreSQL connection string for the project's database owner. Use an account authorized for development. Never commit credentials, paste them into chat or include them in screenshots. Use the VS Code PowerShell terminal for the hidden prompt, not the Debug Console. An existing DATABASE_URL environment variable overrides the prompt. Check that you intend to use it before proceeding.

```powershell
Test-Path Env:DATABASE_URL
python -m backend.database.setup full check
```

The check command uses certificate and host verification and runs the migration, import and readback inside a transaction which it rolls back. It needs permission to create a schema. If the check succeeds, persist the same full import with the same connection.

```powershell
python -m backend.database.setup full apply
python -m backend.database.setup full check
```

The last check uses a new connection. To independently confirm persistence in the Neon SQL Editor, run the following read-only queries after apply.

```sql
SELECT run_id, count(*) AS modeled_roads, sum(test_windows) AS test_windows,
       count(*) FILTER (WHERE test_windows > 0) AS tested_roads
FROM traffic_sense.model_roads GROUP BY run_id;

SELECT road_id FROM traffic_sense.model_roads WHERE test_windows = 0;

SELECT run_id, source, minutes, count(*) FROM traffic_sense.predictions
GROUP BY run_id, source, minutes ORDER BY minutes;

SELECT minutes, mae, rmse, wape_pct, r2 FROM traffic_sense.evaluations
WHERE model = 'Selected' AND split = 'test' ORDER BY minutes;
```

For the current full run expect 36 modeled roads, 35 tested roads, 183841 test windows and 36 replay predictions at each of 15, 30 and 60 minutes. Do not publish database credentials in the frontend. Create a restricted runtime role before the API goes online. Administrative credentials are for migrations only.

## Data contract

- All tables use the dedicated traffic_sense schema. New connections must qualify table names or set the transaction-local search path.
- schema_versions tracks normalized SQL file digests. Never edit applied migrations. Add the next numbered simple DDL file, with semicolons only at statement boundaries.
- roads stores road IDs as text with geographic LineStrings in longitude, latitude order, serialized as GeoJSON text.
- model_runs is keyed by the Module 7 manifest digest. model_roads relates each model to roads, training speed references and held-out coverage.
- evaluations stores all seven model results across three horizons on validation and test. No independent congestion labels are claimed.
- observations stores one latest unfilled historical validation origin per road, reconstructed from normalized features. predictions stores its three model outputs, which can be negative for an unconstrained regressor. Source-local timestamps have no verified UTC offset. Target time equals origin plus minutes. Treat source_local as a separate time basis from future UTC observations.
- Only replay rows are seeded. Never show them as live traffic. Keep historical Parquet data local. Define retention and ingestion frequency before live rollout to stay within free limits.
- Imports compare stored values and fail on mismatches. Do not delete existing tables to fix an error. Check the selected database and artifact versions first.

## Git after verification

```powershell
git add backend/__init__.py backend/database/__init__.py backend/database/store.py backend/database/setup.py backend/database/migrations/001_core.sql requirements/database.txt tests/test_database.py docs/module8.md
git --no-pager diff --cached --stat
git --no-pager diff --cached --check
git status
```

After verification, include the updated project status and commit with the message "feat: add PostgreSQL storage and verified historical replay import".
