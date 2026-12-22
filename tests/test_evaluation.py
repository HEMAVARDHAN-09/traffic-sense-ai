import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import sklearn
from ml.evaluate import run, search
from ml.forecast_bundle import Forecast, MODELS, bands, blend, sha


class EvaluationTests(unittest.TestCase):
    def test_grid(self):
        preds = {k: np.full((3, 3), v) for k, v in zip(MODELS, [0, 1, 10, 20])}
        weights, grid = search(np.full((3, 3), .25), preds)
        self.assertEqual(len(grid), 35)
        self.assertEqual(weights, {'Random forest': .75, 'lstm': .25})

    def test_tie_prefers_single(self):
        y = np.ones((3, 3))
        weights, _ = search(y, {k: y for k in MODELS})
        self.assertEqual(len(weights), 1)

    def test_bad_weights(self):
        for weights in [{}, {'gru': -1, 'tcn': 2}, {'lstm': .9}]:
            with self.assertRaises(ValueError):
                blend({}, weights)

    def test_reference(self):
        self.assertEqual(bands(np.array([4, 5, 8]), 10).tolist(),
                         ['slow', 'reduced', 'normal'])
        with self.assertRaises(ValueError):
            bands(np.ones(1), 0)

    def test_tampered_export(self):
        with TemporaryDirectory() as d:
            p = Path(d)/'gru.npz'
            p.write_bytes(b'original')
            meta = dict(files={p.name: sha(p)}, sklearn=sklearn.__version__)
            (Path(d)/'manifest.json').write_text(json.dumps(meta))
            p.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Export changed'):
                Forecast(d)

    def test_repeat_blocked(self):
        with TemporaryDirectory() as d:
            marker = Path(d)/'reports/evaluation/module7/full/test/summary.json'
            marker.parent.mkdir(parents=True)
            marker.touch()
            for stage in ['select', 'test']:
                with self.assertRaisesRegex(ValueError, 'already evaluated'):
                    run('full', stage, Path(d))
