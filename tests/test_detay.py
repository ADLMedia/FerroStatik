"""TBDY 2018 Bolum 9 detay kurallari: elle hesaplanmis degerler."""
import math
import tempfile
import unittest
from collections import defaultdict
from types import SimpleNamespace as N

import numpy as np

from ferrostatik import analiz as an, detay as dt, rapor
from ferrostatik.birlesim import _ciftle, birlesimler
from ferrostatik.codes import celik
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from ferrostatik.tahkik import tahkik
from tests.test_hepsi import Yapay

HEA300 = {"type": "I", "HEIGHT": 290, "WIDTH": 300, "P_WEB_THICKNESS": 8.5, "P_FLANGE_THICKNESS": 14, "P_ROUNDING_RADIUS_1": 27}


class Sinirlar(unittest.TestCase):
    def test_i(self):
        """HEA300, S235: b/2tf = 10.71; lam_md = 0.38 x 29.17 = 11.09, lam_hd = 8.75. Govde 208/8.5 = 24.5."""
        e = celik.enkesit(HEA300)[0]
        (a, v, sn), (b, w, gs) = dt.enkesit_sinirlari(e, 235, False)
        self.assertEqual((a, b), ("başlık", "gövde"))
        self.assertAlmostEqual(v, 10.714, 2)
        self.assertAlmostEqual(sn, 11.086, 2)
        self.assertAlmostEqual(gs, 3.76 * 29.173, 1)
        self.assertAlmostEqual(dt.enkesit_sinirlari(e, 235, True)[0][2], 8.752, 2)
        # Ca = 0.5: orta 1.12 x 29.17 x 1.83 = 59.8; yuksek 0.77 x 29.17 x 2.43 = 54.6; Ca = 1: alt sinir 1.49 x 29.17 = 43.5
        for ust, Ca, el in ((False, 0.5, 59.79), (True, 0.5, 54.58), (False, 1.0, 43.47), (False, 0.1, 79.52), (True, 0.1, 64.83)):
            self.assertAlmostEqual(dt.enkesit_sinirlari(e, 235, ust, Ca=Ca)[1][2], el, delta=0.03)
        self.assertAlmostEqual(dt.enkesit_sinirlari(e, 235, False, True)[1][2], 43.47, 1)   # capraz

    def test_kutu_boru(self):
        k = celik.enkesit({"type": "M", "HEIGHT": 100, "WIDTH": 100, "P_PLATE_THICKNESS": 4, "P_CROSS_SECTION_AREA": 1500})[0]
        (_, v, sn), = dt.enkesit_sinirlari(k, 235, False, True)
        self.assertAlmostEqual(sn, 18.67, 2)                  # 0.64 x 29.17
        self.assertAlmostEqual(v, (100 - 3 * k.k.tw) / k.k.tw)
        self.assertAlmostEqual(dt.enkesit_sinirlari(k, 235, False)[0][2], 32.67, 2)
        b = celik.enkesit({"type": "RO", "P_DIAMETER": 114.3, "P_PLATE_THICKNESS": 4, "P_CROSS_SECTION_AREA": 1386})[0]
        self.assertAlmostEqual(dt.enkesit_sinirlari(b, 235, False, True)[0][2], 37.45, 2)   # 0.044 E/Fy
        self.assertAlmostEqual(dt.enkesit_sinirlari(b, 235, True)[0][2], 32.34, 2)

    def test_sureklilik(self):
        """IPE300 (150 x 10.7), iki parca da S235: 0.4 raiz(1.8 x 150 x 10.7) = 21.5; b/6 = 25."""
        self.assertAlmostEqual(dt.sureklilik_gerekli(10, 150, 10.7, 235, 235), 25.0)
        self.assertAlmostEqual(dt.sureklilik_gerekli(10, 100, 20, 355, 235), 0.4 * math.sqrt(1.8 * 2000 * 1.25 * 355 / (1.4 * 235)), 6)

    def test_cift_berkitme(self):
        L = _ciftle([(100, 10, 80, 0, 235), (102, 12, 0, 85, 275), (-50, 8, 80, 0, 235), (-300, 8, 80, 80, 235)])
        self.assertEqual(L, [(101, 10, 80, 85, 235), (-50, 8, 80, 0, 235), (-300, 8, 80, 80, 235)])


