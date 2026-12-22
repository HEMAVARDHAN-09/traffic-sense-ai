"""Load a trusted local Module 7 export once and score one road at a time."""
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn

from .baselines import forest_inputs
from .train_deep import open_model, predict

MODELS = ('Random forest', 'lstm', 'gru', 'tcn')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def blend(predictions, weights):
    if (not weights or not set(weights).issubset(MODELS)
            or any(w <= 0 for w in weights.values())
            or not np.isclose(sum(weights.values()), 1)):
        raise ValueError("Invalid blend")
    return sum(predictions[k]*w for k, w in weights.items())


def bands(speed, reference):
    """Experimental relative speed labels, not verified traffic classifications."""
    if reference <= 0 or not np.isfinite(reference) or not np.isfinite(speed).all():
        raise ValueError('Invalid speed reference or prediction')
    return np.where(speed < .5*reference, 'slow',
                    np.where(speed < .8*reference, 'reduced', 'normal'))


class Forecast:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.meta = json.loads((self.folder/'manifest.json').read_bytes())
        if self.meta['sklearn'] != sklearn.__version__:
            raise ValueError('Use the same scikit-learn version as training')
        for filename, expected in self.meta['files'].items():
            if sha(self.folder/filename) != expected:
                raise ValueError(f'Export changed: {filename}')
        self.nets = {k: open_model(self.folder/f'{k}.npz')
                     for k in self.meta['weights'] if k in MODELS[1:]}
        self.forests = {}

    def predict(self, road, x):
        road = str(road)
        i = self.meta['roads'].index(road)
        x = np.asarray(x, dtype=np.float32)
        if x.ndim != 3 or x.shape[1:] != (12, 9) or not len(x) or not np.isfinite(x).all():
            raise ValueError('Expected finite input (N,12,9)')
        preds = {k: predict(net, cfg, x, np.full(len(x), i))
                 for k, (net, cfg) in self.nets.items()}
        if MODELS[0] in self.meta['weights']:
            if road not in self.forests:
                self.forests[road] = joblib.load(self.folder/f'{road}.joblib')['forest']
            preds[MODELS[0]] = self.forests[road].predict(forest_inputs(x))
        return blend(preds, self.meta['weights'])

    def classify(self, road, speeds):
        return bands(np.asarray(speeds), self.meta['reference'][str(road)])
