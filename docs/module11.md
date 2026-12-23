# Module 11 · TrafficSense AI dashboard

The dashboard uses React, TypeScript, Vite and Tailwind. It reads the Module 10 API. The browser never needs a PostgreSQL connection string. Keep all credentials out of frontend files and VITE variables.

## Run locally

Use two VS Code PowerShell terminals. If the API is already running on port 8001, leave it running and skip the first block.

```powershell
Set-Location 'E:\Projects\traffic-sense-ai'
.\.venv\Scripts\python.exe -m uvicorn backend.api.current:app --host 127.0.0.1 --port 8001
```

Use the existing Node 26 installation in terminal 2.

```powershell
Set-Location 'E:\Projects\traffic-sense-ai\frontend'
npm.cmd ci
npm.cmd test
npm.cmd run build
npm.cmd run verify
npm.cmd run dev
```

Stop at any error. Open http://127.0.0.1:5173. Use Ctrl+C to stop the frontend. To inspect the production build locally, run npm.cmd run preview and open http://127.0.0.1:4173.

## Data flow and checks

- src/data.ts joins the traffic snapshot to the road catalog by ID and checks model run, clock, forecast offsets and consistency. src/main.tsx owns the interface and refresh logic. src/style.css defines the layout and themes.
- Vite proxies /api/roads and /api/traffic to port 8001 in development and local preview. Static hosting will need a matching proxy or a public HTTPS API base configured via VITE_API_BASE at build time and a matching backend CORS policy.
- npm.cmd test runs 12 offline checks. tests/pilot.json contains two historical pilot roads and their forecasts captured from the local Module 10 API with geometry omitted. Only the tests read it. npm.cmd run verify checks the running API using the same join as the UI.
- Expect 36 catalog roads and 108 forecasts for the full replay, with 36 at each horizon. Partial live coverage can be smaller. If /traffic returns 404, check that the running server uses backend.api.current and the correct port. If it returns 503, check Module 9 reader access and the API startup log.
- Switch horizons and compare counts with /traffic?minutes=30. Summary cards and the ring cover all roads at the selected horizon. Search and band filters affect the table only. Choose a road name to change the chart. Lines connect available observations and forecasts for readability.
- Save a road, reload and open Saved roads. The theme and bookmarks stay in local browser storage where available. Saved roads without forecasts for this horizon are hidden.
- Test refresh with the API stopped, then restart it and retry. A failed request clears prior forecasts. The refresh button retrieves the API snapshot. Only the separate Module 10 worker checks NYC DOT.
- The replay clock is displayed as recorded. Live times display in UTC. Raw units and speed bands remain provisional. Live ingestion still needs verification with fresh data.

## Commit after local checks

From the frontend directory return to the project root. Stage only reviewed source files, documentation and the updated progress record.

```powershell
Set-Location 'E:\Projects\traffic-sense-ai'
git status --short
git add -- frontend docs/module11.md PROJECT_STATUS.md
git --no-pager diff --cached --stat
git --no-pager diff --cached --check
```

Confirm no secrets, node_modules or dist files are staged. After successful checks run the following.

```powershell
git commit -m "feat: add responsive React traffic dashboard with replay-aware forecasts"
git push
git status
```

Module 11 awaits full local verification. Modules 12 through 16 remain pending.
