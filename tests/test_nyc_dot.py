"""Offline unit tests. Synthetic inputs only, never used for traffic reports."""
import unittest
from datetime import datetime, timezone
from data_pipeline.validate_dataset import inspect_rows
from data_pipeline.sources.nyc_dot import fetch


class Checks(unittest.TestCase):
    now = datetime(2025, 1, 1, 15, 10, tzinfo=timezone.utc)
    row = dict(travel_time="10", link_id="unit", speed="0", status="0",
               data_as_of="2025-01-01T10:00:00", link_points="40.6,-74 40.7,-74")

    def sample(self, **changes):
        return inspect_rows([{**self.row, **changes}], self.now)

    def test_time_and_zero(self):
        report = self.sample()
        self.assertEqual(report["estimated_age_minutes"], 10)
        self.assertEqual(report["zero_speed_candidates"], 1)

    def test_duplicate(self):
        self.assertEqual(inspect_rows([self.row]*2, self.now)["candidate_rows"], 1)

    def test_bad_speed(self):
        for speed in ("NaN", "-2", None, "inf"):
            self.assertEqual(self.sample(speed=speed)["candidate_rows"], 0)

    def test_truncated(self):
        self.assertEqual(self.sample(link_points="40.6,-74 40.7")["candidate_rows"], 0)

    def test_travel_time(self):
        self.assertEqual(self.sample(travel_time="0")["candidate_rows"], 0)

    def test_bad_time(self):
        for stamp in ("bad", "2025-01-02", "2024-11-03T01:30:00"):
            self.assertEqual(self.sample(data_as_of=stamp)["candidate_rows"], 0)

    def test_stale(self):
        self.assertEqual(self.sample(data_as_of="2024-12-31")["roads_within_15_minutes"], 0)

    def test_limit(self):
        with self.assertRaises(ValueError):
            fetch(0)
