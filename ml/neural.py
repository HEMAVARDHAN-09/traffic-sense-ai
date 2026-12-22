"""Small CPU sequence models. Inputs (N,12,9), outputs (N,3) in z units."""
import numpy as np

KINDS = ("lstm", "gru", "tcn")
# Valid causal convolutions, indexed by their right edge. 12 -> 10 -> 6 -> 1.
LAYERS = ((1, 3), (2, 3), (5, 2))


def sigmoid(x):
    return .5 * (1 + np.tanh(.5 * x))


def join(*xs):
    return np.concatenate(xs, axis=-1)


class Model:
    def __init__(self, kind, roads, width=24, dtype=np.float32):
        if kind not in KINDS or roads < 1:
            raise ValueError("Unknown model or empty road vocabulary")
        self.kind, self.width = kind, width
        rng = np.random.default_rng(60)
        self.p = {}

        def weight(key, rows, cols, scale=None):
            sd = scale or (2 / (rows + cols)) ** .5
            self.p[key] = rng.normal(0, sd, (rows, cols)).astype(dtype)

        def linear(key, a, b, scale=None):
            weight(key, a, b, scale)
            self.p[key+'b'] = np.zeros(b, dtype)

        if kind == 'lstm':
            linear('gate', 9+width, 4*width)
            self.p['gateb'][width:2*width] = 1
        elif kind == 'gru':
            linear('gate', 9+width, 2*width)
            linear('candidate', 9+width, width)
        else:
            for i, (_, k) in enumerate(LAYERS):
                linear(str(i), k*(width if i else 9), width)
        weight('road', roads, 6, .1)
        linear('hidden', width+6+9, width)
        linear('out', width, 3, .02)

    def forward(self, x, ids):
        p, cache = self.p, []
        if x.shape[1:] != (12, 9) or ids.shape != (len(x),):
            raise ValueError("Expected 12 time steps, nine features and one road per window")
        if self.kind == 'tcn':
            h = x
            for i, (d, k) in enumerate(LAYERS):
                n = h.shape[1] - d*(k-1)
                patches = join(*(h[:, j*d:j*d+n] for j in range(k)))
                h = np.tanh(patches @ p[str(i)] + p[str(i)+'b'])
                cache.append((patches, h, d, k))
            h = h[:, -1]
        else:
            h = c = np.zeros((len(x), self.width), x.dtype)
            for xt in x.transpose(1, 0, 2):
                a = join(xt, h)
                gates = a @ p['gate'] + p['gateb']
                if self.kind == 'lstm':
                    i, f, o = np.split(sigmoid(gates[:, :3*self.width]), 3, axis=1)
                    g = np.tanh(gates[:, 3*self.width:])
                    old = c
                    c = f*c + i*g
                    t = np.tanh(c)
                    h = o*t
                    cache.append((a, i, f, o, g, old, t))
                else:
                    z, r = np.split(sigmoid(gates), 2, axis=1)
                    b = join(xt, r*h)
                    g = np.tanh(b @ p['candidate'] + p['candidateb'])
                    cache.append((a, b, z, r, g, h))
                    h = (1-z)*h + z*g
        u = join(h, p['road'][ids], x[:, -1])
        v = np.tanh(u @ p['hidden'] + p['hiddenb'])
        pred = x[:, -1, :1] + v @ p['out'] + p['outb']
        return pred, (cache, ids, u, v)

    def backward(self, saved, delta):
        cache, ids, u, v = saved
        grad = {k: np.zeros_like(w) for k, w in self.p.items()}

        def linear(key, a, dy):
            grad[key] += a.T @ dy
            grad[key+'b'] += dy.sum(axis=0)
            return dy @ self.p[key].T

        dv = linear('out', v, delta)
        du = linear('hidden', u, dv*(1-v*v))
        np.add.at(grad['road'], ids, du[:, self.width:self.width+6])
        dh = du[:, :self.width]
        if self.kind == 'tcn':
            dh = dh[:, None]
            for i in reversed(range(len(cache))):
                a, h, d, k = cache[i]
                da = linear(str(i), a.reshape(-1, a.shape[-1]),
                            (dh*(1-h*h)).reshape(-1, self.width)).reshape(a.shape)
                n = h.shape[1]
                dh = np.zeros((len(a), n+d*(k-1), a.shape[-1]//k), a.dtype)
                for j, part in enumerate(np.split(da, k, axis=-1)):
                    dh[:, j*d:j*d+n] += part
        elif self.kind == 'lstm':
            dc = 0
            for a, i, f, o, g, old, t in reversed(cache):
                dc = dc + dh*o*(1-t*t)
                dgates = join(dc*g*i*(1-i), dc*old*f*(1-f),
                              dh*t*o*(1-o), dc*i*(1-g*g))
                dh = linear('gate', a, dgates)[:, 9:]
                dc = dc*f
        else:
            for a, b, z, r, g, old in reversed(cache):
                drh = linear('candidate', b, dh*z*(1-g*g))[:, 9:]
                dgates = join(dh*(g-old)*z*(1-z), drh*old*r*(1-r))
                dh = dh*(1-z) + drh*r + linear('gate', a, dgates)[:, 9:]
        return grad


def update(model, state, x, ids, target):
    pred, saved = model.forward(x, ids)
    err = pred - target
    # Smooth L1 loss, beta 0.2 in standardized units.
    slope = np.clip(err/.2, -1, 1)
    loss = (err*slope - .1*slope**2).mean()
    grads = model.backward(saved, slope/err.size)
    norm = np.sqrt(sum(np.sum(g*g) for g in grads.values()))
    if not np.isfinite(norm + loss):
        raise ValueError("Non-finite loss or gradient")
    state['step'] += 1
    t = int(state['step'])
    for key, w in model.p.items():
        g = grads[key] / max(1., float(norm))
        m = state['m_'+key] = .9*state['m_'+key] + .1*g
        v = state['v_'+key] = .999*state['v_'+key] + .001*g*g
        w -= .003 * (m/(1-.9**t)) / (np.sqrt(v/(1-.999**t)) + 1e-8)
    return float(loss)
