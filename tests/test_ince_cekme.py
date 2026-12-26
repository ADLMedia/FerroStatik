"""Soguk sekillendirilmis C profil (TS EN 1993-1-3), yalniz cekmeye calisan caprazlar, onayli projedeki stud'lar."""
import re
import unittest
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np

from ferrostatik import analiz as an, kompozit, tahkik as tk
from ferrostatik.cekme import Cekme, x_caprazlar
from ferrostatik.codes import celik, ince
from ferrostatik.solver.cerceve import Cerceve
from ferrostatik.solver.kesit import Kesit
from tests.test_ek import D, IPE200
from tests.test_hepsi import Yapay
from tests.test_tahkik import Portal

KOLON = Kesit(7808, 8.091e7, 2.843e7, 5e5, 6e5, 3e5, 230, 240, 7.5, 12)
LAMA = Kesit(800, 4e5, 4e3, 1e4, 1e3, 1e3, 80, 10, 10, 10)


class Ince(unittest.TestCase):
    k = ince.kesit(200, 80, 20, 2, 235)[0]

    def test_yayimlanmis_ornek(self):
        """Universite de Liege teknik notu, dudakli C: xd 0.538, be2 29.27, Ieff 3 527 426 mm4, Weff 24 684.5 mm3."""
        k, _ = ince.kesit(239.4, 64, 17.67, 1.43, 424.44, 208192)
        self.assertAlmostEqual(k.ara["xd"], 0.538, delta=0.002)
        self.assertAlmostEqual(k.ara["be2"], 29.27, delta=0.1)
        self.assertAlmostEqual(k.ara["ce"], 16.96, delta=0.01)
        self.assertAlmostEqual(k.ara["Ie"] / 3527426, 1, delta=0.003)
        self.assertAlmostEqual(k.Weff / 24684.5, 1, delta=0.004)

    def test_kayma_merkezi_ve_carpilma(self):
        """Dudakli C icin kapali formuller (orta cizgi olculeri)."""
        a, b, c, t = 198, 78, 19, 2
        n = a**3 + 6 * a * a * b + c * (8 * c * c - 12 * a * c + 6 * a * a)
        self.assertAlmostEqual(self.k.es, b * (3 * a * a * b + c * (6 * a * a - 8 * c * c)) / n, 6)
        Iw = a * a * b * b * t / 12 * (2 * a**3 * b + 3 * a * a * b * b + 48 * c**4 + 112 * b * c**3 + 8 * a * c**3 + 48 * a * b * c * c + 12 * a * a * c * c + 12 * a * a * b * c + 6 * a**3 * c)
        self.assertAlmostEqual(self.k.Iw / (Iw / (6 * a * a * b + (a + 2 * c) ** 3 - 24 * a * c * c)), 1, 9)

    def test_dudak(self):
        self.assertAlmostEqual(ince.dudak(200, 80, 2, self.k.A), 20, 9)

    def test_sinirlar(self):
        self.assertIsNone(ince.kesit(200, 130, 20, 2, 235)[0])
        self.assertIsNone(ince.kesit(200, 80, 60, 2, 235)[0])
        kalin = ince.kesit(100, 50, 15, 5, 235)[0]            # kalin sac: etkin = brut
        self.assertAlmostEqual(kalin.Aeff, kalin.A, 6)
        self.assertAlmostEqual(kalin.Weff / kalin.Wy, 1, delta=0.005)

    def test_dayanimlar(self):
        k = self.k
        tam = 0.9 * 235 * k.Weff
        self.assertLess(ince.egilme_serbest(k, 6000, True), ince.egilme_serbest(k, 6000, False))
        self.assertAlmostEqual(ince.egilme_serbest(k, 100, False) / tam, 1, 6)
        self.assertLess(ince.basinc(k, 6000, 6000, 6000), ince.basinc(k, 6000, 2000, 2000))
        N = np.pi**2 * k.E * k.Iz / 9e6                       # yuk kayma merkezinde: bilinen Mcr = sqrt(N (G It + N Iw / Iz))
        Mcr = np.sqrt(N * (celik.G * k.It + N * k.Iw / k.Iz))
        lam = np.sqrt(235 * k.Weff / Mcr)
        f = 0.5 * (1 + 0.34 * (lam - 0.2) + lam**2)
        self.assertAlmostEqual(ince.egilme_serbest(k, 3000, False) / tam / min(1, 1 / (f + np.sqrt(f * f - lam**2))), 1, 6)

    def test_serbest_baslik(self):
        """Kaplamanin donme rijitligi arttikca serbest baslik daha az burkulur; yay yokken Denk. 10.9 lfz = 0.694 La verir."""
        x = [ince.kaldirma(self.k, ince.serbest_baslik(self.k, cd), 6000) for cd in (0, 200, 800)]
        self.assertTrue(x[0][0] < x[1][0] < x[2][0])
        self.assertEqual(x[0][1], 1.0)
        s = ince.serbest_baslik(self.k, 0)
        lam = 0.694 * 6000 / s.i / (np.pi * np.sqrt(self.k.E / 235))
        f = 0.5 * (1 + 0.34 * (lam - 0.4) + 0.75 * lam**2)
        self.assertAlmostEqual(x[0][0], min(1 / (f + np.sqrt(f * f - 0.75 * lam**2)), 1 / lam**2), 9)


