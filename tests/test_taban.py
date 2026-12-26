"""Kolon ayagi: denge hesabi elle cozulen durumlarla, beton konisi kapali formulle."""
import math
import tempfile
import unittest

import numpy as np

from ferrostatik import analiz as an
from ferrostatik import rapor
from ferrostatik.codes import ankraj as ak
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from ferrostatik.taban import levha_cekme, tabanlar
from tests.test_hepsi import Yapay


class Denge(unittest.TestCase):
    """600x400 levha, tam alan 10 MPa; iki yanda x = ±250'de 2'ser ankraj, 100 kN."""

    def setUp(self):
        x, y = (-295 + 10 * np.arange(60), -195 + 10 * np.arange(40))
        g = np.array([(a, b) for a in x for b in y], float)
        self.A = ak.Ayak(g, np.full(len(g), 100.0), 10.0, np.array([(a, b) for a in (-250, 250) for b in (-150, 150)], float), np.full(4, 1e5))

    def o(self, N, Mx, My, a=1.0):
        return float(self.A.oran([N], [Mx], [My], a)[0][0])

    def test_yalin_basinc_ve_cekme(self):
        self.assertAlmostEqual(self.o(1.2e6, 0, 0), 0.5, 3)
        self.assertAlmostEqual(self.o(-2e5, 0, 0), 0.5, 3)
        self.assertAlmostEqual(self.o(-2e5, 0, 0, 0.5), 1.0, 3)

    def test_tek_eksen_moment(self):
        """N = 0: 2 ankraj 200 kN; blok b = 200000/(400*10) = 50 mm; M = 200 (250 + 300 - 25) = 105 kNm.
        Ote yandaki ankrajlar blokla birlikte cekse de (200 + 200) blok 100 mm: 400 kN * 250 - 200*250*... daha kucuk degil."""
        M2 = 200e3 * 250 - 200e3 * 250 + 400e3 * (300 - 50)   # dort ankraj birden, blok 100 mm: 100 kNm
        self.assertAlmostEqual(self.o(0, 0, 105e6), 1.0, delta=0.01)
        self.assertGreater(105e6, M2)
        for s in (1, -1):
            self.assertAlmostEqual(self.o(0, 0, s * 105e6), 1.0, delta=0.01)

    def test_gereken_cekme(self):
        T, k = self.A.cekme([0], [0], [105e6])
        self.assertAlmostEqual(T[0] / 1e3, 200, delta=4)
        self.assertEqual(len(self.A.calisan(int(k[0]))), 2)
        self.assertAlmostEqual(float(self.A.cekme([1e6], [0], [50e6])[0][0]), 0, delta=1)   # e = 50 mm: cekme yok

    def test_iki_eksen_daha_elverissiz(self):
        self.assertGreater(self.o(0, 50e6, 80e6), max(self.o(0, 50e6, 0), self.o(0, 0, 80e6)))


class Beton(unittest.TestCase):
    def test_koni(self):
        tek = np.zeros((1, 2))
        N0 = 8.9 * math.sqrt(25) * 200**1.5 / 1.5
        self.assertAlmostEqual(ak.koni(tek, 200, 25) / N0, 1, 6)
        cift = np.array([[0, 0], [300, 0]], float)            # s = 1.5 hef: Ac = 1.5 A0
        self.assertAlmostEqual(ak.koni(cift, 200, 25) / N0, 1.5, delta=0.02)
        uc = (-150, -1e4, 1e4, 1e4)                           # c = 0.5 ccr
        self.assertAlmostEqual(ak.koni(tek, 200, 25, uc) / N0, 0.75 * 0.85, delta=0.01)

    def test_kenar_kesme(self):
        """Tek ankraj, c1 = 200, genis ve derin beton: V0 kapali formul."""
        a, b = 0.1 * (240 / 200) ** 0.5, 0.1 * (20 / 200) ** 0.2
        V0 = 1.7 * 20**a * 240**b * math.sqrt(25) * 200**1.5 / 1.5
        self.assertAlmostEqual(ak.kenar_kesme(np.zeros((1, 2)), 20, 400, 25, (-1e4, -1e4, 200, 1e4), 1e4, (0, 1)) / V0, 1, 6)


