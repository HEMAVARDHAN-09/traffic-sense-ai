# Module 10 — Traffic polling and forecast delivery

Run from the project root in VS Code, with .venv active. Reuse Modules 4, 7, 8 and 9. No new dependencies. Start with local verification.

## Preflight

```powershell
python -m pip check
python -m unittest discover -s tests -v
python -m jobs.traffic replay --mode pilot
python -m jobs.traffic replay
python -m jobs.traffic probe
python -m jobs.traffic once
```

Replay uses real August 1 training-day observations and compares predictions to the stored Module 4 feature arrays. It never opens held-out windows or publishes results. The probe queries the latest citywide timestamp from https://data.cityofnewyork.us/resource/i4gi-tjb9.json. A citywide timestamp alone cannot establish freshness for a modeled road.

The once command checks the frozen manifest and writes a status snapshot to artifacts/runtime/traffic.json. Exclude this folder from Git. Never load model files from untrusted sources. A stale or unreachable feed produces zero current forecasts. The program never shifts historical timestamps to the present.

## Serving

Stop any previous Uvicorn process. Use the new entry point in terminal 1.

```powershell
python -m uvicorn backend.api.current:app --host 127.0.0.1 --port 8000
```

Terminal 2 can run the scheduled worker and query the API. Use only one worker per workspace.

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/ready"
Invoke-RestMethod "$base/traffic" | Select-Object source,live,feed_status,checked_at,road_count
(Invoke-RestMethod "$base/traffic/4616197?minutes=15").items
python -m jobs.traffic watch --cycles 3
```

Polling starts immediately and repeats every five minutes while the terminal stays open. Default 12 cycles, maximum 72 per invocation. Ctrl+C stops polling. No background service or paid scheduler is installed.

The original /predictions, /analytics, /health and /ready retain their replay contract. Use /traffic for freshness-aware data. A fresh response contains only eligible current roads. A request for a missing road can independently fall back to replay. Always display source, live, feed_status and origin. The API never mixes current and replay rows in one response. A stale or missing worker snapshot falls back on read, even when the server keeps running. The API and worker currently require a shared local filesystem. A separate cloud deployment will need shared state or a database-backed reader.

## Timing and data quality

Assume America/New_York for naive source timestamps. That assumption and the physical speed unit are still unconfirmed. Current outputs use UTC. Replay preserves source-local time. Reuse the training median aggregation for completed five-minute bins, 15 bins of context for rolling features and one-step filling, then 12 model inputs. Reject expired timestamps (15 minutes or older), future readings, ambiguous times, invalid windows and negative forecasts. Never forward-fill the latest observed speed. Bands are experimental. Verify source semantics before public claims.

## Optional PostgreSQL history

This is a separate, opt-in step. Ensure the same dedicated project is selected and the Neon usage dashboard shows sufficient free allowance. The worker does not need the owner login during normal operation. No database setup is required for local-only polling.

```powershell
python -m jobs.writer
```

Use the masked owner dialog as in Module 9. Check the project hostname before typing YES. This creates a separate traffic_ingest role and two checked views limiting the role to live UTC rows. A Windows-encrypted credential is saved outside Git. For a future deployment use a protected TRAFFIC_WRITER_URL. Do not share either credential. Do not give the API owner or writer access.

After checking that the source is current, run one persist cycle first.

```powershell
python -m jobs.traffic once --persist
```

Expect database=skipped for zero fresh forecasts. A committed result means records were read back in the transaction and committed. Verify independently in Neon SQL Editor.

```sql
SELECT source, clock, count(*) AS rows, max(origin) AS newest_origin
FROM traffic_sense.predictions GROUP BY source, clock;
```

Only after confirming usage and fresh writes, try python -m jobs.traffic watch --cycles 3 --persist. Polling without --persist avoids recurring Neon writes. Budget continuous compute separately before unattended operation. Successive writes remove live UTC rows older than 48 hours. Cleanup runs only on a successful fresh import. The views exclude Module 8 replay rows. An existing forecast with conflicting values aborts the transaction. A write failure stops the loop and reports a safe error class.

## Git after verification

Add /artifacts/runtime/ to .gitignore if needed. Stage only jobs/__init__.py, jobs/traffic.py, jobs/state.py, jobs/writer.py, backend/api/current.py, tests/test_traffic.py, docs/module10.md and intended documentation or ignore updates. Suggested commit message is "feat: add freshness-aware NYC traffic polling and replay fallback".
