"""Ruzgar bolgeleri: elle kurulmus catida F, G, H, I, J alanlari (TS EN 1991-1-4 Cizelge 7.1-7.4)."""
import math
import unittest
from types import SimpleNamespace as NS

import numpy as np

from ferrostatik.codes import tr
from ferrostatik.loads import ruzgar as rz
from ferrostatik.loads.alan import Bolge, _dagit


def cati(egim, tek=False):
    """X'te 20 m, Y'de 60 m (10 x 6 m); asiklar Y boyunca, 1 m arayla; mahya x = 10 m."""
    t, C = math.tan(math.radians(egim)), {}
    for k in range(21):
        z = 6000 + 1000 * t * (k if tek else 10 - abs(k - 10))
        for n in range(10):
            a, b = np.array([1000.0 * k, 6000.0 * n, z]), np.array([1000.0 * k, 6000.0 * (n + 1), z])
            eg = 0 if not tek and k == 10 else math.radians(egim) * (1 if tek or k < 10 else -1)
            C[k, n] = NS(id=(k, n), a=a, b=b, L=6000.0, yon=np.array([0, 1.0, 0]), yerel=np.array([-math.sin(eg), 0, math.cos(eg)]), dugum=[(0, 0), (6000, 1)])
    M = NS(cubuklar=C)
    b = Bolge("cati", "cati", "", list(C))
    _dagit(M, b)
    return M, b


class Cati(unittest.TestCase):
    def test_besik(self):
        """15 derece, H 8: e = 16 m; F: x < 1.6, y < 4; G: x < 1.6; J: mahyadan sonra 1.6 m. A = 6 m2 -> log 0.778."""
        M, b = cati(15)
        em, ba = rz.cati(M, b, np.array([1.0, 0, 0]), 8, 15)
        ar = lambda c10, c1: c1 - (c1 - c10) * math.log10(6)
        F, G, J = ar(-0.9, -2.0), ar(-0.8, -1.5), ar(-1.0, -1.5)
        np.testing.assert_allclose(em[1, 0][:9], F, rtol=1e-9)                                # x 0.5-1.5, y < 3.6
        np.testing.assert_allclose(em[1, 5], G, rtol=1e-9)
        np.testing.assert_allclose(em[5, 5], -0.3, rtol=1e-9)
        np.testing.assert_allclose(em[11, 5], J, rtol=1e-9)                                   # x 10.5-11.5
        np.testing.assert_allclose(em[15, 5], -0.4, rtol=1e-9)
        np.testing.assert_allclose(em[10, 5], (-0.3 + J) / 2, rtol=1e-9)                      # mahya asigi: yarisi H, yarisi J
        self.assertTrue(-0.3 > em[2, 5][0] > G)                                               # serit asigin payini boler
        np.testing.assert_allclose(ba[5, 5], 0.2)
        # ters ruzgar ayna goruntusu
        t, _ = rz.cati(M, b, np.array([-1.0, 0, 0]), 8, 15)
        np.testing.assert_allclose(t[19, 5], em[1, 5])
        np.testing.assert_allclose(t[9, 5], em[11, 5])

    def test_mahyaya_paralel(self):
        """+Y ruzgari: e = min(20, 16) = 16; F y < 1.6 ve sacaktan 4 m; H 8 m'ye kadar; I sonra."""
        M, b = cati(15)
        em, _ = rz.cati(M, b, np.array([0, 1.0, 0]), 8, 15)
        ar = lambda c10, c1: c1 - (c1 - c10) * math.log10(6)
        self.assertAlmostEqual(em[2, 0][0], ar(-1.3, -2.0), 9)
        self.assertAlmostEqual(em[2, 0][-1], ar(-0.6, -1.2), 9)
        self.assertAlmostEqual(em[2, 5][0], -0.5, 9)

    def test_tek_egimli(self):
        """Yuksek kenardan esen ruzgar Cizelge 7.3a, 180 derece; alcak kenardan 0 derece."""
        M, b = cati(15, tek=True)
        em, _ = rz.cati(M, b, np.array([-1.0, 0, 0]), 8, 15)
        ar = lambda c10, c1: c1 - (c1 - c10) * math.log10(6)
        self.assertAlmostEqual(em[19, 5][0], ar(-1.3, -2.0), 9)
        self.assertAlmostEqual(em[10, 5][0], ar(-0.9, -1.2), 9)
        em, _ = rz.cati(M, b, np.array([1.0, 0, 0]), 8, 15)
        self.assertAlmostEqual(em[10, 5][0], -0.3, 9)

    def test_duz(self):
        M, b = cati(2)
        em, ba = rz.cati(M, b, np.array([1.0, 0, 0]), 8, 2)
        self.assertAlmostEqual(em[10, 5][0], -1.2 + 0.5 * math.log10(6), 9)
        self.assertAlmostEqual(ba[10, 5][0], 0.2)


class Duvar(unittest.TestCase):
    def test_kose(self):
        """20 m'lik yan cephe, kolon arasi 5 m, H 8, e = 16: A bolgesi 3.2 m."""
        C = {k: NS(id=k, a=np.array([5000.0 * k, 0, 0]), b=np.array([5000.0 * k, 0, 8000]), L=8000.0, yon=np.array([0, 0, 1.0]), yerel=np.array([1.0, 0, 0]), dugum=[(0, 0), (8000, 1)]) for k in range(5)}
        M, b = NS(cubuklar=C), Bolge("cephe-Y", "cephe", "", list(C), yon=np.array([0, -1.0, 0]))
        _dagit(M, b)
        k = rz.duvar(M, b, np.array([1.0, 0, 0]), 8, (20, 60))
        np.testing.assert_allclose(k[0], -1.2)                                                # pay 0-2.5 m, alan 20 m2
        self.assertTrue(-1.2 < k[1][0] < -0.8)                                                # 2.5-7.5: 0.7 m'si A
        np.testing.assert_allclose(k[3], -0.8)
        np.testing.assert_allclose(rz.duvar(M, b, np.array([0, 1.0, 0]), 8, (20, 60))[2], tr.cpe_duvar(8, 60)[0])

    def test_alan(self):
        self.assertAlmostEqual(tr.alana_gore(-1.2, -2.0, 1), -2.0)
        self.assertAlmostEqual(tr.alana_gore(-1.2, -2.0, 25), -1.2)


if __name__ == "__main__":
    unittest.main()