class ZKesit(unittest.TestCase):
    k = ince.kesit(200, 70, 20, 2, 235, z=True)[0]

    def test_kesit(self):
        """Ayni olculu C ile ayni A, Iy, Weff; Iz tek tek dikdortgenlerden; kh0 = Iyz / 2Iy (Sekil 10.3a)."""
        c, k = ince.kesit(200, 70, 20, 2, 235)[0], self.k
        for a in ("A", "Iy", "Weff", "Aeff"):
            self.assertAlmostEqual(getattr(k, a) / getattr(c, a), 1, 9)
        B, D, H = 68, 19, 198
        self.assertAlmostEqual(k.Iz / (2 * 2 * (B**3 / 3 + D * B**2)), 1, 9)
        self.assertEqual(k.eN, 0)
        Iyz = 2 * 2 * (B * B / 2 * H / 2 + D * B * (H / 2 - D / 2))
        s = ince.serbest_baslik(k, 0)
        self.assertAlmostEqual(s.kh0 / (Iyz / 2 / k.Iy), 1, delta=0.08)    # formul dis olculerle, Iyz orta cizgiyle
        self.assertAlmostEqual(s.kh, max(abs(s.kh0 - 17.5 / 200), abs(s.kh0 - 52.5 / 200)), 9)

    def test_tekla_adi(self):
        """Tekla somuna ve panele de "Z" der; yalniz olculeri tutan Z asik taninir."""
        A = self.k.A
        x, y, z = (0, 6000), (-69, 69), (0, 200)
        f = [[[[a, b, c] for a in x for b in y for c in z]]]
        h = NS(parts={"a": {"p": "Z20020", "f": f, "cl": [[0, 0, 0], [6000, 0, 0]], "ay": [0, 0, 1]}}, secs={
            "ZZ200-2-20-70": {"type": "Z", "HEIGHT": 200, "WIDTH": 138, "P_CROSS_SECTION_AREA": A}, "Z20020": {"type": "Z", "HEIGHT": 200, "WIDTH": 138, "P_PLATE_THICKNESS": 2, "P_CROSS_SECTION_AREA": A},
            "NUT_M20": {"type": "Z", "HEIGHT": 30, "WIDTH": 34.6, "P_CROSS_SECTION_AREA": 779}, "PNL_L120-1000-35-2-10": {"type": "Z", "HEIGHT": 120, "WIDTH": 1035, "P_CROSS_SECTION_AREA": 119900},
            "ZZ200-2-20-90": {"type": "Z", "HEIGHT": 200, "WIDTH": 138, "P_CROSS_SECTION_AREA": A}, "CC200-2-20-70": {"type": "C", "HEIGHT": 200, "WIDTH": 70, "P_PLATE_THICKNESS": 2, "P_CROSS_SECTION_AREA": A}})
        ince.tamamla(h)
        self.assertEqual([s["type"] for s in h.secs.values()], ["ZZ", "ZZ", "Z", "Z", "Z", "C"])
        for p in ("ZZ200-2-20-70", "Z20020", "CC200-2-20-70"):
            s = h.secs[p]
            self.assertAlmostEqual(s["WIDTH"], 70, 6)
            self.assertAlmostEqual(s["P_MOMENT_OF_INERTIA_X"] / self.k.Iy, 1, 9)


