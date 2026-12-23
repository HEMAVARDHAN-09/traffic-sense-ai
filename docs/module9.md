# Module 9 — FastAPI replay API

Run from the existing TrafficSense AI project root in VS Code using Windows PowerShell 5.1 and the Python 3.11 virtual environment. The ZIP adds only new files. Keep the matching Module 7 full reports and Module 8 schema.

## Install and test

```powershell
python -m pip install --timeout 120 --retries 5 -r requirements/api.txt
python -m pip check
python -m unittest discover -s tests -v
```

Expect 64 tests in the combined project. The pinned TestClient can emit an httpx deprecation warning. Unit tests use contract fixtures and never contact Neon.

## Provision once on Windows

If an owner credential was ever disclosed, rotate it in Neon before use. Run the following command once for the dedicated TrafficSense project.

```powershell
python -m backend.api.access
```

In Neon choose Connect, production, neondb, neondb_owner and disable pooling. Paste the complete direct URL into the masked dialog. If Python has no Tk, use the Windows credential prompt's password field for the URL. Verify the hostname locally before typing YES. Clear your clipboard and clipboard history afterward. Never share screenshots of secrets.

The helper connects with verified TLS, creates traffic_api and grants schema usage and SELECT on six application tables. It sets read-only transactions by default, uses a randomly generated reader password, and does not save the owner URL. The local reader URI is protected with Windows DPAPI in %LOCALAPPDATA%/TrafficSenseAI/reader.dpapi. Only the same Windows user on the same machine should use this file. Do not commit or upload it. The helper never resets an existing role. After a failed commit, rerun setup on the same endpoint. An encrypted pending credential becomes active only after commit and successful login. A stale local file from the original setup can be replaced after this verification. Do not delete database objects or local credentials.

## Verify and serve

```powershell
python -m backend.api.smoke
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

The smoke test compares the startup snapshot with reports/evaluation/module7/full/test/summary.json. It checks the model fingerprint, road and prediction counts, test window total and mean errors. Expect 36 roads, 108 forecasts, 42 metrics and road 4456511 without test coverage.

Open http://127.0.0.1:8000/docs in a browser. Use a second VS Code terminal for these commands.

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/ready"
Invoke-RestMethod "$base/analytics" | ConvertTo-Json -Depth 6
(Invoke-RestMethod "$base/predictions/4456511").items | Format-Table
(Invoke-RestMethod "$base/models/performance?split=test").items | Where-Object model -eq 'Selected' | Format-Table
```

Press Ctrl+C in the server terminal to stop it.

## API contract

All endpoints use GET. Historical predictions retain source-local times and raw speed units. This is a historical replay with one observation per road. Road origins may differ. Speed bands are experimental. No endpoint performs live inference.

| Route | Meaning |
|---|---|
| /health | Process liveness |
| /ready | Snapshot status and counts |
| /roads | Road metadata with GeoJSON LineStrings and coverage |
| /roads/{road_id} | A single road |
| /predictions | Replay values and target times, optional minutes=15, 30 or 60 |
| /predictions/{road_id} | Same filters for one road |
| /analytics | Test coverage and predicted speed-band counts by horizon |
| /models/performance | Optional split=test or validation and minutes |
| /docs | Interactive Swagger UI |
| /openapi.json | Machine-readable schema |

An unknown road returns 404, malformed inputs return 422 and missing data returns 503. The server logs only the failure type and SQLSTATE for startup data errors. Verify the role, local reader file and network before restarting.

## Operational boundaries

A single repeatable-read transaction loads replay data at startup, then closes. No persistent pool or per-request database queries are needed. Restart after imports. The API checks that the dedicated account lacks table write privileges. The local React dev origins are allowed. Bind locally until public-access controls are ready. Module 10 will address data freshness and live ingestion separately.

For future deployment use a host-managed TRAFFIC_API_URL for the dedicated reader, never the owner. It overrides Windows configuration. TRAFFIC_RUN_ID can select one manifest digest if several full runs exist. No external deployment or secret publishing is performed here.

## Git after verification

```powershell
git add backend/api/__init__.py backend/api/access.py backend/api/repository.py backend/api/main.py backend/api/smoke.py requirements/api.txt tests/test_api.py tests/test_reader_setup.py docs/module9.md
git --no-pager diff --cached --stat
git --no-pager diff --cached --check
git status
```

After checking the staged files, add the updated project status and commit using the message "feat: serve verified traffic replay and evaluation metrics through FastAPI".
