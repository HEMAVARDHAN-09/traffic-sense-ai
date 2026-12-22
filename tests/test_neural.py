"""Numerical fixtures for gradient and recovery checks only."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from ml.neural import Model, KINDS
from ml.train_deep import fit, windows, open_model


class NeuralTests(unittest.TestCase):
    def test_gradients(self):
        rng = np.random.default_rng(19)
        x = rng.normal(size=(3, 12, 9))
        ids = np.array([0, 1, 1])
        delta = rng.normal(size=(3, 3))
        for kind in KINDS:
            model = Model(kind, 2, width=4, dtype=np.float64)
            pred, cache = model.forward(x, ids)
            self.assertEqual(pred.shape, (3, 3))
            grad = model.backward(cache, delta)
            for name, w in model.p.items():
                with self.subTest(kind=kind, parameter=name):
                    direction = rng.normal(size=w.shape)
                    original = w.copy()
                    eps = 1e-6
                    w[:] = original + eps*direction
                    plus = model.forward(x, ids)[0]
                    w[:] = original - eps*direction
                    minus = model.forward(x, ids)[0]
                    w[:] = original
                    slope = ((plus-minus)*delta).sum()/(2*eps)
                    self.assertAlmostEqual(slope, (direction*grad[name]).sum(), places=7)

    def test_resume_and_reload(self):
        rng = np.random.default_rng(20)
        data = (rng.normal(size=(24, 12, 9)).astype('f'), np.arange(24)%2,
                rng.normal(size=(24, 3)).astype('f'))
        for kind in KINDS:
            meta = dict(kind=kind, roads=['1','2'], scaler=dict(mean=0., std=1.))
            with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
                fit(meta, data, data, Path(a), 1)
                resumed = fit(meta, data, data, Path(a), 3)
                fresh = fit(meta, data, data, Path(b), 3)
                np.testing.assert_array_equal(resumed[0], fresh[0])
                self.assertEqual(resumed[1:3], fresh[1:3])
                _, cfg = open_model(Path(a)/f'{kind}.npz')
                self.assertEqual(cfg['best_epoch'], resumed[2])
                with self.assertRaises(ValueError):
                    fit(dict(meta, roads=['2','1']), data, data, Path(a), 3)

    def test_forbid_test_split(self):
        with self.assertRaises(ValueError):
            windows(None, None, 'test', None)

    def test_wrong_shape(self):
        with self.assertRaises(ValueError):
            Model('gru', 1).forward(np.zeros((1, 11, 9)), np.array([0]))
