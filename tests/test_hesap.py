"""2. asama: yuk, birlesim, cozum. Beklenen degerler elle/kapali formulle."""
import math
import unittest

import numpy as np

from ferrostatik import analiz as an
from ferrostatik.codes import tr
from ferrostatik.solver.cerceve import Cerceve, E_, Oynak, cqc
from ferrostatik.solver.kesit import Kesit, cokgenden

K = Kesit(A=5000.0, Iy=4e7, Iz=1e7, It=1e6, Wply=1, Wplz=1, h=200, b=200, tw=6, tf=10, tahmini=False)


def kiris(serbest=((4, 5), (10, 11)), L=6000.0, n=1, yon=(1, 0, 0)):
    x = np.linspace(0, L, n + 1)[:, None] * np.array(yon, float)
    C = Cerceve(x)
    for q in range(n):
        C.eleman(q, q + 1, K, [0, 0, 1] if yon[2] == 0 else [1, 0, 0], (serbest[0] if q == 0 else ()) + (serbest[1] if q == n - 1 else ()))
    C.mesnet(0)
    C.mesnet(n)
    return C


class Cubuk(unittest.TestCase):
    def sonuc(self, C, W):
        s = an.Sonuc.__new__(an.Sonuc)
        s.C, s.Y, s.birlesim, s.deprem = C, an.Yukleme({"G": W}, {}), [("G", {"G": 1.0}, False)], None
        u, R = C.coz(C.yuk(W))
        s.u, s.f = u, C.kuvvet(u, W[:, :, None])
        C.meta = [(str(q), 0, 1) for q in range(len(C.el))]
        return s

    def test_yayili_yuk(self):
        L, w = 6000.0, 10.0
        for ek, uc, orta, seh in (("basit", ((4, 5), (10, 11)), 8, 5 / 384), ("ankastre", ((), ()), 12, 1 / 384)):
            for e, I in ((2, K.Iy), (1, K.Iz)):
                C = kiris(uc)
                W = np.zeros((1, 3))
                W[0, e] = -w
                s = self.sonuc(C, W)
                z = an.cubuk_zarfi(s)["0"]["My" if e == 2 else "Mz"][0]
                self.assertAlmostEqual(z, w * L * L / orta / 1e6, 6, ek)
                d = np.abs(an.sekil(s, s.u[:, 0], W)[0, 3, e])
                self.assertAlmostEqual(d, seh * w * L**4 / E_ / I, 6, ek)

    def test_bir_ucu_mafsalli(self):
        s = self.sonuc(kiris(((), (10, 11))), np.array([[0, 0, -10.0]]))
        self.assertAlmostEqual(abs(s.f[0, 4, 0]), 10 * 6000**2 / 8, 3)
        self.assertAlmostEqual(abs(s.f[0, 2, 0]), 5 / 8 * 60000, 3)

    def test_burkulma_yuku(self):
        """P-Delta: iki ucu mafsalli cubuk Euler yukunun altinda ayakta, ustunde oynak."""
        L = 6000.0
        C = Cerceve(np.linspace([0, 0, 0], [0, 0, L], 9))
        for q in range(8):
            C.eleman(q, q + 1, K, [1, 0, 0])
        C.mesnet(0, (0, 1, 2, 5))
        C.mesnet(8, (0, 1))
        P = math.pi**2 * E_ * K.Iz / L**2
        C.hazirla(np.full(8, -0.99 * P))
        with self.assertRaises(Oynak):
            C.hazirla(np.full(8, -1.01 * P))

    def test_diyafram(self):
        """Dort kolon + diyafram: yatay yuk altinda tum tepeler ayni oteler, rijitlik 4 * 3EI/h3."""
        h = 3000.0
        X = [[x, y, z] for z in (0, h) for x in (0, 5000) for y in (0, 4000)]
        C = Cerceve(X)
        for q in range(4):
            C.eleman(q, q + 4, K, [1, 0, 0])
            C.mesnet(q)
        C.diyafram = [[4, 5, 6, 7]]
        F = np.zeros(48)
        F[24] = F[30] = 5000.0                                # iki kolona, simetrik degil ama burulma yaratacak sekilde
        F[36] = F[42] = 5000.0
        u, R = C.coz(F)
        self.assertAlmostEqual(u[24, 0], 20000 / (4 * 3 * E_ * K.Iy / h**3), 6)
        self.assertAlmostEqual(np.ptp(u[[24, 30, 36, 42], 0]), 0, 9)

    def test_mod(self):
        """Tek kutleli konsol: T = 2 pi sqrt(m h3 / 3EI)."""
        h, m = 3000.0, 5.0
        C = Cerceve([[0, 0, 0], [0, 0, h]])
        C.eleman(0, 1, K, [1, 0, 0])
        C.mesnet(0)
        C.hazirla()
        T, _, _, o = C.modlar(np.array([0, m]))
        b = sorted(2 * math.pi * math.sqrt(m * h**3 / 3 / E_ / I) for I in (K.Iy, K.Iz))
        np.testing.assert_allclose(sorted(T), b, rtol=1e-9)
        np.testing.assert_allclose(o.sum(1), 1, rtol=1e-9)

    def test_kesit_cokgen(self):
        d = [[0, 0], [100, 0], [100, 200], [0, 200]]
        i = [[10, 10], [90, 10], [90, 190], [10, 190]]
        A, Iy, Iz, Wy, Wz = cokgenden([d, i])
        self.assertAlmostEqual(A, 100 * 200 - 80 * 180, 6)
        self.assertAlmostEqual(Iy, (100 * 200**3 - 80 * 180**3) / 12, 3)
        self.assertAlmostEqual(Iz, (200 * 100**3 - 180 * 80**3) / 12, 3)
        self.assertAlmostEqual(Wy, (100 * 200**2 - 80 * 180**2) / 4, 2)
        self.assertAlmostEqual(Wz, (200 * 100**2 - 180 * 80**2) / 4, 2)


