"""Levha sonlu elemanlari: kapali cozumlerle karsilastirma."""
import math
import unittest

import numpy as np
from scipy.sparse import eye

from ferrostatik.solver import levha as lv


def serbest(n, kapali):
    a = np.ones(n, bool)
    a[list(kapali)] = False
    return eye(n, format="csr")[:, np.flatnonzero(a)]


class Egilme(unittest.TestCase):
    def plaka(self, n, ank=False, L=1000.0, t=10.0, fy=1e9, bos=False):
        X, tri = lv.izgara(np.linspace(0, L, n + 1), np.linspace(0, L, n + 1))
        m = lv.Model(3 * len(X))
        m.egilme(X, tri, t, fy)
        k = [q for a in (0, 1) for q in np.flatnonzero((X[:, a] < 1e-6) | (X[:, a] > L - 1e-6))]
        D = {3 * q for q in k}
        for a in (0, 1):                                      # kenar boyunca egim sifir
            for q in np.flatnonzero((X[:, a] < 1e-6) | (X[:, a] > L - 1e-6)):
                D |= {3 * q + 2 - a} | ({3 * q + 1 + a} if ank else set())
        m.bagla(serbest(3 * len(X), D))
        P = np.zeros(3 * len(X))
        P[0::3] = 0
        A = (lambda p: ((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])) / 2)(X[tri])
        for i in range(3):
            P[0::3] += np.bincount(tri[:, i], A / 3, len(X))
        return X, tri, m, P

    def test_sabit_egrilik(self):
        """Duzensiz agda w = x2 + 0.5 xy - 2 y2 icin egrilikler tam."""
        X, tri = lv.cokgen([(0, 0), (100, 10), (120, 90), (-10, 80)], 23)
        _, B = lv.egilme_B(X, tri)
        x, y = X.T
        u = np.stack([x * x + 0.5 * x * y - 2 * y * y, 2 * x + 0.5 * y, 0.5 * x - 4 * y], 1)
        k = np.einsum("mgij,mj->mgi", B, u[tri].reshape(len(tri), 9))
        np.testing.assert_allclose(k, np.broadcast_to([-2, 4, -1], k.shape), atol=1e-9)

    def test_elastik(self):
        """Kare plaka, yayili yuk: 0.00406 (basit), 0.00126 (ankastre) q L4 / D."""
        D = lv.E * 1000 / 12 / 0.91
        for ank, k in ((False, 0.004062), (True, 0.001265)):
            X, tri, m, P = self.plaka(16, ank)
            q, _ = m.adim(np.zeros(m.T.shape[1]), m.T.T @ P * 1e-3)
            self.assertAlmostEqual((m.T @ q)[0::3].max() / (k * 1e-3 * 1e12 / D), 1, delta=0.02)

    def test_limit(self):
        """Dar serit: plastik mafsal yuku mp b 4 / L; %5 uzamada pekleseme payi %3, ag payi birkac yuzde."""
        L, b, t, fy = 400.0, 20.0, 10.0, 235.0
        X, tri = lv.izgara(np.linspace(0, L, 41), np.linspace(0, b, 3))
        m = lv.Model(3 * len(X))
        m.egilme(X, tri, t, fy)
        m.bagla(serbest(3 * len(X), [3 * q for q in np.flatnonzero((X[:, 0] < 1e-6) | (X[:, 0] > L - 1e-6))]))
        o = np.flatnonzero(np.abs(X[:, 0] - L / 2) < 1e-6)
        P = np.zeros(3 * len(X))
        P[3 * o] = np.where((X[o, 1] < 1e-6) | (X[o, 1] > b - 1e-6), 0.5, 1) / 2
        Pu = fy * t * t / 4 * b * 4 / L
        lam, ad, *_ = m.ilerlet(m.T.T @ P * Pu, lambda u, m: (lv.plastik(m) / 0.05, "eps"), dl=0.25)
        self.assertAlmostEqual(lam, 1.10, delta=0.03)

    def test_yay(self):
        S = np.eye(2)
        f, k, _ = lv.Yay(S, 10.0, [50, 0], [0, 30], "").kuvvet(np.array([3.0, -2.0]))
        np.testing.assert_allclose(f, [30, -20])
        f, k, _ = lv.Yay(S, 10.0, [50, 0], [0, 30], "").kuvvet(np.array([-3.0, 2.0]))
        np.testing.assert_allclose((f, k), 0)


class Duzlem(unittest.TestCase):
    def test_cekme(self):
        """Tek eksenli cekme: gerilme ve akma yuku; uzama fy/E + ..."""
        X, tri = lv.orta_dugum(*lv.cokgen([(0, 0), (200, 0), (200, 50), (0, 50)], 14))
        m = lv.Model(2 * len(X))
        p = m.duzlem(X, tri, 8.0, 235.0)
        kap = [2 * q for q in np.flatnonzero(X[:, 0] < 1e-6)]
        kap.append(2 * int(np.argmin(np.abs(X).sum(1))) + 1)
        uc = np.flatnonzero(X[:, 0] > 200 - 1e-6)
        ort = 2 * int(uc[0])                                  # uc yuzu birlikte oteler
        n = 2 * len(X)
        T = eye(n, format="lil")
        for q in uc[1:]:
            T[2 * q, 2 * q], T[2 * q, ort] = 0, 1
        tut = np.setdiff1d(np.arange(n), kap + [2 * int(q) for q in uc[1:]])
        m.bagla(T.tocsr()[:, tut])
        P = np.zeros(n)
        P[ort] = 0.9 * 235 * 400
        q, yeni = m.adim(np.zeros(len(tut)), m.T.T @ P)
        np.testing.assert_allclose(yeni[0][3][..., 0], 0.9 * 235, rtol=1e-6)
        self.assertAlmostEqual((m.T @ q)[ort], 0.9 * 235 / 2e5 * 200, 6)
        lam, *_ = m.ilerlet(m.T.T @ P, lambda u, m: (lv.plastik(m) / 0.05, "eps"))
        self.assertAlmostEqual(lam * 0.9, 1 + 0.05 * 200 / 235, delta=0.02)   # H = E / 1000

    def test_burkulma(self):
        """Basit mesnetli kare plaka, tek yonde basinc: k = 4; konsol serit: Euler (K = 2)."""
        L, t = 500.0, 5.0
        X, tri = lv.izgara(np.linspace(0, L, 15), np.linspace(0, L, 15))
        k = np.flatnonzero((X.min(1) < 1e-6) | (X.max(1) > L - 1e-6))
        s = np.tile([-1.0, 0, 0], (len(tri), 1))
        a = lv.burkulma(X, tri, t, s, serbest(3 * len(X), 3 * k))
        self.assertAlmostEqual(a / (4 * math.pi**2 * lv.E * t * t / 12 / 0.91 / L**2), 1, delta=0.02)
        X, tri = lv.izgara(np.linspace(0, 300, 25), np.linspace(0, 30, 4))
        u = np.flatnonzero(X[:, 0] < 1e-6)
        a = lv.burkulma(X, tri, t, np.tile([-1.0, 0, 0], (len(tri), 1)), serbest(3 * len(X), np.r_[3 * u, 3 * u + 1, 3 * u + 2]))
        self.assertAlmostEqual(a / (math.pi**2 * lv.E * t * t / 12 / 600**2), 1, delta=0.03)
        self.assertEqual(lv.burkulma(X, tri, t, np.tile([1.0, 0, 0], (len(tri), 1)), serbest(3 * len(X), np.r_[3 * u, 3 * u + 1, 3 * u + 2])), np.inf)


if __name__ == "__main__":
    unittest.main()
