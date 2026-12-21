# NYC DOT source check

Run from the repository root with Python 3.11 and requirements/base.txt installed.

    python -m unittest discover -s tests -p test_nyc_dot.py -v
    python -m data_pipeline.validate_dataset --limit 1000

Source: City of New York Department of Transportation, https://data.cityofnewyork.us/d/i4gi-tjb9 .
See metadata_trafficspeeds.pdf attached there. Status is informational. Positive travel time is a project quality rule. Road points require two distinct coordinate pairs inside a broad NYC-region box. Incomplete geometry fails this check even if the speed itself is usable. Flags can overlap. Raw data stays in data/raw and should not be committed.

Times without offsets use America/New_York provisionally. Reject ambiguous DST times. No speed unit conversion. A 15-minute cutoff is our diagnostic, not a provider guarantee. A sample does not establish historical continuity, cadence or live availability. Compare independent runs before deciding. Exit 1 means request or processing error, 2 means no candidate records, 0 means candidates exist, even if stale.

## Initial sample from development environment (not a live feed guarantee)

```json
{
  "source": "https://data.cityofnewyork.us/resource/i4gi-tjb9.json",
  "checked_utc": "2026-12-21T10:24:23.114412+00:00",
  "rows_received": 1000,
  "status_counts": {
    "-101": 317,
    "0": 683
  },
  "review_flags_nonexclusive": {
    "invalid_travel_time": 312,
    "invalid_geometry": 368
  },
  "candidate_rows": 424,
  "candidate_roads": 53,
  "zero_speed_candidates": 0,
  "raw_speed_range": [
    2.48,
    65.86
  ],
  "newest_candidate_utc": "2026-12-11T18:13:17+00:00",
  "estimated_age_minutes": 13931.1,
  "roads_within_15_minutes": 0,
  "assumptions": "Naive times treated as America/New_York. Positive travel time required. Status informational. Speed units unverified. Sample only."
}
```