class Yonetmelik(unittest.TestCase):
    def test_spektrum(self):
        s = tr.Spektrum(1.0, 0.3, "ZC")                       # FS 1.2, F1 1.5
        self.assertAlmostEqual(s.SDS, 1.2)
        self.assertAlmostEqual(s.SD1, 0.45)
        self.assertAlmostEqual(s.TB, 0.375)
        self.assertAlmostEqual(s.Sae(0), 0.48)
        self.assertAlmostEqual(s.Sae(0.2), 1.2)
        self.assertAlmostEqual(s.Sae(1.0), 0.45)
        self.assertAlmostEqual(s.Sae(12.0), 0.45 * 6 / 144)
        self.assertAlmostEqual(s.Ra(1.0, 8, 3, 1), 8)
        self.assertAlmostEqual(s.Ra(0, 8, 3, 1), 3)

    def test_ara_deger(self):
        self.assertAlmostEqual(tr.Spektrum(0.375, 0.15, "ZE").Fs, 2.05)
        self.assertAlmostEqual(tr.Spektrum(0.375, 0.15, "ZE").F1, 3.75)

    def test_ruzgar(self):
        """vb 28, arazi II, z 10: kr .19, cr 1.0067, Iv .1887 -> qp = (1+7*.1887)*.5*1.25*28.19^2 = 1.153"""
        self.assertAlmostEqual(tr.qp(28, "II – Tarla, seyrek engel", 10), 1.153, 2)
        self.assertEqual(tr.qp(28, "III – Köy, kasaba, orman", 2), tr.qp(28, "III – Köy, kasaba, orman", 5))

    def test_duz_cati(self):
        """Cizelge 7.2 (5 dereceden az): H -0.7; Cizelge 7.4a (15 derece): -0.3 / -0.4."""
        self.assertEqual(tr.cpe_cati(3), (-0.7, -0.7))
        self.assertEqual(tr.cpe_cati(15), (-0.3, -0.4))

    def test_birlesim(self):
        b = {a: k for a, k, _ in tr.birlesimler({"G", "Q", "S"}, 1.0)}
        self.assertEqual(b["1.2G + 1.6Q + 0.5S"], {"G": 1.2, "Q": 1.6, "S": 0.5})
        self.assertAlmostEqual(b["1.2G + Q + 0.2S + Ex + 0.3Ey"]["G"], 1.4)
        self.assertAlmostEqual(b["0.9G + 0.3Ex + Ey"]["G"], 0.7)

    def test_cqc(self):
        r = cqc(np.array([0.5, 0.5, 0.1]))
        self.assertAlmostEqual(r[0, 1], 1)
        self.assertLess(r[0, 2], 0.01)
        np.testing.assert_allclose(r, r.T, rtol=1e-12)


class Alan(unittest.TestCase):
    def test_kademe(self):
        """5 derece cati, saçakta 900 mm asagida sundurma asigi: normal kendi yuzeyinde kalir, alan plan alanidir."""
        from types import SimpleNamespace as N
        from ferrostatik.loads.alan import Bolge, _dagit
        t = math.tan(math.radians(5))
        n = np.array([-math.sin(math.radians(5)), 0, math.cos(math.radians(5))])
        cs = {}
        for k, (x, z) in enumerate([(-700, -900), (0, 0), (1200, 1200 * t), (2400, 2400 * t)]):
            a, b = np.array([x, 0.0, z]), np.array([x, 6000.0, z])
            cs[str(k)] = N(id=str(k), a=a, b=b, L=6000.0, yon=np.array([0, 1.0, 0]), yerel=n)
        b = Bolge("cati", "cati", "", list(cs))
        _dagit(N(cubuklar=cs), b)
        self.assertAlmostEqual(b.alan, 3.1 * 6, 6)
        for l in b.pay.values():
            for *_, nor in l:
                np.testing.assert_allclose(nor, n, atol=1e-9)


