"""Tekla yuzeylerini (delikli/girintili olabilir) ucgenlere boler."""
from __future__ import annotations

import numpy as np


def _alan(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _capraz(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _icinde(p, a, b, c):
    return _capraz(a, b, p) >= -1e-9 and _capraz(b, c, p) >= -1e-9 and _capraz(c, a, p) >= -1e-9


def _kesisir(a, b, c, d):
    return _capraz(a, b, c) * _capraz(a, b, d) < 0 and _capraz(c, d, a) * _capraz(c, d, b) < 0


def _kopru(dis, ic, P):
    """Deligi dis halkaya bir cift kenarla baglar."""
    kenar = [(h[i], h[(i + 1) % len(h)]) for h in (dis, ic) for i in range(len(h))]
    adaylar = sorted(((P[a][0] - P[b][0]) ** 2 + (P[a][1] - P[b][1]) ** 2, i, j) for i, a in enumerate(dis) for j, b in enumerate(ic))
    for _, i, j in adaylar:
        a, b = dis[i], ic[j]
        if not any(_kesisir(P[a], P[b], P[u], P[v]) for u, v in kenar if a not in (u, v) and b not in (u, v)):
            break
    else:
        _, i, j = adaylar[0]
    return dis[: i + 1] + ic[j:] + ic[: j + 1] + dis[i:]


def yuz(halkalar):
    """halkalar: [dis, delik, ...] (n,3). Donus: (noktalar, ucgen dizinleri)"""
    X = np.vstack([np.asarray(h, float) for h in halkalar])
    d = np.asarray(halkalar[0], float)
    n = np.cross(d - d[0], np.roll(d, -1, 0) - d[0]).sum(0)
    if np.linalg.norm(n) < 1e-9:
        return X, []
    k = int(np.argmax(np.abs(n)))
    P2 = X[:, [i for i in range(3) if i != k]]
    diz, bas = [], 0
    for q, h in enumerate(halkalar):
        s = list(range(bas, bas + len(h)))
        bas += len(h)
        if (_alan(P2[s]) > 0) != (q == 0):
            s.reverse()
        diz.append(s)
    P = P2.tolist()
    hal = diz[0]
    if len(diz) == 1 and all(_capraz(P[hal[i - 1]], P[hal[i]], P[hal[(i + 1) % len(hal)]]) >= -1e-6 for i in range(len(hal))):
        return X, [(hal[0], hal[i], hal[i + 1]) for i in range(1, len(hal) - 1)]
    for ic in sorted(diz[1:], key=lambda s: -max(P[i][0] for i in s)):
        hal = _kopru(hal, ic, P)
    t, hal = [], list(hal)
    while len(hal) > 3:
        for i in range(len(hal)):
            a, b, c = hal[i - 1], hal[i], hal[(i + 1) % len(hal)]
            if _capraz(P[a], P[b], P[c]) <= 1e-9:
                continue
            if any(_icinde(P[q], P[a], P[b], P[c]) for q in hal if P[q] not in (P[a], P[b], P[c])):
                continue
            t.append((a, b, c))
            del hal[i]
            break
        else:
            i = min(range(len(hal)), key=lambda i: abs(_capraz(P[hal[i - 1]], P[hal[i]], P[hal[(i + 1) % len(hal)]])))
            if abs(_capraz(P[hal[i - 1]], P[hal[i]], P[hal[(i + 1) % len(hal)]])) > 1e-6:
                t.append((hal[i - 1], hal[i], hal[(i + 1) % len(hal)]))
            del hal[i]
    t.append(tuple(hal))
    return X, t


def kati(ham, kimlikler):
    """Tum parcalar icin: kose (n,3) float32, normal, parca sirasi. Her 3 kose bir ucgen."""
    V, N, S = [], [], []
    for s, i in enumerate(kimlikler):
        for f in ham.parts[i]["f"]:
            X, t = yuz(f)
            if t:
                q = X[np.array(t).ravel()]
                V.append(q)
                S.append(np.full(len(q), s, np.int32))
    if not V:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.float32), np.zeros(0, np.int32)
    V = np.vstack(V)
    q = V.reshape(-1, 3, 3)
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return V.astype(np.float32), np.repeat(n, 3, 0).astype(np.float32), np.concatenate(S)
