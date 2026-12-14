"""Small numpy LSTM for stopping (no deep-learning framework is installed; none is added).

One LSTM layer (input, forget, cell, output gates) -> linear readout -> sigmoid, read at EVERY step.
The output at step t depends only on inputs 1..t (causal), so one pass over a whole run gives every
decision's prediction from its own prefix; memory (h, c) starts at zero for every sequence (one run =
one sequence; runs are never concatenated). Exact gradients by backpropagation through time; fitted with
scipy L-BFGS-B like the 1x16 MLP (sklearn's MLP uses the same optimiser and the same L2 convention).
"""
import numpy as np
from scipy.optimize import minimize


def sig(z): return 0.5 * (1.0 + np.tanh(0.5 * z))          # numerically stable logistic


class Shapes:
    def __init__(self, d, H):
        self.d, self.H = d, H
        self.parts = [('Wx', (d, 4 * H)), ('Wh', (H, 4 * H)), ('b', (4 * H,)), ('v', (H,)), ('c', (1,))]
        self.size = sum(int(np.prod(s)) for _, s in self.parts)

    def unpack(self, th):
        out, i = {}, 0
        for n, s in self.parts:
            k = int(np.prod(s)); out[n] = th[i:i + k].reshape(s); i += k
        return out

    def pack(self, p): return np.concatenate([p[n].ravel() for n, _ in self.parts])


def init(d, H, seed, forget_bias=1.0):
    """Glorot-uniform input, recurrent and readout weights; zero biases except the forget gate."""
    S = Shapes(d, H); rng = np.random.default_rng(seed)
    def glorot(fi, fo, shape): a = np.sqrt(6.0 / (fi + fo)); return rng.uniform(-a, a, shape)
    Wx = np.hstack([glorot(d, H, (d, H)) for _ in range(4)]); Wh = np.hstack([glorot(H, H, (H, H)) for _ in range(4)])
    b = np.zeros(4 * H); b[H:2 * H] = forget_bias
    v = glorot(H, 1, (H,)); c = np.zeros(1)
    return S, S.pack({'Wx': Wx, 'Wh': Wh, 'b': b, 'v': v, 'c': c})


def forward(S, th, X, keep=False):
    """X: (B, T, d) right-padded. Returns probabilities (B, T) and, if keep, the cache for backprop."""
    p = S.unpack(th); B, T, _ = X.shape; H = S.H
    h = np.zeros((B, H)); c = np.zeros((B, H)); P = np.empty((B, T)); cache = []
    for t in range(T):
        z = X[:, t] @ p['Wx'] + h @ p['Wh'] + p['b']
        i, f, g, o = sig(z[:, :H]), sig(z[:, H:2 * H]), np.tanh(z[:, 2 * H:3 * H]), sig(z[:, 3 * H:])
        c_new = f * c + i * g; tc = np.tanh(c_new); h_new = o * tc
        P[:, t] = sig(h_new @ p['v'] + p['c'][0])
        if keep: cache.append((h, c, i, f, g, o, tc, h_new))
        h, c = h_new, c_new
    return (P, cache) if keep else P


def loss_grad(th, S, X, Y, Wt, alpha):
    """Weighted mean log loss over steps with weight > 0, plus 0.5*alpha*||weights||^2 / sum(weights)
    (biases not penalised): the sklearn MLPClassifier convention with sample_weight."""
    p = S.unpack(th); P, cache = forward(S, th, X, keep=True); H = S.H; sw = Wt.sum()
    Pc = np.clip(P, 1e-12, 1 - 1e-12)
    L = -np.sum(Wt * (Y * np.log(Pc) + (1 - Y) * np.log(1 - Pc))) / sw
    L += 0.5 * alpha * (np.sum(p['Wx'] ** 2) + np.sum(p['Wh'] ** 2) + np.sum(p['v'] ** 2)) / sw
    G = {n: np.zeros_like(p[n]) for n, _ in S.parts}
    dlog = Wt * (P - Y) / sw                                   # d loss / d logit
    B, T, _ = X.shape; dh_next = np.zeros((B, H)); dc_next = np.zeros((B, H))
    for t in range(T - 1, -1, -1):
        h_prev, c_prev, i, f, g, o, tc, h_t = cache[t]
        G['v'] += h_t.T @ dlog[:, t]; G['c'][0] += dlog[:, t].sum()
        dh = dlog[:, t][:, None] * p['v'][None, :] + dh_next
        do = dh * tc; dc = dh * o * (1 - tc ** 2) + dc_next
        di, dg, df = dc * g, dc * i, dc * c_prev
        dz = np.hstack([di * i * (1 - i), df * f * (1 - f), dg * (1 - g ** 2), do * o * (1 - o)])
        G['Wx'] += X[:, t].T @ dz; G['Wh'] += h_prev.T @ dz; G['b'] += dz.sum(0)
        dh_next = dz @ p['Wh'].T; dc_next = dc * f
    G['Wx'] += alpha * p['Wx'] / sw; G['Wh'] += alpha * p['Wh'] / sw; G['v'] += alpha * p['v'] / sw
    return L, S.pack(G)


def fit(X, Y, Wt, H, seed, alpha, maxiter, maxfun, gtol):
    S, th0 = init(X.shape[2], H, seed)
    r = minimize(loss_grad, th0, args=(S, X, Y, Wt, alpha), jac=True, method='L-BFGS-B',
                 options={'maxiter': maxiter, 'maxfun': maxfun, 'gtol': gtol})
    return S, r.x, {'n_iter': int(r.nit), 'n_fun': int(r.nfev), 'converged': bool(r.success), 'message': str(r.message), 'final_loss': float(r.fun)}


def gradient_check(seed=0, d=5, H=3, B=4, T=6, alpha=0.7):
    """Max relative difference between backprop and central finite differences on random data."""
    rng = np.random.default_rng(seed); S, th = init(d, H, seed)
    th = th + rng.normal(0, 0.3, th.shape)
    X = rng.normal(size=(B, T, d)); Y = rng.integers(0, 2, (B, 1)) * np.ones((1, T))
    Wt = rng.uniform(0.1, 1, (B, T)); Wt[0, 4:] = 0; Wt[2, 2:] = 0       # padding rows/steps
    _, g = loss_grad(th, S, X, Y, Wt, alpha); num = np.zeros_like(th); e = 1e-6
    for k in range(len(th)):
        a = th.copy(); a[k] += e; b = th.copy(); b[k] -= e
        num[k] = (loss_grad(a, S, X, Y, Wt, alpha)[0] - loss_grad(b, S, X, Y, Wt, alpha)[0]) / (2 * e)
    return float(np.max(np.abs(g - num)) / max(1e-12, np.max(np.abs(num))))
