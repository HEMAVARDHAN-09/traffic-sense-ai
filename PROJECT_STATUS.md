# TrafficSense AI â€” Development Progress

Updated 23 December 2026

## Current status

The local FastAPI backend serves historical forecasts from Neon. It returned 36 roads, 108 forecasts and 42 evaluation metrics. The selected model's held-out results match Module 7 across all three horizons.

- **Current module** â€” Module 10 is in progress. Scheduling and fallback are verified. Fresh live ingestion and Neon persistence remain unverified.
- **Deployment** â€” The repository is public. The application has not been deployed.
- **Live data** â€” Reliable access to current traffic observations remains unverified.

## Project information

| Item | Details |
|---|---|
| Project | Real-Time Traffic Congestion Prediction Using Deep Learning |
| Repository | [HEMAVARDHAN-09/traffic-sense-ai](https://github.com/HEMAVARDHAN-09/traffic-sense-ai) |
| Development environment | Windows, VS Code, PowerShell 5.1 |
| Python | 3.11.18 in a project virtual environment |
| Hardware | Intel Core i7-1255U, 15.68 GiB RAM, Intel Iris Xe |
| Development budget | INR 0 |
| Deployment budget | INR 0 |
| Deployment goal | Publicly accessible application |

## Module progress

- [x] Module 0 - Architecture and planning
- [x] Module 1 - Environment and Git setup
- [x] Module 2 - Initial traffic data source assessment
- [x] Module 3 - Historical data collection
- [x] Module 4 - Data preprocessing and analysis
- [x] Module 5 - Machine learning baselines
- [x] Module 6 - Deep learning models
- [x] Module 7 - Model evaluation and optimization
- [x] Module 8 - PostgreSQL database
- [x] Module 9 - FastAPI backend
- [ ] Module 10 - Real-time prediction pipeline
- [x] Module 11 - React frontend
- [ ] Module 12 - Interactive traffic map
- [ ] Module 13 - Analytics and model dashboard
- [ ] Module 14 - Integration and testing
- [ ] Module 15 - Public cloud deployment
- [ ] Module 16 - GitHub documentation and resume

## Module 1 â€” Environment and Git setup

- [x] Verify hardware and available disk space
- [x] Configure VS Code and Python 3.11
- [x] Create and activate the virtual environment
- [x] Create project directories
- [x] Initialize Git and configure ignored files
- [x] Run the environment verification script
- [x] Make the initial commit and push to the public GitHub repository

## Module 2 â€” Traffic data source assessment

- [x] Install dependencies and implement the NYC DOT API client
- [x] Implement data validation and pass eight initial automated tests
- [x] Download a real traffic sample and generate a quality report
- [x] Check historical record counts and monthly availability
- [x] Inspect observation intervals and four months of road coverage
- [x] Review sample road geometry
- [x] Test the alternative live feed connection
- [x] Push the implementation and findings to GitHub

The sample contained 1,000 observations. Of these, 424 passed the initial candidate checks across 53 road segments. No candidate road had an observation within 15 minutes of the check. The alternative feed connection failed during testing.

## Module 3 â€” Historical data collection

- [x] Install PyArrow and implement the historical downloader
- [x] Automate road selection, pagination and retries
- [x] Support interrupted downloads and SHA-256 integrity checks
- [x] Download and verify the pilot dataset
- [x] Detect and record confirmed source gaps
- [x] Download, compress and verify the full historical dataset
- [x] Analyze road coverage and exclude raw data from Git
- [x] Test recovery and gap handling
- [x] Push the downloader and gap handling changes to GitHub

### Historical dataset

| Measure | Value |
|---|---|
| Source | NYC DOT Traffic Speeds |
| Dataset ID | i4gi-tjb9 |
| Period | 1 August through 30 November 2026 |
| Total observations | 1,548,732 |
| Road segments collected | 45 |
| Calendar days | 122 |
| Days with observations | 121 |
| Confirmed source gap | 12 October 2026 |
| Repeated road timestamps | 0 |
| Nominal sampling interval | 5 minutes |
| Storage | 122 Parquet files with Zstandard compression |
| Total Parquet size | 22,469,000 bytes (21.43 MiB) |

### Road coverage

- 38 roads had at least 90% nominal usable coverage.
- 7 roads had less than 90% nominal usable coverage.
- Coverage ranged from 55.98% to 97.70%.
- Module 4 selected 36 roads using training data only. The coverage figures above describe the entire collection period.

## Module 4 â€” Data preprocessing and analysis

- [x] Install NumPy, pandas and Matplotlib
- [x] Check dataset integrity and filter invalid observations
- [x] Align observations to five-minute intervals and handle gaps
- [x] Analyze outliers and generate exploratory charts
- [x] Split the dataset chronologically
- [x] Use training data only for road selection and normalization
- [x] Engineer features and generate forecast sequences
- [x] Pass 24 automated tests at this stage
- [x] Complete full preprocessing and push the implementation to GitHub

### Preprocessing results

| Measure | Value |
|---|---:|
| Original observations | 1,548,732 |
| Rejected observations | 85,669 |
| Extra observations consolidated within time bins | 5,547 |
| Original roads | 45 |
| Selected roads | 36 |
| Input features per time step | 9 |
| Input time steps | 12 |
| Total windows | 1,169,783 |
| Processed dataset size | 20.96 MiB |

### Chronological splits

| Split | First timestamp | Last timestamp | Windows |
|---|---|---|---:|
| Training | 2026-08-01 00:05 | 2026-10-25 00:00 | 814,458 |
| Validation | 2026-10-25 00:05 | 2026-11-12 00:00 | 171,484 |
| Held-out test | 2026-11-12 00:05 | 2026-12-01 00:00 | 183,841 |

### Forecast configuration

- Input history spans 60 minutes in 12 five-minute steps.
- The target is traffic speed 15, 30 and 60 minutes ahead.
- The nine features capture standardized speed, a fill indicator, cyclical hour and week features, weekend status, and the rolling 15-minute mean and standard deviation.
- Z-score normalization uses a training mean of 40.17354089453527 and a training standard deviation of 17.972622873748094.
- Speed and absolute error values use raw source units until the physical units are verified.

## Module 5 â€” Machine learning baselines

- [x] Install scikit-learn 1.8.0
- [x] Implement persistence, historical average and random forest forecasts
- [x] Run the pilot and full baseline experiments
- [x] Evaluate MAE, RMSE, WAPE and RÂ² at all three horizons
- [x] Save model bundles and measure batch inference time
- [x] Generate comparison reports and push the implementation to GitHub

The random forest used 144,000 sampled training windows across 36 roads. Its 36 model bundles occupy 19.09 MiB. All 36 roads contributed validation windows. Random forest had the lowest MAE among the three baselines at every horizon.

## Module 6 â€” Deep learning models

- [x] Implement LSTM, GRU and temporal convolutional network (TCN) models in NumPy
- [x] Run pilot training and verify the pilot summary
- [x] Train all three models for 12 epochs on the full run's 144,000-window sample
- [x] Evaluate all three models on 171,484 validation windows
- [x] Save three best-model files and three recovery checkpoints
- [x] Restore all three checkpoints and reproduce the validation MAEs
- [x] Generate learning curves, training history and road-level reports
- [x] Pass 35 local regression tests for Module 6
- [x] Push Module 6 to GitHub (26b0414)

### Training configuration

| Setting | Value |
|---|---|
| Hardware | CPU |
| Architecture | One shared model per architecture with learned road embeddings |
| Available training windows | 814,458 |
| Sample per model | 144,000 windows, using the same sampling scheme as random forest |
| Optimizer | Adam |
| Training loss | Smooth L1 on standardized speeds |
| Batch size | 512 |
| Epoch limit | 12 |
| Early stopping patience | 3 epochs |
| Checkpoint selection | Lowest average validation MAE |

### Neural model results

| Model | Epoch 1 MAE | Best epoch | Best MAE | Model bytes | Batch Âµs per window |
|---|---:|---:|---:|---:|---:|
| LSTM | 3.73982 | 10 | 3.42196 | 23,564 | 10.89 |
| GRU | 3.77469 | 12 | 3.42425 | 20,798 | 8.44 |
| TCN | 3.72103 | 12 | 3.42970 | 25,832 | 3.62 |

Timing comes from the second local run after checkpoint restoration. It measures batched prediction only. API, database and network latency remain unmeasured.

## Validation comparison

All six models used the same 171,484 validation windows. Average MAE gives equal weight to the three forecast horizons. Lower values indicate smaller average absolute errors.

| Model | 15 min MAE | 30 min MAE | 60 min MAE | Average MAE |
|---|---:|---:|---:|---:|
| LSTM | 2.7828 | **3.3989** | **4.0842** | **3.4220** |
| GRU | **2.7791** | 3.4065 | 4.0871 | 3.4242 |
| TCN | 2.7807 | 3.4006 | 4.1078 | 3.4297 |
| Random forest | 2.7857 | 3.4339 | 4.1161 | 3.4452 |
| Persistence | 3.0682 | 3.9394 | 5.1791 | 4.0622 |
| Historical average | 4.9426 | 4.9433 | 4.9485 | 4.9448 |

### Detailed validation metrics

| Model | Horizon | RMSE | WAPE | RÂ² |
|---|---:|---:|---:|---:|
| Random forest | 15 min | 4.7620 | 6.73% | 0.9287 |
| Random forest | 30 min | 5.7922 | 8.29% | 0.8946 |
| Random forest | 60 min | 6.7597 | 9.95% | 0.8567 |
| LSTM | 15 min | 4.9535 | 6.72% | 0.9228 |
| LSTM | 30 min | 5.9953 | 8.21% | 0.8871 |
| LSTM | 60 min | 7.0789 | 9.87% | 0.8429 |
| GRU | 15 min | 4.9235 | 6.71% | 0.9237 |
| GRU | 30 min | 5.9741 | 8.23% | 0.8879 |
| GRU | 60 min | 7.0715 | 9.88% | 0.8432 |
| TCN | 15 min | 4.9132 | 6.72% | 0.9241 |
| TCN | 30 min | 5.9743 | 8.21% | 0.8879 |
| TCN | 60 min | 7.0596 | 9.93% | 0.8437 |

### Interpretation

LSTM reduced average validation MAE by about 0.67% relative to random forest. Random forest achieved lower RMSE and higher RÂ² at all horizons. TCN was the fastest neural model in the local batch benchmark. Module 7 evaluates combining models.

### Local output locations

- Processed datasets â€” data/processed/v1/full/
- Baseline model bundles â€” artifacts/models/module5/full/
- Baseline reports â€” reports/evaluation/module5/full/
- Neural models and checkpoints â€” artifacts/models/module6/full/
- Neural reports â€” reports/evaluation/module6/full/
- Learning curves â€” reports/evaluation/module6/full/learning.png

## Outstanding data verification and limitations

- [ ] Confirm physical speed units across multiple roads.
- [ ] Confirm the source timezone. America/New_York remains a working assumption.
- [ ] Investigate remaining missing intervals and their impact on forecasts.
- [ ] Establish reliable live traffic access and detect stale observations.
- [ ] Verify that live features and historical training inputs are compatible.
- [ ] Define and validate how forecast speeds translate into congestion levels.

## Module 7 â€” Model evaluation and optimization

- [x] Pass 41 local tests and the dependency check
- [x] Compare 35 weight combinations on 171,484 validation windows across 36 roads
- [x] Compare sampled training and validation MAE for each neural model
- [x] Export and freeze the validation winner before test scoring
- [x] Verify matching dataset metadata and model manifest fingerprints
- [x] Evaluate all 183,841 test windows and generate road-level reports and plots
- [x] Publish Module 7 code and reports in commit f3e2a3b
- [x] Identify road 4456511 as the road without eligible test windows
- [ ] Investigate why road 4456511 had no eligible test windows

### Frozen ensemble

Random forest, LSTM, GRU and TCN each contribute 25%. The 19.165 MiB export includes 36 road-specific forest bundles, three neural networks and one manifest. Average MAE rose from 3.3357 on validation to 3.7623 on test, a gap of 0.4265 raw speed units. The road mix and time period differ, so the gap alone cannot establish overfitting.

### Held-out results

| Model | Mean test MAE |
|---|---:|
| Frozen ensemble | 3.7623 |
| TCN | 3.7854 |
| LSTM | 3.8018 |
| GRU | 3.8514 |
| Random forest | 4.0279 |
| Persistence | 4.1458 |
| Historical average | 6.2608 |

| Horizon | MAE | RMSE | WAPE | RÂ² | Mean road-level proxy agreement |
|---|---:|---:|---:|---:|---:|
| 15 min | 2.9907 | 5.0460 | 7.33% | 0.9196 | 86.84% |
| 30 min | 3.7119 | 6.1855 | 9.10% | 0.8793 | 83.24% |
| 60 min | 4.5842 | 7.5539 | 11.24% | 0.8204 | 79.20% |

The ensemble reduced test MAE by 9.25% relative to persistence and 0.61% relative to TCN, the strongest individual model. These are descriptive comparisons on this split.

### Limits and follow-up

- Only 35 roads contributed test windows. Road 4456511 has no held-out performance estimate.
- At 60 minutes, road 4616229 had MAE 10.8049. Road 4616319 had MAE 8.5826 and RÂ² of -0.0033. Review these roads before relying on longer forecasts.
- Speed bands use each road's 85th percentile observed training speed as a reference. Slow is below 50%, reduced is 50% to below 80%, and normal is at least 80% of that reference. Agreement compares predicted and observed speed bands averaged equally across roads. Independent congestion labels remain unverified.
- Retain the frozen result for reporting. Use a fresh evaluation period for future tuning.

### Reproducibility

- Local export â€” artifacts/models/module7/full/
- Validation reports â€” reports/evaluation/module7/full/validation/
- Test reports â€” reports/evaluation/module7/full/test/
- Model manifest SHA-256 â€” 824c1be15ee830a96c939ffe324bf31aa3a1681ddbb39c8dbf36525f377eb66b
- Dataset metadata SHA-256 â€” 6809179ba80b72b04ce0748bb4c6ce0d56737181b7bd96f299a12df150c6244f

## Module 8 â€” PostgreSQL database

- [x] Implement versioned migrations, indexes, foreign keys and transactional imports
- [x] Pass 48 local automated tests and run pilot and full offline imports
- [x] Configure Neon PostgreSQL with direct connections and full TLS verification using Certifi
- [x] Verify the cloud import in a transaction and roll it back
- [x] Confirm the seven tables and expected application row counts in Neon SQL Editor

### Cloud data

The production branch uses database neondb and schema traffic_sense. The project owner confirmed 259 application rows across six tables. The seventh table, schema_versions, tracks migrations separately.

| Table | Rows | Contents |
|---|---:|---|
| roads | 36 | Road names, boroughs and GeoJSON geometry |
| model_runs | 1 | Frozen ensemble configuration |
| model_roads | 36 | Training reference speeds and test coverage |
| evaluations | 42 | Seven models across three horizons and two splits |
| observations | 36 | One historical validation observation per road |
| predictions | 108 | Three historical forecasts per road |

All imported observations and predictions are historical replay examples. Keep them labeled as replay when exposing them through the API. Road 4456511 has a replay example but no held-out performance estimate. The full historical Parquet archive stays local.

### Follow-up

- [x] Pass 49 local tests after installing the TLS patch and push Module 8 in commit 059ac3d.
- [x] Create and verify the restricted traffic_api reader in Module 9.
- [ ] Define retention and check actual storage and compute usage before live ingestion.

## Module 9 â€” FastAPI backend

- [x] Implement eight GET endpoints with request validation, typed responses and interactive documentation
- [x] Verify the read-only traffic_api login against Neon and store the reader credential using Windows DPAPI
- [x] Pass 64 local automated tests, including recovery from reader setup failures
- [x] Pass the integration check against the Module 7 report and Neon data
- [x] Run Uvicorn locally and check health, readiness, analytics, road-specific forecasts and model performance over HTTP

### HTTP interface

| GET route | Purpose |
|---|---|
| /health | Process health |
| /ready | Snapshot availability and record counts |
| /roads | Road geometry and held-out coverage |
| /roads/{road_id} | One road |
| /predictions | Historical replay forecasts with optional minutes filter |
| /predictions/{road_id} | Forecasts for one road |
| /analytics | Road coverage and speed-band counts |
| /models/performance | Validation or test metrics by model and horizon |

Swagger UI is at /docs and the OpenAPI schema is at /openapi.json. Start from the repository root with the virtual environment active.

```powershell
python -m backend.api.smoke
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000 --reload
```

### Verified replay snapshot

The server loaded the snapshot at 2026-12-23 04:36:27 UTC. It reads PostgreSQL once at startup. A ready response confirms snapshot availability. Restart the server after importing new replay data.

| Minutes ahead | Normal | Reduced | Slow |
|---|---:|---:|---:|
| 15 | 31 | 5 | 0 |
| 30 | 30 | 6 | 0 |
| 60 | 29 | 7 | 0 |

Road 4616197 returned forecasts of 54.74, 54.57 and 54.73 raw speed units from the 2026-11-11 23:00 source-local observation. All three were in the normal band. The 60-minute forecast correctly crosses midnight. Road 4456511 remains flagged without held-out test coverage. The analytics reflect historical examples whose observation times may differ across roads.

## Module 10 â€” Traffic polling and fallback

Module 9 was pushed in commit d79915c. The upgraded API uses the following local entry point.

```powershell
python -m uvicorn backend.api.current:app --host 127.0.0.1 --port 8001
```

- [x] Pass 74 automated tests and reproduce 108 historical forecasts across 36 roads
- [x] Verify two polling cycles five minutes apart and retries after 2, 4 and 8 seconds
- [x] Confirm that stale and unavailable responses skip database writes
- [x] Verify replay fallback on /traffic with 36 forecasts per horizon
- [x] Confirm traffic_ingest login and SELECT, INSERT and DELETE grants on the two live views
- [x] Confirm both views are updatable with CASCADED checks
- [x] Confirm 108 replay predictions and zero live observations or predictions in Neon
- [ ] Confirm source timezone, speed units and a fresh source for the modeled road segments
- [ ] Verify live inference with current data and check persisted rows independently in Neon
- [ ] Confirm expiry, retry safety and retention under repeated live writes

### Source assessment on 23 December 2026

The latest [DOT Traffic Speeds](https://data.cityofnewyork.us/resource/i4gi-tjb9.json) timestamp returned was 11 December 2026 at 13:13:17 on the source clock. The alternate DOT text feed returned HTTP 503 during a separate check. The [2026 E-ZPass readers dataset](https://data.cityofnewyork.us/resource/6a2s-2t65.json) returned a latest timestamp of 21 December 2026 at 23:59:27. None of the 36 model road IDs matched its sid field directly. Its schema reports median speed in feet per second and uses different aggregation intervals. No alternate feed was enabled.

The worker and API share a local runtime file. The worker must be running to refresh it. The API falls back to historical data when the file or observations expire. Keep the replay label visible and check the live field before calling data current. The 48-hour live cleanup runs only on subsequent successful writes.

## Deployment status

Neon hosts PostgreSQL. The API runs locally. The React frontend is implemented and locally verified. Public deployment, live ingestion, maps, advanced analytics and end-to-end verification remain pending under the INR 0 budget.

## Module 11 — React Frontend Dashboard

- [x] Implement React and TypeScript frontend.
- [x] Implement responsive dashboard and theme switching.
- [x] Integrate Module 10 FastAPI endpoints.
- [x] Implement forecast horizon selection.
- [x] Implement road search and filtering.
- [x] Implement forecast charts and saved roads.
- [x] Implement historical replay indicators.
- [x] Pass all 12 frontend automated tests.
- [x] Complete production build.
- [x] Verify full API integration.
- [x] Complete manual dashboard testing.

### Verified results

- Monitored roads: 36
- Total forecasts: 108
- Forecast horizons: 15, 30 and 60 minutes
- Frontend tests: 12 passed, 0 failed
- npm audit: 0 reported vulnerabilities
- Production JavaScript: 240.07 kB
- Gzipped JavaScript: 76.00 kB

Historical replay is working correctly.
Live traffic verification and physical speed units remain pending.

Next module: Module 12 - Interactive Geospatial Traffic Map.


