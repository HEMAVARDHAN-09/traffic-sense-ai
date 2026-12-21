import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from data_pipeline import download_history as h
from data_pipeline.history_source import daily


def example(day, road="1", index=0):
    stamp = h.datetime.combine(day, h.datetime.min.time()) + h.timedelta(minutes=index*5)
    return dict(row_id=f"{road}-{index}", link_id=road, data_as_of=stamp.isoformat(),
                speed="12", travel_time="9", status="0", link_points="40.5,-74 40.6,-74")


class HistoryTests(unittest.TestCase):
    def test_selection(self):
        rows = [example(h.START, index=i) for i in range(231)]
        self.assertFalse(h.rank(rows[:-1] + [rows[0]]))
        self.assertEqual(h.rank(rows)[0]["valid_slots"], 231)

    def test_repeated_times(self):
        row = example(h.START)
        result = h.summarize([row, dict(row, row_id="b")], h.START, ["1"])
        self.assertEqual(result["repeated_keys"], 1)
        self.assertEqual(result["usable_slots"]["1"], 1)

    @patch("data_pipeline.history_source.request")
    def test_incomplete_page(self, request):
        request.side_effect = [[{"n": "2"}], [example(h.START)]]
        with self.assertRaises(ValueError):
            daily(h.START)

    @patch("data_pipeline.history_source.request")
    def test_page_overlap(self, request):
        request.side_effect = [[{"n":"2"}], [example(h.START)], [example(h.START)]]
        with self.assertRaises(ValueError):
            daily(h.START, ["1"], 1)

    @patch("data_pipeline.download_history.daily")
    def test_resume_and_repair(self, fetch):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            h.save(root / "roads.json", [{"link_id":"1"}, {"link_id":"2"}])
            first = [example(h.START)]
            second = [example(h.START+h.timedelta(days=1))]
            fetch.side_effect = [first, TimeoutError(), second, first]
            with self.assertRaises(TimeoutError):
                h.run("pilot", root=root)
            self.assertEqual(h.run("pilot", root=root)["rows"], 2)
            self.assertEqual(fetch.call_count, 3)
            (root/"pilot"/"2026-08-01.parquet").write_bytes(b"broken")
            with self.assertRaises(ValueError):
                h.run("pilot", True, root)
            h.run("pilot", root=root)
            h.run("pilot", True, root)
            self.assertEqual(fetch.call_count, 4)
