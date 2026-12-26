"""Ruzgar dis basinc katsayilari, bolge bolge (TS EN 1991-1-4 Sekil 7.5-7.8): kenar ve kose seritleri cubuk boyunca adim adim bulunur."""
from __future__ import annotations

import numpy as np

from ..codes import tr

ORNEK = 12                                                   # etki genisligi boyunca nokta sayisi


def _noktalar(M, b):
    """Etki alanindaki ornek noktalar (serit, ORNEK, 3), normaller, cubuk basina yuklenen alan m2."""
    if getattr(b, "_nokta", None) is None:
        P, N, A, yer = [], [], [], []
        u = (np.arange(ORNEK) + 0.5) / ORNEK
        for i, L in b.pay.items():
            c = M.cubuklar[i]
            s = [d[0] for d in c.dugum]
            boy = max(np.diff(s), default=c.L) or c.L        # dugumler arasi en uzun aciklik
            gen = sum((q[1] - q[0]) * q[2] for q in L) / sum(q[1] - q[0] for q in L)
            yer.append((i, len(P), len(P) + len(L)))
            for q, (p, d, arti, eksi) in zip(L, b.yan[i]):
                P.append(p + np.outer(-eksi + u * (arti + eksi), d))
                N.append(q[4])
                A.append(boy * gen / 1e6)
        b._nokta = np.array(P), np.array(N), np.array(A), yer
    return b._nokta


def _sinir(M, b):
    X = np.array([p for i in b.pay for p in (M.cubuklar[i].a, M.cubuklar[i].b)])
    return X.min(0), X.max(0)


def _dagit(yer, cp):
    return {i: cp[a:z] for i, a, z in yer}


def duvar(M, b, yon, H, boy):
    """Cephe: {cubuk: serit katsayilari}. boy: binanin (X, Y) boyu m; H m. C bolgesi B gibi alinir (guvenli taraf)."""
    P, _, A, yer = _noktalar(M, b)
    e = int(np.argmax(np.abs(yon)))
    c = float(b.yon @ yon)
    h_d = H / max(boy[e], 1)
    if abs(c) > 0.5:
        return _dagit(yer, tr.cpe_duvar_bolge("D" if c < 0 else "E", h_d, A))
    lo, hi = _sinir(M, b)
    x = P[..., e] - lo[e] if yon[e] > 0 else hi[e] - P[..., e]
    kenar = (x < min(boy[1 - e], 2 * H) * 1000 / 5).mean(1)
    return _dagit(yer, kenar * tr.cpe_duvar_bolge("A", h_d, A) + (1 - kenar) * tr.cpe_duvar_bolge("B", h_d, A))


def cati(M, b, yon, H, egim):
    """Cati: (emme, bastirma) {cubuk: serit katsayilari}."""
    P, N, A, yer = _noktalar(M, b)
    e = int(np.argmax(np.abs(yon)))
    lo, hi = _sinir(M, b)
    x = P[..., e] - lo[e] if yon[e] > 0 else hi[e] - P[..., e]
    y = np.minimum(P[..., 1 - e] - lo[1 - e], hi[1 - e] - P[..., 1 - e])
    g = min(hi[1 - e] - lo[1 - e], 2000 * H)
    n = np.repeat((N @ yon)[:, None], x.shape[1], 1)
    if (n < -0.01).any() and (n > 0.01).any():               # mahyadaki asik: yarisi on, yarisi arka yamactan yuk alir
        orta = np.abs(n) <= 0.01
        n = np.where(orta, np.where(x < x.mean(1, keepdims=True), -1.0, 1.0), n)
    on, arka = n < -0.01, n > 0.01
    tek = on.any() != arka.any()                             # tek egimli cati
    bolge = np.where(x < g / 10, np.where(y < g / 4, "F", "G"), "H").astype("U1")
    ad = np.full(x.shape, "yan", dtype="U6")
    if egim < 5:
        ad[:] = "duz"
    else:
        ad[on] = "on"
        ad[arka] = "tek180" if tek else "arka"
        bolge[(ad == "yan") & (x >= g / 2)] = "I"
        if tek:
            ad[ad == "yan"] = "tek90"
        s = ad == "arka"
        if s.any():                                          # mahya: ruzgar tarafinda kalan en yakin on yamacin sonu
            son = np.sort(x[on])
            k = np.searchsorted(son, x[s]) - 1
            m = np.where(k >= 0, son[np.maximum(k, 0)], x[s].min())
            bolge[s] = np.where(x[s] - m < g / 10, "J", "I")
    em, ba, A = np.zeros(x.shape), np.zeros(x.shape), np.repeat(A[:, None], x.shape[1], 1)
    for t in np.unique(ad):
        for q in np.unique(bolge[ad == t]):
            v = (ad == t) & (bolge == q)
            em[v] = tr.alana_gore(*tr.cpe_cati_bolge(str(t), str(q), egim), A[v])
            ba[v] = tr.cpe_bastirma_bolge(str(t), str(q), egim)
    return _dagit(yer, em.mean(1)), _dagit(yer, ba.mean(1))
