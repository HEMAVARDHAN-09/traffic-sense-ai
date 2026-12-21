# Module 3 - NYC DOT historical observations

Run in the repository root after Module 2. Python 3.11 x64, PowerShell.

    python -m pip install -r requirements/history.txt
    python -m unittest discover -s tests -v
    python -m data_pipeline.download_history pilot
    python -m data_pipeline.download_history pilot --verify

After checking the pilot:

    python -m data_pipeline.download_history full
    python -m data_pipeline.download_history full --verify

Run one process at a time. Resume with the same download command. Screening restarts if interrupted before roads.json is saved. After screening, each finished day is checkpointed separately. Offline verification checks the manifest, SHA-256 hashes, daily dates, selected IDs, counts and time-slot statistics. A missing or corrupted daily file can be downloaded again by rerunning without --verify. Do not edit the manifest or road catalog. When both the selected roads and the citywide count return zero, a zero-row Parquet file marks a source gap. Online reruns check for backfills. Offline verification preserves the gap. Do not interpolate across these gaps or create training sequences that cross them. HTTP failures and unconfirmed gaps stop the run.

Source: City of New York DOT, https://data.cityofnewyork.us/d/i4gi-tjb9 . Existing Module 2 NYC_APP_TOKEN is optional. Historical only. Screening uses August 1, 2026. Rank roads by number of distinct five-minute buckets with nonnegative finite speed, positive finite travel time and plausible geometry, requiring at least 231/288 buckets. This one-day screen can bias selection. Validate across training days in Module 4. The pilot takes the first two eligible roads for Aug 1-2. Full selects at most 50 for Aug 1 through Nov 30 inclusive. Catalog geometry is a snapshot, not guaranteed constant.

Outputs inside data/raw/history_v1 (Git ignored): roads.json and pilot/ or full/ with daily Zstandard Parquet, manifest.json and summary.json. Read only full/*.parquet for training, never combine pilot and full. All source fields are strings. Keep original speeds, timestamps and flags. Use link_id to join geometry. Repeated road/time keys are counted and retained for review, including possible clock changes. The nominal denominator is 288 wall-clock slots/day. No claim of complete or live data. Module 4 must resolve units, timezone, missing data and duplicates.

Development pilot on Linux Python 3.12: 35,527 screening rows, 45 eligible roads, 1,144 pilot rows and zero repeated road/time keys. These are observed results, not hardcoded acceptance criteria. No full run yet.