class Asik(unittest.TestCase):
    """6 m basit C200x80x20x2 asik, tahkik zinciriyle."""

    def oran(self, yon, tutulu, cd=None, tip="C"):
        eski = Yapay.__init__

        def yeni(y, *a, **k):
            eski(y, *a, **k)
            k_ = ince.kesit(200, 80, 20, 2, 235, z=tip == "ZZ")[0]
            y.r = [r for r in y.r if r.get("p") != "IPE300" or r["k"] != "sec"]
            y.r.insert(1, {"k": "sec", "p": "IPE300", "type": tip, "HEIGHT": 200, "WIDTH": 80, "P_PLATE_THICKNESS": 2, "P_CROSS_SECTION_AREA": k_.A,
                           "P_MOMENT_OF_INERTIA_X": k_.Iy, "P_MOMENT_OF_INERTIA_Y": k_.Iz, "P_TORSIONAL_CONSTANT": k_.It})
        Yapay.__init__ = yeni
        try:
            with mock.patch.object(ince, "tamamla"):         # profil adi IPE300 kaldigi icin adindan taninamaz
                M, h, s, T = Portal().coz(yon=yon, deger=1.0)
        finally:
            Yapay.__init__ = eski
        if tutulu:
            s.ust_tutulu, s.cd = {"b"}, cd
            T = tk.tahkik(M, h, s)
        return T["b"]

    def test_asagi(self):
        """M = (1.2 g + 1.6 q) L2 / 8; kaplama tutuyorsa oran M / (0.9 fy Weff), tutmuyorsa daha buyuk."""
        x = self.oran("-Z", True)
        self.assertAlmostEqual(x.oran / (x.My / (0.9 * 235 * Ince.k.Weff / 1e6)), 1, delta=0.03)
        self.assertGreater(self.oran("-Z", False).oran, 1.5 * x.oran)

    def test_kaldirma(self):
        a, b, c = self.oran("-Z", True), self.oran("+Z", True), self.oran("+Z", True, 800.0)
        self.assertEqual(b.neden, "Serbest başlık burkulması")
        self.assertTrue(a.oran < c.oran < b.oran)

    def test_z(self):
        """Tutulu Z asagi yukte C ile ayni; kaldirmada kh kucuk oldugu icin C'den az zorlanir; tutulmayana sonuc verilmez."""
        self.assertAlmostEqual(self.oran("-Z", True, tip="ZZ").oran / self.oran("-Z", True).oran, 1, 2)
        z = self.oran("+Z", True, tip="ZZ")
        self.assertEqual(z.neden, "Serbest başlık burkulması")
        self.assertLess(z.oran, self.oran("+Z", True).oran)
        self.assertIsNone(self.oran("-Z", False, tip="ZZ").oran)


def panel(ikinci=True, orta=True):
    """Mafsalli kolonlu tek goz, X caprazli; orta: caprazlar kesisme noktasinda bagli."""
    X = [[0, 0, 0], [4000, 0, 0], [0, 0, 3000], [4000, 0, 3000], [2000, 0, 1500], [2000, 0, 1500]]
    C, C.meta = Cerceve(X), []

    def ekle(ad, i, j, k, y=(0, 1, 0), s=()):
        C.eleman(i, j, k, y, s)
        C.meta.append((ad, 0, 1))
    ekle("k1", 0, 2, KOLON, s=(4, 5, 10, 11)), ekle("k2", 1, 3, KOLON, s=(4, 5, 10, 11)), ekle("b", 2, 3, KOLON, s=(4, 5, 10, 11))
    ekle("a", 0, 4, LAMA, s=(4, 5)), ekle("a", 4, 3, LAMA, s=(10, 11))
    if ikinci:
        ekle("c", 2, 5, LAMA, s=(4, 5)), ekle("c", 5, 1, LAMA, s=(10, 11))
        if orta:
            C.kol = [(4, 5)]
    else:
        C.mesnet(5)
    C.mesnet(0), C.mesnet(1)
    for n in (2, 3):
        C.mesnet(n, (1, 3, 4, 5))
    C.hazirla()
    F = np.zeros((36, 3))
    F[12, 0], F[12, 1] = 1e5, -1e5                           # saga, sola, asagi
    F[[14, 20], 2] = -2e5
    return C, F


