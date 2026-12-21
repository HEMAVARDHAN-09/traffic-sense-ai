"""Offline regression tests only. These series never enter dataset outputs."""
import unittest
import numpy as np
import pandas as pd
from traffic_core.features import windows, fit, batch, eligible, features
from data_pipeline.prepare_dataset import clean


class PipelineTests(unittest.TestCase):
    def setUp(self):
        times = pd.date_range("2026-08-01", periods=100, freq="5min")
        self.s = pd.Series(np.arange(100, dtype=float), index=times)
        self.blocked = np.zeros(100, dtype=bool)
        self.scale = fit(self.s.to_frame())

    def compute(self):
        return windows(self.s, self.scale, self.blocked)

    def test_shapes_and_horizons(self):
        a = self.compute()
        x,y = batch(a, slice(None))
        self.assertEqual(x.shape, (77,12,9))
        np.testing.assert_array_equal(y[0], [14,17,23])
        self.assertEqual(y[-1,-1],99)

    def test_missing_target(self):
        self.s.iloc[14] = np.nan
        self.assertNotIn(11, self.compute()["origins"])

    def test_long_gap(self):
        self.s.iloc[40:45] = np.nan
        o = self.compute()["origins"]
        self.assertFalse(((o-11 <= 44) & (o+12 >= 41)).any())

    def test_blocked(self):
        self.blocked[50] = True
        o = self.compute()["origins"]
        self.assertFalse(((o-11 <= 50) & (o+12 >= 50)).any())

    def test_future_cannot_change_past(self):
        before = features(self.s, self.scale, self.blocked)
        self.s.iloc[50:] = 9999
        after = features(self.s, self.scale, self.blocked)
        np.testing.assert_array_equal(before[:50], after[:50])

    def test_no_future_selection_or_scaling(self):
        frame = pd.DataFrame({"good": self.s, "bad": self.s.copy()})
        frame.loc[frame.index[:10], "bad"] = np.nan
        train = frame.iloc[:70]
        self.assertEqual(eligible(train), ["good"])
        self.assertEqual(fit(train[["good"]])["mean"],34.5)

    def test_bucket_closure(self):
        df = pd.DataFrame(dict(data_as_of=["2026-08-01T10:04:59"]*3,
                               speed=["0","12","inf"], travel_time=["3","0","1"]))
        out = clean(df)
        self.assertEqual(len(out),1)
        self.assertEqual(str(out.end.iloc[0]),"2026-08-01 10:05:00")

    def test_discontinuous_index(self):
        with self.assertRaises(ValueError):
            windows(self.s.drop(self.s.index[4]), self.scale, self.blocked[:-1])