class Levha(unittest.TestCase):
    """SCI P398 Ornek E.1: 600x600x50 levha (255 MPa), 314.5x307.4 kolon, sirada 4 ankraj, mx = 60, ex = 75: 1593 kN."""

    def test_ornek(self):
        D = [(-157.25, -153.7, -138.55, 153.7, 0.0), (138.55, -153.7, 157.25, 153.7, 0.0), (-157.25, -6, 157.25, 6, 0.0)]
        A = np.array([(i * (157.25 + 60), y) for i in (-1, 1) for y in (-225, -75, 75, 225)], float)
        F = levha_cekme(A, D, (-292.25, -300, 292.25, 300), 50, 255 / 0.9, 24)
        self.assertAlmostEqual(F[4:].sum() / 1e3, 1593, delta=15)
        self.assertAlmostEqual(F[:4].sum(), F[4:].sum(), 3)

    def test_kose_ankraji_tek_basina(self):
        """Baslik ucunun disindaki tek kose ankraji capraz dogru boyunca kirar."""
        D = [(-50, -50, 50, 50, 0.0)]
        F = levha_cekme(np.array([(120.0, 120.0)]), D, (-150, -150, 150, 150), 20, 235, 20)[0]
        self.assertLessEqual(F, 0.9 * 235 * 100 * 1.001 * 200 * math.sqrt(2) / (70 * math.sqrt(2)))


class Portal(unittest.TestCase):
    """HEA200 kolon, 400x400x20 levha; 4D20 S235 (±150)."""

    def coz(self, **k):
        with tempfile.TemporaryDirectory() as d:
            Y = Yapay()
            for r in Y.r:
                if r["k"] == "bolt" and not r["real"]:
                    x = r["pos"][0][0]
                    r["pos"] = [[x + a, b, 0] for a in (-150, 150) for b in (-150, 150)]
            h = oku(Y.yaz(d))
        M = kur(h)
        y = an.bos_yuk()
        y["ruzgar"]["var"] = y["deprem"]["var"] = False
        y["cati"] = {"g": 0, "s": 0, "qr": 0}
        y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 10.0, "yon": "-Z", "yer": 0.5}]
        s = an.analiz(M, h, y)
        return M, h, s, tabanlar(M, h, s, {"fck": 25, **k})

    def test_portal(self):
        M, h, s, (L, say) = self.coz()
        self.assertEqual((len(L), say), (2, {}))
        self.assertAlmostEqual(L[0].oran, L[1].oran, delta=0.02)
        x = L[0]
        self.assertEqual((x.levha, x.ankraj), ("PL20*400*400", "4M20"))
        r = max(an.mesnet_zarfi(s).values(), key=lambda v: v["M"][0])
        self.assertAlmostEqual(x.M, r["M"][0], delta=0.1 * r["M"][0])   # moment dogru eksende ve isarette
        # elle ust sinir: e = M/N, 2 ankraj ve levhanin tamami basincta olsa bile dayanim bundan buyuk olamaz
        Tc = 2 * 0.5625 * 360 * math.pi * 100
        self.assertGreater(x.oran, (x.M * 1e6 - x.N * 1e3 * 200) / (Tc * 350))
        self.assertTrue(any("Beton ayak ölçüsü" in n for n in x.notlar))

    def test_temel_ve_tablo(self):
        M, _, _, (L, say) = self.coz(qt=200.0, t=500.0, derin=1000.0)
        b = L[0].temel
        self.assertTrue(0.5 <= b < 4)
        self.assertLess(self.coz(qt=400.0, t=500.0, derin=1000.0)[3][0][0].temel, b + 1e-9)
        t = rapor.taban(L, say, M, {"fck": 25})
        self.assertEqual(len(t.satir[0][2]), len(t.kolon))
        self.assertEqual(rapor.taban([], {}, M, {}).satir, [])


if __name__ == "__main__":
    unittest.main()