class Cerceve(unittest.TestCase):
    """HEA200 kolon, IPE300 kiris portal (test_birlesim ile ayni)."""

    def coz(self, R):
        with tempfile.TemporaryDirectory() as d:
            h = oku(Yapay().yaz(d))
        M = kur(h)
        y = an.bos_yuk()
        y["ruzgar"]["var"] = False
        y["cati"] = {"g": 0, "s": 0, "qr": 0}
        y["deprem"].update(var=True, ss=0.6, s1=0.18, zemin="ZC", Rx=R, Ry=R, Dx=2.5, Dy=2.5, I=1.0, n=0.3)
        y["ek"] = [{"cubuk": "b", "durum": "G", "tur": "yayili", "deger": 5.0, "yon": "-Z", "yer": 0.5}]
        s = an.analiz(M, h, y)
        b = birlesimler(M, h, s, "8.8")[0]
        return M, y["deprem"], b, dt.detaylar(M, h, s, tahkik(M, h, s), b, y["deprem"], "5.6")

    def test_sinirli(self):
        M, d, b, (L, say) = self.coz(4)
        g = defaultdict(list)
        for x in L:
            g[x.kural].append(x)
        self.assertEqual(len(g["Birleşim kirişin olası momentini taşımalı"]), 2)
        x = g["Birleşim kirişin olası momentini taşımalı"][0]
        self.assertAlmostEqual(x.oran, max(q.Mp / q.Md for q in b), 6)
        k = g["Kirişte yanal destek aralığı"][0]
        self.assertAlmostEqual(k.oran, M.cubuklar["b"].L / (0.17 * 33.5 * 2e5 / 235), delta=0.05 * k.oran)   # IPE300 iz = 33.5; yapay kesitte yuvarlatma yok
        self.assertEqual(g["Cıvata sınıfı"][0].deger, "5.6")
        self.assertNotIn("Kolon kirişten güçlü olmalı", g)
        t = rapor.detay(L, say, M, d)
        self.assertIn("X yönü sınırlı", t.not_)
        self.assertEqual(sum(o > 1 for o, *_ in t.satir), sum(h[7] == "Uymuyor" for _, _, h in t.satir))

    def test_yuksek(self):
        a, b = ({(x.cubuk, x.kural): x.oran for x in self.coz(R)[3][0]} for R in (4, 8))
        k = ("b", "Kirişte yanal destek aralığı")
        self.assertAlmostEqual(b[k] / a[k], 0.17 / 0.086, 6)
        self.assertFalse(any(q[1].startswith("Kolon kirişten") for q in b))      # tek kat: 9.3.3.1(a)

    def test_guclu_kolon(self):
        """Ara kat: 2 kolon kesiti, 1 kiris. Mpc = 2 W (Fy - P/A), Mpb = 1.1 Ry Fy W."""
        kes = lambda W, A: (N(k=N(Wply=W, Wplz=W / 3, A=A)), 235.0)
        C = {"k": N(id="k", tur="kolon", a=np.zeros(3), b=np.array([0, 0, 6000.0]), yerel=np.array([1.0, 0, 0])), "b": N(id="b", tur="kiris", yon=np.array([1.0, 0, 0]))}
        ks = {"k": kes(4e5, 5000), "b": kes(6e5, 5000)}
        out = []
        dt._guclu_kolon(N(), N(uye={7: [("k", 7), ("b", 7)]}), C, {"Rx": 8, "Ry": 8}, {"k": {"basinc": (235.0, "")}}, {"k": [("b", 0, 7, 3000.0)]}, lambda c: ks[c.id], out)
        self.assertAlmostEqual(out[0].oran, 1.1 * 1.4 * 235 * 6e5 / (2 * 4e5 * (235 - 47)), 6)

    def test_depremsiz(self):
        self.assertEqual(dt.detaylar(None, None, N(deprem=None), {}, [], {"var": False}), ([], {}))


if __name__ == "__main__":
    unittest.main()
