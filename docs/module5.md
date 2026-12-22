# TrafficSense AI | Module 5
Requires Module 4 ready.json and the associated train and validation arrays.

    python -m pip install --timeout 120 --retries 10 -r requirements/baselines.txt
    python -m pip check
    python -m unittest discover -s tests -v
    python -m ml.run_baselines pilot
    python -m ml.run_baselines full

Run from the repository root. Each mode overwrites its own reports and local model files. The summary is published last. A failed run may leave partial files. Rerun the same mode before interpreting results.

## Protocol
Read training and validation only. The metadata includes test range boundaries, but the test observations stay sealed for final evaluation. Forecast the raw targets at +15, +30, +60 min. Module 4 uses provisional local clock labels. All models use the same validation origins, including overlapping windows. Scores weight each window equally. A road with zero validation windows is reported separately.

Persistence repeats the last input speed after reversing training normalization, including permitted carry-forward. Historical average uses observed training speeds for the same road, weekday and target five-minute slot. If missing, use the road's time-of-day average and then its training mean. Pilot training contains only Saturday, so Sunday uses fallback estimates.

Each road gets a multi-output forest. Use the last 12 standardized speeds, 12 fill flags and seven current calendar and rolling features. Maximum 4000 training windows sampled without replacement per road (seed 42 plus one-based catalog position). Use 32 trees, depth at most 10, minimum 5 observations per leaf, feature fraction 0.6 and one worker. This CPU budget is an initial baseline choice.

## Outputs
reports/evaluation/module5/<mode>/ contains validation.csv, by_road.csv, mae.png and summary.json. MAE and RMSE use dataset units. WAPE is 100 times total absolute error divided by total absolute target. R2 compares squared error to deviation from the mean. Undefined scores are blank. Average MAE weights horizons equally. Batch timing measures prediction and feature extraction from ready batches, excluding disk, preprocessing, training and API overhead. Timings vary by machine.

artifacts/models/module5/<mode>/ stores one compressed joblib bundle per road. Keep these local. Use only locally trained bundles with matching library versions. Do not interpret the two-road pilot as final performance. Compare the neural models against validation.csv under the same evaluation protocol in Modules 6 and 7.