class Tekla(unittest.TestCase):
    def test_baslik(self):
        from ferrostatik.tekla.servis import baslik_yolu
        self.assertEqual(baslik_yolu("Tekla Structures - C:\\a b\\1234-5 REV-7  - View 1 - 3d"), "C:\\a b\\1234-5 REV-7")
        self.assertEqual(baslik_yolu("Tekla Structures"), "")


class Paylasim(unittest.TestCase):
    def test_dosya(self):
        """Kaydet -> baska bilgisayarda ac: secim ve yuk ayni, yol yok, var olan projeye dokunulmaz."""
        import tempfile
        import zipfile
        from pathlib import Path
        from ferrostatik.model import paylas, proje
        from tests.test_hepsi import Yapay
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "a").mkdir()
            Yapay().yaz(t / "a")
            p = proje.Proje(t / "a")
            p.uc_sec("b", 0, "mafsal")
            p.yukler["cati"]["s"] = 0.75
            p.yuk_yaz()
            paylas.kaydet(p, t / "x.fstatik")
            self.assertNotIn(b"C:\\\\T", zipfile.ZipFile(t / "x.fstatik").read("model.jsonl"))
            d1, d2 = paylas.ac(t / "x.fstatik", t / "depo"), paylas.ac(t / "x.fstatik", t / "depo")
            self.assertNotEqual(d1, d2)
            q = proje.Proje(d1)
            self.assertEqual((q.kararlar, q.yukler), (p.kararlar, p.yukler))
            self.assertEqual(q.model.cubuklar["b"].uc[0], "mafsal")
            (t / "kotu.fstatik").write_bytes(b"abc")
            with self.assertRaises(ValueError):
                paylas.ac(t / "kotu.fstatik", t / "depo")
            with zipfile.ZipFile(t / "kotu2.fstatik", "w") as z:
                z.writestr("ferrostatik.json", '{"bicim": 1, "ad": "../../x"}')
                for a in paylas.DOSYA:
                    z.writestr(a, "bozuk")
            with self.assertRaises(ValueError):
                paylas.ac(t / "kotu2.fstatik", t / "depo")
            self.assertEqual(len(list((t / "depo").iterdir())), 2)


class Akis(unittest.TestCase):
    """Yapay cerceve uzerinde uctan uca."""

    def setUp(self):
        from tests.test_hepsi import Yapay
        self.y = Yapay

    def test_uctan_uca(self):
        """Portal kirisine 1000 N/m = 1 N/mm: tepki = zati agirlik + yuk, sonuc dosyaya da yazilir."""
        import tempfile
        from pathlib import Path
        from ferrostatik.export import s2k
        from ferrostatik.model.kur import kur
        from ferrostatik.model.oku import oku
        with tempfile.TemporaryDirectory() as d:
            h = oku(self.y().yaz(d))
            M = kur(h)
            y = an.bos_yuk()
            y["ruzgar"]["var"] = y["deprem"]["var"] = False
            y["cati"] = {"g": 0, "s": 0, "qr": 0}
            y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 1.0, "yon": "-Z", "yer": 0.5},
                       {"cubuk": "b", "durum": "W+X", "tur": "tekil", "deger": 10.0, "yon": "+X", "yer": 0.0}]
            s = an.analiz(M, h, y)
            L = sum(s.C.L[q] for q, (i, _, _) in enumerate(s.C.meta) if i == "b") / 1000
            self.assertAlmostEqual(s.durum_R["Q"][2], L, 6)
            self.assertAlmostEqual(s.durum_R["W+X"][0], -10, 6)
            z = an.mesnet_zarfi(s)
            self.assertEqual(len(z), 2)
            self.assertGreater(an.cubuk_zarfi(s)["b"]["My"][0], 0)
            s2k.yaz(Path(d) / "a.s2k", M, s.C, s.Y, s.birlesim)
            self.assertIn("END TABLE DATA", (Path(d) / "a.s2k").read_text(encoding="cp1254"))

    def test_eksik_bilgi_analizi_durdurur(self):
        self.assertIn("Deprem: SS", an.eksikler(an.bos_yuk(), []))
        self.assertIn("Rüzgâr hızı", an.eksikler(an.bos_yuk(), []))
        y = an.bos_yuk()
        y["ruzgar"]["vb"] = 20.0
        self.assertTrue(any("28" in e for e in an.eksikler(y, [])))


if __name__ == "__main__":
    unittest.main()
