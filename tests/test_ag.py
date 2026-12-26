"""Birlesim levha aglari: elle bilinen sinir durumlar ve formulle karsilastirma."""
import math
import unittest

import numpy as np

from ferrostatik import ag


def alin(**k):
    a = {"tur": "alin", "formul": 1.0, "yuk": "", "yon": 1, "tp": 15.0, "fyp": 235.0, "lv": (-80.0, -160.0, 80.0, 230.0), "zs": [195.0, 90.0], "w": 90.0, "d": 20.0, "Ft": 141e3,
         "bas": [(144.65, 10.7, 150.0, 6.0), (-144.65, 10.7, 150.0, 6.0)], "gov": [(-150.0, 150.0, 7.1)], "sw": 5.0, "M": 60e6, "N": 0.0, "kolon": None}
    return {**a, **k}


class Alin(unittest.TestCase):
    def test_kalin_levha(self):
        """Kalin levhada kaldirma yok: tek sira civata, M = 2 Ft (z1 - basinc yeri)."""
        r = ag.alin(alin(tp=60.0, fyp=355.0, lv=(-80.0, -150.0, 80.0, 150.0), zs=[90.0]), 14)
        M = 60e6 / r.oran
        self.assertEqual(r.neden, "Cıvata çekmesi")
        self.assertGreater(M, 2 * 141e3 * (90 + 135) * 0.99)
        self.assertLess(M, 2 * 141e3 * (90 + 150) * 1.03)

    def test_ince_levha(self):
        """Uzantidaki ince levha (tek sira): iki mafsalli T parcasi, F = 4 mp leff / m; ag bu degerin yakinindadir ve ag sikligina az baglidir."""
        a = alin(tp=8.0, zs=[195.0], Ft=1e6, lv=(-80.0, -160.0, 80.0, 230.0))
        x = ag.coz(a)
        self.assertAlmostEqual(x.kaba / x.oran, 1, delta=0.08)
        m = 195 - 144.65 - 10.7 / 2 - 6
        leff = min(2 * math.pi * m, math.pi * m + 90, 4 * m + 1.25 * 35, 160 / 2, 2 * m + 0.625 * 35 + 45)
        F = 4 * 0.9 * 235 * 16 * leff / m
        self.assertGreater(60e6 / x.oran, 0.9 * F * (195 + 144.65))
        self.assertIn("akıyor", x.neden)

    def test_kolon_basligi(self):
        K = {"tf": 10.0, "b": 200.0, "tw": 6.5, "r": 18.0, "fy": 235.0, "eng": [], "uc": (-1500.0, 1500.0)}
        a = ag.alin(alin(kolon=K), 16)
        b = ag.alin(alin(kolon={**K, "eng": [(144.65, 10.0, 90.0, 90.0, 235.0), (-144.65, 10.0, 90.0, 90.0, 235.0)]}), 16)
        self.assertEqual(len(a.parcalar), 2)
        self.assertGreater(a.oran, b.oran)                    # berkitme kolon basligini guclendirir
        n = ag.alin(alin(kolon=K, yon=-1, lv=(-80.0, -230.0, 80.0, 160.0), zs=[-195.0, -90.0]), 16)
        self.assertAlmostEqual(n.oran / a.oran, 1, delta=0.05)   # alt-ust simetrik


class Taban(unittest.TestCase):
    def girdi(self, **k):
        D = [(-100, -100, -90, 100, 4), (90, -100, 100, 100, 4), (-100, -3, 100, 3, 4)]
        return {"tur": "taban", "formul": 1.0, "yuk": "", "t": 60.0, "fy": 355.0, "lv": (-150.0, -150.0, 150.0, 150.0), "D": D, "Ank": np.array([(x, y) for x in (-120, 120) for y in (-120, 120)], float), "d": 20.0,
                "Ft": 60e3, "fcd": 14.0, "fck": 25, "hef": 400.0, "N": 0.0, "Mx": 0.0, "My": 0.0, **k}

    def test_basinc(self):
        r = ag.taban(self.girdi(N=14.0 * 300 * 300), 25)
        self.assertAlmostEqual(r.oran, 1, delta=0.05)

    def test_cekme(self):
        self.assertAlmostEqual(ag.taban(self.girdi(N=-240e3), 25).oran, 1, delta=0.03)

    def test_moment(self):
        """Iki ankraj ceker, beton levha kenarinda dikdortgen basar: x = 2 Ft / (fcd b)."""
        x = 120e3 / (14 * 300)
        M = 120e3 * (120 + 150 - x / 2)
        a, b = (ag.taban(self.girdi(**{e: M}), 20).oran for e in ("Mx", "My"))
        self.assertAlmostEqual(a, 1, delta=0.07)
        self.assertAlmostEqual(b, 1, delta=0.07)


class Guse(unittest.TestCase):
    def test_serit(self):
        """100x10 serit cekmede: N = 0.9 fy b t (+ pekleseme); basincta iki ucu donmeyen kolon."""
        p = np.array([(0, -50), (400, -50), (400, 50), (0, 50)], float)
        q = {"ad": "PL10", "p": p, "t": 10.0, "fy": 235.0, "yuk": ([(300.0, 400.0, -50.0), (300.0, 400.0, 50.0)], 0.0), "mesnet": [(0.0, y) for y in range(-50, 51, 5)]}
        a = {"tur": "guse", "formul": 0.0, "yuk": "", "Nt": 0.9 * 235e3, "Nc": 0.0, "bindirme": False, "levha": [q]}
        self.assertAlmostEqual(ag.guse(a, 14).oran, 1, delta=0.07)
        r = ag.guse({**a, "Nt": 0.0, "Nc": 0.9 * 235e3}, 14)
        l2 = 235 * 0.9 * 300**2 * 12 / (math.pi**2 * 2e5 * 100)   # L = 300, K = 1
        self.assertIn("burkuluyor", r.neden)
        self.assertAlmostEqual(r.oran * 0.658**l2, 1, delta=0.08)


if __name__ == "__main__":
    unittest.main()
