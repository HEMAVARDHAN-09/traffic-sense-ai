# Module 6 — shared neural speed forecasting

Run from the project root in the active Python 3.11 environment after Modules 4 and 5.

```powershell
python -m pip install -r requirements/deep.txt
python -m pip check
python -m unittest discover -s tests -v
python -m ml.train_deep pilot --epochs 2
python -m ml.train_deep pilot
Get-Content reports/evaluation/module6/pilot/summary.json
```

The second run resumes to a total of up to 12 epochs. Check 478 sampled training windows, 242 validation windows, three best epochs and nine neural validation rows. Pilot results only check the pipeline.

## Full run after pilot verification

```powershell
python -m ml.train_deep full
Get-Content reports/evaluation/module6/full/summary.json
Import-Csv reports/evaluation/module6/full/validation.csv | Format-Table -AutoSize
Get-ChildItem artifacts/models/module6/full
git status --short
```

Expect 36 roads, 144000 sampled training windows and 171484 validation windows for the current dataset. Compare mean absolute error across horizons with the Module 5 results for the same manifest. Lower is better. The comparison includes baselines if their matching summary is present. No test arrays are read. Do not use validation metrics as final test results.

## Design

Each architecture shares weights across roads. A 24-unit LSTM, 24-unit GRU or 3-layer temporal convolutional network summarizes the previous 12 five-minute feature rows. The convolution layers use valid windows with dilations 1, 2 and 5 and kernels 3, 3 and 2. Their last output covers exactly 12 rows. A dense tanh layer combines the summary, six learned road features and the latest nine inputs. The output corrects persistence at 15, 30 and 60 minutes. These are continuous speed predictions in source units. Congestion thresholds and physical units remain unverified.

NumPy implements backpropagation, Adam, global gradient clipping at 1 and smooth L1 loss on standardized speeds. Training uses the Module 5 random forest sample per road, up to 4000 windows, shuffled each epoch in batches of 512. Early stopping uses three consecutive epochs without improvement on pooled validation MAE. The best weights are reloaded and rescored. Timing measures batched model prediction only.

## Artifacts and recovery

Under artifacts/models/module6/MODE, each architecture has a best .npz and an epoch checkpoint .resume.npz. Rerun the same command after interruption. Epochs count total epochs, including restored ones. A changed input fingerprint blocks resume. For an intentional fresh run, move the mode's model and report folders aside first. Never run two trainers for the same mode concurrently.

Use ml.train_deep.open_model(path) to return model and metadata, then predict(model, metadata, x, ids) for a nonempty batch of shape (N,12,9) in Module 4 feature order. Integer ids are zero-based positions in metadata['roads']. Reject unknown road identifiers before looking up indices.

Reports in reports/evaluation/module6/MODE include history.csv, learning.png, validation.csv, by_road.csv and summary.json. Check the process exit code and summary before using the outputs. Keep generated weights and checkpoints local. Record full findings in PROJECT_STATUS.md after verification.
