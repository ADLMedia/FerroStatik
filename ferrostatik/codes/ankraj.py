"""Betona bagli ayak: plastik denge, uc plakali ankrajin beton dayanimi (TS EN 1992-4, catlakli beton). N, mm."""
from __future__ import annotations

import math

import numpy as np

GMC = 1.5                                                    # beton, kusursuz yerlestirme


def yonler(n=60):
    """Birim kurede (1, y, x) yonleri; ust ve alt yari birlikte."""
    k = n * n
    i = np.arange(k) + 0.5
    z = 1 - 2 * i / k
    a = math.pi * (1 + 5**0.5) * i
    r = np.sqrt(1 - z * z)
    d = np.c_[z, r * np.cos(a), r * np.sin(a)]
    e = [(p, math.cos(t) * q, math.sin(t) * q) for t in np.linspace(0, 2 * math.pi, 48, endpoint=False) for p, q in ((s * math.cos(g), math.sin(g)) for s in (1, -1) for g in np.linspace(0, math.pi / 2, 25))]
    return np.vstack([d, e, np.eye(3), -np.eye(3)])


_D = yonler()


class Ayak:
    """Rijit levha: beton gozleri (xy, alan) yalniz basinc, ankrajlar yalniz cekme. F = (N basinc +, Mx = sum y p, My = -sum x p)."""

    def __init__(self, goz, alan, fcd, ank, Td):
        self.b = float(max(np.ptp(np.vstack([goz, ank]) if len(ank) else goz, axis=0).max(), 1.0)) / 2
        self.g = np.c_[np.ones(len(goz)), goz[:, 1] / self.b, -goz[:, 0] / self.b]
        self.a = np.c_[np.ones(len(ank)), ank[:, 1] / self.b, -ank[:, 0] / self.b] if len(ank) else np.zeros((0, 3))
        self.p, self.Td = np.asarray(alan, float) * fcd, np.asarray(Td, float)
        self._kur(_D)

    def _kur(self, D):
        self.D = D
        self.hc = np.maximum(D @ self.g.T, 0) @ self.p
        q = np.maximum(-(D @ self.a.T), 0)
        self.ha = q @ self.Td
        self.am = q.max(1, initial=0.0)

    def _F(self, N, Mx, My):
        return np.stack([np.asarray(N, float), np.asarray(Mx, float) / self.b, np.asarray(My, float) / self.b])

    def oran(self, N, Mx, My, azal=1.0):
        """(oran, ankraj payi): betonun ve ankrajlarin ayni oranda kullanildigi denge. azal: ankraj cekme dayaniminin azaltmasi (tek sayi)."""
        P = self.D @ self._F(N, Mx, My)
        H = self.hc + azal * self.ha
        r = np.where(H[:, None] > 1e-6, P / np.maximum(H, 1e-6)[:, None], np.where(P > 1e-3 * (np.abs(P).max() + 1), np.inf, 0.0))
        k = r.argmax(0)
        return r[k, np.arange(r.shape[1])], azal * self.ha[k] / np.maximum(H[k], 1e-6)

    def cekme(self, N, Mx, My):
        """(toplam ankraj cekmesi, yon): beton tam dayanimiyla basarken gereken en kucuk ankraj kuvveti."""
        P = self.D @ self._F(N, Mx, My) - self.hc[:, None]
        ok = self.am > 0.02
        T = np.where(ok[:, None], P / np.where(ok, self.am, 1.0)[:, None], -np.inf)
        k = T.argmax(0)
        return np.maximum(T[k, np.arange(T.shape[1])], 0.0), k

    def calisan(self, k):
        """k yonunde en cok zorlanan ankrajlar."""
        q = -(self.a @ self.D[k])
        return np.flatnonzero(q >= 0.98 * q.max())


def _alan(P, r, kenar):
    """Ankraj noktalarinin r yaricapli karelerinin birlesik izdusumu, kenarlarla kesilmis. kenar: (x0, y0, x1, y1) ya da None."""
    x0, y0, x1, y1 = P[:, 0].min() - r, P[:, 1].min() - r, P[:, 0].max() + r, P[:, 1].max() + r
    if kenar:
        x0, y0, x1, y1 = max(x0, kenar[0]), max(y0, kenar[1]), min(x1, kenar[2]), min(y1, kenar[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    X, Y = (np.linspace(u, v, 81) for u, v in ((x0, x1), (y0, y1)))
    X, Y = (X[1:] + X[:-1]) / 2, (Y[1:] + Y[:-1]) / 2
    ic = np.zeros((80, 80), bool)
    for p in P:
        ic |= (np.abs(X - p[0]) <= r)[:, None] & (np.abs(Y - p[1]) <= r)[None]
    return float(ic.mean() * (x1 - x0) * (y1 - y0))


def koni(P, hef, fck, kenar=None):
    """Beton konisi tasarim dayanimi (7.2.1.4), N. P: cekilen ankrajlar (n, 2)."""
    c = 1e9
    if kenar:
        U = np.array([P[:, 0].min() - kenar[0], P[:, 1].min() - kenar[1], kenar[2] - P[:, 0].max(), kenar[3] - P[:, 1].max()])
        c = float(U.min())
        if c <= 0:
            return 0.0
        if (U < 1.5 * hef).sum() >= 3:                       # dar eleman: 7.2.1.4 (8)
            s = max((float(np.ptp(np.unique(np.round(P[:, q])))) for q in (0, 1)), default=0.0) if len(P) > 1 else 0.0
            hef = min(hef, max(float(U[U < 1.5 * hef].max()) / 1.5, s / 3))
    r = 1.5 * hef
    return 8.9 * math.sqrt(fck) * hef**1.5 * _alan(P, r, kenar) / (4 * r * r) * min(0.7 + 0.3 * c / r, 1.0) / GMC


def siyrilma(Ah, fck):
    """Uc plakasinin altinda ezilme, tek ankraj (7.2.1.5)."""
    return 7.5 * Ah * fck / GMC


def kenar_kesme(P, d, hef, fck, kenar, h, yon):
    """Beton kenarinin kopmasi (7.2.2.5), kuvvet yon = (eksen, isaret) kenarina dogru; en yakin sira."""
    e, i = yon
    c = (kenar[2 + e] - P[:, e]) if i > 0 else (P[:, e] - kenar[e])
    c1 = float(c.min())
    if c1 <= 0:
        return 0.0
    S = P[c < c1 + 5][:, 1 - e]
    a, b = float(S.min() - kenar[1 - e]), float(kenar[3 - e] - S.max())
    lf = min(hef, 12 * d) if d <= 24 else min(hef, max(8 * d, 300))
    if max(a, b) < 1.5 * c1 and h < 1.5 * c1:                # dar ve ince eleman: 7.2.2.5 (13)
        c1 = max(max(a, b) / 1.5, h / 1.5, float(np.diff(np.sort(S)).max(initial=0.0)) / 3)
    V0 = 1.7 * d ** (0.1 * (lf / c1) ** 0.5) * lf ** (0.1 * (d / c1) ** 0.2) * math.sqrt(fck) * c1**1.5
    T = np.sort(S)
    gen = min(a, 1.5 * c1) + min(b, 1.5 * c1) + float(np.minimum(np.diff(T), 3 * c1).sum())
    return V0 * gen * min(1.5 * c1, h) / (4.5 * c1 * c1) * min(0.7 + 0.3 * min(a, b) / (1.5 * c1), 1.0) * max((1.5 * c1 / h) ** 0.5, 1.0) / GMC
