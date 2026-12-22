# Module 7 — Forecast selection and evaluation

Use the project's activated Python 3.11 environment in VS Code. This module uses requirements/deep.txt without additional dependencies. Use only your own locally trained joblib files because loading untrusted files can execute code.

## Pilot and model selection

Run each command separately. Stop if a command fails.

```powershell
python -m pip check
python -m unittest discover -s tests -v
python -m ml.evaluate pilot select
python -m ml.evaluate pilot test
python -m ml.evaluate full select
Get-Content reports/evaluation/module7/full/validation/summary.json
Import-Csv reports/evaluation/module7/full/validation/gaps.csv | Format-Table
Import-Csv reports/evaluation/module7/full/validation/grid.csv | Select-Object -First 5 | Format-Table
```

Pilot uses its own two-road splits. Full selection should reproduce six earlier scores on 171,484 validation windows across 36 roads. Check the summary and training gaps before final testing. A positive gap means validation MAE exceeds sampled training MAE. Traffic changes across time can also cause this. Review Module 6 learning curves alongside these gaps.

Selection tunes a shared set of nonnegative weights in 25 percentage point increments for random forest, LSTM, GRU and TCN. The 35 candidates include each single model. Historical average and persistence are reference baselines. No neural retraining is required. The objective is mean absolute error in source units pooled over all windows and three horizons, breaking exact ties in favor of fewer members. High-coverage roads contribute more windows.

## Frozen evaluation

Only after reviewing the full selection, execute once.

```powershell
python -m ml.evaluate full test --confirm-heldout
Get-Content reports/evaluation/module7/full/test/summary.json
Import-Csv reports/evaluation/module7/full/test/metrics.csv | Format-Table
```

Expect 183,841 test windows for this dataset. Report the frozen Selected row even if a comparator wins on test. Do not tune on the test results. A completed test summary blocks further scoring and selection. Keep the local files intact. This is a local workflow guard, not an immutable audit log.

## Outputs and interpretation

Reports are under reports/evaluation/module7/MODE/SPLIT. Validation also includes grid.csv and gaps.csv. Both splits include pooled metrics.csv, by_road.csv, proxy.csv, summary.json, forecast.png for the first road's first 288 available windows and errors.png for all selected-model residuals. The validation summary locks the model and source fingerprints. Preserve it with the export.

The relative speed bands are experimental. Each road's reference is its 85th percentile observed training speed excluding filled samples. Ratios below 0.50 are slow, 0.50 to below 0.80 are reduced and 0.80 or higher are normal. Proxy agreement compares bands derived from observed and predicted speed. It does not measure accuracy against independent congestion labels. Physical speed units and live source compatibility remain unverified.

The export under artifacts/models/module7/MODE contains the manifest and selected weights only. Keep model binaries local. Use ml.forecast_bundle.Forecast(folder) and call predict(road, x) with a nonempty batch shaped (N,12,9) from Module 4 in manifest order. The returned columns are raw speed at 15, 30 and 60 minutes. Pass those results to classify(road, speeds) for relative bands. Use the training environment and matching scikit-learn version.

## Git after verification

Review git status. Exclude pilot reports and model binaries. Record the verified results in PROJECT_STATUS.md, then stage only the intended source, documentation and full reports.

```powershell
git add ml/evaluate.py ml/forecast_bundle.py tests/test_evaluation.py docs/module7.md
git add reports/evaluation/module7/full PROJECT_STATUS.md
git diff --cached --stat
git diff --cached --check
```
