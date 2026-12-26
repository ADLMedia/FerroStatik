"""Alin levhasi: SCI P398 Ornek C.1 (533x210x92 kiris, 254x254x107 kolon, M24 8.8)."""
import tempfile
import unittest

import numpy as np

from ferrostatik import analiz as an
from ferrostatik.birlesim import birlesimler
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from tests.test_hepsi import Yapay
from ferrostatik.codes import tparca as tp


def ornek():
    h = 533.1
    z = [h / 2 + 40, h / 2 - 60, h / 2 - 150]
    lev = tp.Yuz(z, 38.6, 75, 25, 265, 100, [(h / 2 - 7.8, 7.8 + 0.8 * 12)], 10.1, 275, dis=(30.4, 50, 250), dis_n=1)
    kol = tp.Yuz(z, 33.4, 79.4, 20.5, 265, 100, [], 12.8, 265, e_min=75)
    return lev, kol


class TParca(unittest.TestCase):
    def test_alfa(self):
        self.assertAlmostEqual(tp.alfa(38.6, 34.8, 75), 7.5, delta=0.2)             # ornek 7.5'i grafikten okuyor; kapali ifade 7.34 verir
        self.assertAlmostEqual(tp.alfa(62.6, 40.8, 75), 6.65, delta=0.15)
        for m, e in ((30, 60), (50, 40)):                     # berkitme uzaktaysa serbest sekle doner
            self.assertAlmostEqual(tp.alfa(m, 500, e) * m, 4 * m + 1.25 * e, delta=0.5)

    def test_tek(self):
        lev, kol = ornek()
        F = 406e3
        for y, r, v in ((kol, 0, 398), (lev, 0, 377), (lev, 1, 406), (lev, 2, 406)):
            self.assertAlmostEqual(y.tek(r, F, 9.9, 1, 1)[0] / 1e3, v, delta=2.5)
        self.assertAlmostEqual(tp.t_parca(210, 233, 33.4, 41.8, 20.5, 265, 9e9, 9.9)[0] / 1e3, 898, delta=3)

    def test_gruplar(self):
        lev, kol = ornek()
        self.assertIsNone(lev.grup(0, 1, 812e3, 9.9, 1, 1))   # araya kiris basligi giriyor
        for a, b, v in ((0, 1, 697), (0, 2, 988), (1, 2, 691)):
            self.assertAlmostEqual(kol.grup(a, b, 406e3 * (b - a + 1), 9.9, 1, 1)[0] / 1e3, v, delta=4)
        self.assertAlmostEqual(lev.grup(1, 2, 812e3, 9.9, 1, 1)[0] / 1e3, 812, delta=6)

    def test_moment(self):
        """Basinc 841 kN ile sinirli: M = 416 kNm."""
        S = tp.siralar(ornek(), 406e3, 9.9)
        for (F, *_), v in zip(S, (377, 320, 291)):
            self.assertAlmostEqual(F / 1e3, v, delta=4)
        kalan, M = 841e3, 0.0
        for (F, *_), kol in zip(S, (565, 465, 375)):
            F = min(F, kalan)
            kalan, M = kalan - F, M + F * kol
        self.assertAlmostEqual(M / 1e6, 416, delta=3)

    def test_destek(self):
        """Arka levha yalniz mod 1'i artirir."""
        a = tp.t_parca(200, 230, 35, 40, 11, 235, 500e3)
        b = tp.t_parca(200, 230, 35, 40, 11, 235, 500e3, destek=100 * 235)
        self.assertEqual((a[1], b[1]), (1, 1))
        self.assertAlmostEqual((b[0] - a[0]) / (4 * 0.25 * 200 * 100 * 235 / (2 * 35)), 1, 6)


class Portal(unittest.TestCase):
    """HEA200 kolon, IPE300 kiris, 320x150x15 levha, 4M20 (sapma: siralar ±120 mm)."""

    def coz(self, q=5.0, **k):
        with tempfile.TemporaryDirectory() as d:
            Y = Yapay()
            for r in Y.r:
                r.update({a: v for a, v in k.items() if a in r})
            h = oku(Y.yaz(d))
        M = kur(h)
        y = an.bos_yuk()
        y["ruzgar"]["var"] = y["deprem"]["var"] = False
        y["cati"] = {"g": 0, "s": 0, "qr": 0}
        y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": q, "yon": "-Z", "yer": 0.5}]
        s = an.analiz(M, h, y)
        return M, h, s, birlesimler(M, h, s, "8.8")

    def test_moment(self):
        M, h, s, (L, say) = self.coz()
        self.assertEqual((len(L), say), (2, {}))
        x = L[0]
        self.assertAlmostEqual(L[0].oran, L[1].oran, delta=0.01)   # yapay modelde civatalar iki ucta 15 mm farkli yerde
        # elle: kiris ucu momenti (kolon yuzunde) ve ust sira
        q = [k for k, m in enumerate(s.C.meta) if m[0] == "b"][0]
        self.assertLess(x.M * 1e6, np.abs(s.f[q, 4]).max())    # eksende degil, levhada
        self.assertGreater(x.M * 1e6, 0.8 * np.abs(s.f[q, 4]).max())
        self.assertEqual(x.civata, "4M20")
        self.assertAlmostEqual(x.N, 0.0, delta=12)

    def test_oran_yukle_artar(self):
        a, b = (self.coz(q)[3][0][0].oran for q in (5.0, 10.0))
        self.assertGreater(b / a, 1.7)

    def test_kaynak_yoksa_soylenir(self):
        L = self.coz(s1=0, s2=0)[3][0]
        self.assertTrue(all("kaynağa bakılmadı" in x.notlar[0] for x in L))

    def test_sinif_yoksa_bos(self):
        M, h, s, _ = self.coz()
        self.assertEqual(birlesimler(M, h, s, None), ([], {}))


if __name__ == "__main__":
    unittest.main()
