import tempfile
import unittest
from pathlib import Path
import joblib
import numpy as np
from ml.baselines import (MINUTE, metrics, historical, history_table, persistence,
                          slot, forest_inputs, fit_forest)

class BaselineTests(unittest.TestCase):
    def test_units(self):
        x = np.zeros((1,12,9))
        x[0,-1,0] = -2
        np.testing.assert_allclose(persistence(x,dict(mean=10,std=3)),[[4,4,4]])

    def test_rollover(self):
        t = np.array([np.datetime64("2026-08-02T23:55:00","ns").astype("int64")])
        np.testing.assert_array_equal(historical(t,np.arange(2016)),[[2,5,11]])

    def test_omit_filled_and_fallback(self):
        t = np.array([0,5,10])*MINUTE
        d = dict(features=np.array([[4,0],[100,1],[6,0]]),local_time_ns=t)
        table = history_table(d,dict(mean=0,std=1))
        self.assertEqual(table[slot(t[1])],5)
        self.assertEqual(table[slot(t[0]+1440*MINUTE)],4)

    def test_metrics(self):
        m = metrics([1,3],[2,2])
        self.assertEqual(m,dict(mae=1,rmse=1,wape_pct=50,r2=0))

    def test_zero_denominator(self):
        m = metrics([0,0],[1,2])
        self.assertIsNone(m["wape_pct"])
        self.assertIsNone(m["r2"])

    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            metrics([3],[np.nan])

    def test_reload(self):
        rng = np.random.default_rng(42)
        x = rng.normal(size=(64,12,9))
        y = rng.normal(size=(64,3))
        model = fit_forest(x,y)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"model.joblib"
            joblib.dump(model,path)
            pred = joblib.load(path).predict(forest_inputs(x))
            self.assertEqual(pred.shape,(64,3))
            np.testing.assert_allclose(pred,model.predict(forest_inputs(x)))