class CekmeCaprazi(unittest.TestCase):
    def test_yatay(self):
        """Butun yatay kuvvet tek caprazda: N = H / cos = 125 kN; oteki bos."""
        for orta in (True, False):
            C, F = panel(orta=orta)
            T = Cekme(C, {"a": 1, "c": -1})
            u, R, k = T.coz(F)
            f = T.kuvvet(u, k)
            N = (f[3:, 6] - f[3:, 0]) / 2
            np.testing.assert_allclose(N[:2, 0] / 125e3, 1, atol=0.01)
            np.testing.assert_allclose(N[2:, 1] / 125e3, 1, atol=0.01)
            self.assertLess(np.abs(np.r_[N[2:, 0], N[:2, 1], N[:, 2]]).max(), 500)
            t = sum(v[:3] for v in C.mesnet_tepkisi(R).values())
            np.testing.assert_allclose(t[[0, 2]], [[-1e5, 1e5, 0], [0, 0, 4e5]], atol=1)

    def test_tek_caprazla_ayni(self):
        """Basinc caprazi hic yokmus gibi: yer degistirme tek caprazli cerceveyle ayni; iki yonde calissa yarisi olurdu."""
        C, F = panel()
        T = Cekme(C, {"a": 1, "c": -1})
        u = T.coz(F)[0][12, 0]
        C1, F1 = panel(ikinci=False)
        self.assertAlmostEqual(u / C1.coz(F1)[0][12, 0], 1, delta=0.005)
        self.assertLess(C.coz(F)[0][12, 0], 0.7 * u)
        m = list(T.durumlar())
        C.hazirla(kapali=m[1])                                # -1 kapali: yalniz "a" calisir
        self.assertAlmostEqual(C.coz(F)[0][12, 0] / u, 1, delta=0.005)

    def test_x_bulma(self):
        def c(i, a, b, tur="capraz"):
            a, b = np.array(a, float), np.array(b, float)
            L = np.linalg.norm(b - a)
            return NS(id=i, a=a, b=b, L=L, yon=(b - a) / L, tur=tur, ad="")
        L = [c("a", (0, 0, 0), (4000, 0, 3000)), c("b1", (0, 50, 3000), (1950, 50, 1540)), c("b2", (2050, 50, 1460), (4000, 50, 0)), c("v", (8000, 0, 0), (9000, 0, 3000)), c("k", (0, 0, 1500), (4000, 0, 1500), "kiris")]
        X = x_caprazlar(NS(cubuklar={q.id: q for q in L}, bagsiz=set()), re.compile("capraz"))
        self.assertEqual(X, {"a": 1, "b1": -1, "b2": -1})


class OnayliStud(unittest.TestCase):
    def test_sayilir(self):
        """Detay kosullari tutmasa da gercek etkilesimle sayilir ve kosullar yazilir; stud yoksa sayilmaz."""
        e, k = celik.enkesit(IPE200)[0], {**D, "h": 100.0, "hs": 75.0, "ara": 1240.0}
        self.assertFalse(kompozit.kiris(e, 235.0, 5500, 1364, k).aktif)
        r = kompozit.kiris(e, 235.0, 5500, 1364, {**k, "onayli": True})
        self.assertTrue(r.aktif and r.n == 2 and r.etkilesim < 0.5)
        self.assertEqual(len(r.uymayan), 5)
        self.assertAlmostEqual(r.Md, 0.9 * kompozit.moment(e, 235.0, 1364, 100, 52, 30, 2 * kompozit.stud(k))[0], 3)
        self.assertFalse(kompozit.kiris(e, 235.0, 5500, 1364, {**k, "onayli": True, "ara": 3000.0}).aktif)


if __name__ == "__main__":
    unittest.main()
