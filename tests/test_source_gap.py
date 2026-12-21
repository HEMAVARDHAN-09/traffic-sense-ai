import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from data_pipeline import download_history as h
from data_pipeline.history_source import daily


class GapTests(unittest.TestCase):
    @patch("data_pipeline.history_source.request")
    def test_city_has_rows(self, api):
        api.side_effect = [[{"n": "0"}], [{"city_rows": "99"}]]
        with self.assertRaises(ValueError):
            daily(h.START, ["1"])

    @patch("data_pipeline.history_source.request")
    def test_failed_check(self, api):
        api.side_effect = [[{"n": "0"}], TimeoutError()]
        with self.assertRaises(TimeoutError):
            daily(h.START, ["1"])

    @patch("data_pipeline.history_source.request")
    def test_gap_and_backfill(self, api):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            h.save(root / "roads.json", [{"link_id": "1"}, {"link_id": "2"}])
            row = dict(row_id="r", link_id="1", speed="5", travel_time="7")
            api.side_effect = [[{"n": "0"}], [{"city_rows": "0"}],
                               [{"n": "1"}], [dict(row, data_as_of="2026-08-02T12:00:00")],
                               [{"n": "1"}], [dict(row, data_as_of="2026-08-01T12:00:00")]]
            first = h.run("pilot", root=root)
            self.assertEqual(first["source_gap_dates"], ["2026-08-01"])
            self.assertEqual(first["rows"], 1)
            self.assertEqual(h.run("pilot", True, root), first)
            self.assertEqual(api.call_count, 4)
            self.assertEqual(h.run("pilot", root=root)["days_with_data"], 2)
            self.assertEqual(api.call_count, 6)
