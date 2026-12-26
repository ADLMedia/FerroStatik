"""3. asama: kesit dayanimlari ve burkulma boylari. Beklenen degerler elle hesap ya da yayimlanmis tablo."""
import math
import tempfile
import unittest

import numpy as np

from ferrostatik.model import guse
from ferrostatik.solver.kesit import Kesit
from ferrostatik import analiz as an
from ferrostatik.codes import celik
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from ferrostatik.tahkik import Boylar, tahkik
from tests.test_hepsi import Yapay

W14X90 = {"type": "I", "HEIGHT": 356, "WIDTH": 368.3, "P_WEB_THICKNESS": 11.2, "P_FLANGE_THICKNESS": 18.0, "P_ROUNDING_RADIUS_1": 15, "P_CROSS_SECTION_AREA": 17097,
          "P_MOMENT_OF_INERTIA_X": 4.158e8, "P_MOMENT_OF_INERTIA_Y": 1.507e8, "P_TORSIONAL_CONSTANT": 1.69e6, "P_PLASTIC_MODULUS_X": 2.573e6, "P_PLASTIC_MODULUS_Y": 1.239e6}
IPE300 = {"type": "I", "HEIGHT": 300, "WIDTH": 150, "P_WEB_THICKNESS": 7.1, "P_FLANGE_THICKNESS": 10.7, "P_ROUNDING_RADIUS_1": 15}
ek = lambda s: celik.enkesit(s)[0]


class Dayanim(unittest.TestCase):
    def test_malzeme(self):
        for m, t, f in (("S235JR", 10, 235), ("S355J2+N", 50, 335), ("St37-2", 5, 235), ("ST 52", 5, 355), ("S275JR", 40, 275)):
            self.assertEqual(celik.akma(m, t), f, m)
        for m in ("C25/30", "", "S2355", "S235JR", "Alu"):
            self.assertIsNone(celik.akma(m, 100))
        self.assertIsNone(celik.akma("C25/30", 10))

    def test_kolon(self):
        """L/i = 100, Fy 235: Fe = 197.4, Fcr = .658^(1.1905)*235 = 142.8."""
        e = ek(IPE300)
        P, lam = celik.basinc(e, 235, e.iy, 100 * e.iz)
        self.assertAlmostEqual(lam, 100, 6)
        self.assertAlmostEqual(P / (0.9 * 142.8 * e.k.A), 1, 3)
        P, _ = celik.basinc(e, 235, 1, 200 * e.iz)            # elastik: .877 * 49.35
        self.assertAlmostEqual(P / (0.9 * 0.877 * 49.348 * e.k.A), 1, 4)

    def test_aisc_ornegi(self):
        """W14X90, Fy 50 ksi, KLy = 15 ft: AISC Tablo 4-1 phiPn = 1000 kip (4448 kN)."""
        P, _ = celik.basinc(ek(W14X90), 344.7, 15 * 304.8, 15 * 304.8)
        self.assertAlmostEqual(P / 4.448e6, 1, delta=0.01)

    def test_yanal_burulma(self):
        """W18X50, Fy 50 ksi: AISC Tablo 3-2 Lp 5.83 ft, Lr 16.9 ft, phiMpx 379 kip.ft, phiMrx (0.7FySx) 233 kip.ft."""
        s = {"type": "I", "HEIGHT": 457.2, "WIDTH": 190.5, "P_WEB_THICKNESS": 9.02, "P_FLANGE_THICKNESS": 14.48, "P_ROUNDING_RADIUS_1": 10, "P_CROSS_SECTION_AREA": 9484,
             "P_MOMENT_OF_INERTIA_X": 3.33e8, "P_MOMENT_OF_INERTIA_Y": 1.669e7, "P_TORSIONAL_CONSTANT": 5.16e5, "P_PLASTIC_MODULUS_X": 1.655e6, "P_PLASTIC_MODULUS_Y": 2.72e5}
        e, k = ek(s), 1.35582e6
        self.assertAlmostEqual(celik.egilme_y(e, 344.7, 5.8 * 304.8) / (379 * k), 1, delta=0.01)
        self.assertAlmostEqual(celik.egilme_y(e, 344.7, 16.9 * 304.8) / (233 * k), 1, delta=0.015)
        self.assertLess(celik.egilme_y(e, 344.7, 30 * 304.8), 0.6 * 233 * k)

    def test_kutu(self):
        """80x80x4: t = 3.72, kompakt; Mp = Fy * Wpl, burkulma iki yonde ayni."""
        e = ek({"type": "M", "HEIGHT": 80, "WIDTH": 80, "P_PLATE_THICKNESS": 4})
        W = (80**3 - (80 - 7.44) ** 3) / 4
        self.assertAlmostEqual(celik.egilme_y(e, 235, 9000) / (0.9 * 235 * W), 1, 6)
        self.assertEqual(celik.basinc(e, 235, 3000, 1000), celik.basinc(e, 235, 1000, 3000))
        ince = ek({"type": "M", "HEIGHT": 100, "WIDTH": 100, "P_PLATE_THICKNESS": 2})   # b/t = 50.8 > 40.8: narin
        self.assertLess(celik.etkin_alan(ince, 235, 235), 0.95 * ince.k.A)

    def test_korniyer(self):
        """L60x60x6: imin = 11.7 mm (tablo); köşe yuvarlağı sayılmadığından biraz küçük çıkar (güvenli taraf). Orgu elemani L/ia = 100: Lc/i = 32 + 125 = 157."""
        e = ek({"type": "L", "HEIGHT": 60, "WIDTH": 60, "P_PLATE_THICKNESS": 6, "P_CROSS_SECTION_AREA": 691, "P_MOMENT_OF_INERTIA_X": 2.279e5, "P_MOMENT_OF_INERTIA_Y": 2.279e5, "P_TORSIONAL_CONSTANT": 8300})
        self.assertTrue(11.2 < e.imin <= 11.7)
        self.assertAlmostEqual(celik.basinc(e, 235, 100 * e.iy, 100 * e.iy, True)[1], 157, 6)

    def test_u_eksenleri(self):
        """UPN200: kayma merkezi - agirlik merkezi 39.4 mm (tablo ym = 3.94 cm), carpilma 9070 cm6. Baslik egimi sayilmadigindan x0 biraz buyuk (guvenli taraf)."""
        e = ek({"type": "U", "HEIGHT": 200, "WIDTH": 75, "P_WEB_THICKNESS": 8.5, "P_FLANGE_THICKNESS": 11.5, "P_CROSS_SECTION_AREA": 3220, "P_MOMENT_OF_INERTIA_X": 1.91e7, "P_MOMENT_OF_INERTIA_Y": 1.48e6})
        self.assertTrue(39.4 <= e.x0 < 45)
        self.assertAlmostEqual(e.Cw / 9.07e9, 1, delta=0.05)

    def test_kapsam_disi(self):
        self.assertIsNone(celik.enkesit({"type": "C", "HEIGHT": 200, "WIDTH": 80, "P_PLATE_THICKNESS": 2})[0])
        self.assertIsNone(celik.enkesit({"type": "I", "HEIGHT": 200})[0])


class Portal(unittest.TestCase):
    """Yapay cerceve: 6 m IPE300 kiris, HEA200 kolonlar."""

    def coz(self, yon="-Z", deger=10.0, asik=(), boy=None, **k):
        y = Yapay(levha=160, **k)
        for j, (x, z) in enumerate(asik):                     # kirise oturan enine cubuk: z eksene gore yukseklik
            for s in (1, -1):
                y.parca(f"a{j}{s}", "ASIK", "HEA200", [x, 0, 3700 + z], [x, s * 3000, 3700 + z], [0, 0, 1], ([x - 100, min(0, s * 3000), 3605 + z], [x + 100, max(0, s * 3000), 3795 + z]))
                y.kaynak("b", f"a{j}{s}")
                y.parca(f"ak{j}{s}", "KOLON", "HEA200", [x, s * 3000, 0], [x, s * 3000, 3700 + z], [1, 0, 0], ([x - 95, s * 3000 - 100, 0], [x + 95, s * 3000 + 100, 3700 + z]))
                y.parca(f"at{j}{s}", "BASEPLATE", "PL", None, None, None, ([x - 200, s * 3000 - 200, -20], [x + 200, s * 3000 + 200, 0]), f"ak{j}{s}")
                y.parca(f"an{j}{s}", "ANCHOR ROD", "D20", [x, s * 3000 + 100, -500], [x, s * 3000 + 100, 50], [1, 0, 0], ([x - 10, s * 3000 + 90, -500], [x + 10, s * 3000 + 110, 50]))
                y.kaynak(f"ak{j}{s}", f"at{j}{s}")
                y.kaynak(f"ak{j}{s}", f"a{j}{s}")
                y.r.append({"k": "bolt", "id": f"ab{j}{s}", "std": "A", "d": 20, "real": False, "parts": [f"at{j}{s}", f"an{j}{s}"], "pos": [[x, s * 3000 + 100, 0]], "dir": [0, 0, 1], "fc": ""})
        with tempfile.TemporaryDirectory() as d:
            h = oku(y.yaz(d))
        M, q = kur(h), an.bos_yuk()
        q["ruzgar"]["var"] = q["deprem"]["var"] = False
        q["cati"] = {"g": 0, "s": 0, "qr": 0}
        q["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": deger, "yon": yon, "yer": 0.5}]
        s = an.analiz(M, h, q)
        return M, h, s, tahkik(M, h, s, boy)

    def test_basit_kiris(self):
        """Mafsalli kiris: M = (1.2g + 1.6q) L2/8, oran = M / Md (N ihmal)."""
        M, h, s, T = self.coz()
        b = T["b"]
        L = b.boy[0]
        self.assertAlmostEqual(L, 6000, delta=1)
        self.assertEqual(b.boy[2], L)
        g = next(-s.Y.W["G"][q, 2] for q, (i, _, _) in enumerate(s.C.meta) if i == "b")
        self.assertAlmostEqual(b.My / ((1.2 * g + 16) * L**2 / 8 / 1e6), 1, delta=0.01)
        self.assertAlmostEqual(b.oran / (b.My / b.Mc), 1, delta=0.03)
        lt, diger = celik.egilme_parca(ek(h.secs["IPE300"]), 235, L)
        self.assertAlmostEqual(b.Cb, 12.5 / 11, 4)            # yayili yuk: moment ceyrekte 3/4 -> 1.136
        self.assertAlmostEqual(b.Mc * 1e6 / min(b.Cb * lt, diger), 1, 4)
        self.assertEqual(celik.egilme_y(ek(h.secs["IPE300"]), 235, L), min(lt, diger))

    def test_ust_basligi_tutan_asik(self):
        """Ustte duran asik yalniz asagi yukte ise yarar; yukari emmede alt baslik serbest kalir."""
        M, h, *_ = self.coz()
        for z, ust, alt in ((0, True, True), (240, True, False), (-240, False, True)):
            M, h, s, T = self.coz(asik=[(3000, z)])
            c = M.cubuklar["b"]
            n = min((n for _, n in c.dugum), key=lambda n: abs(M.dugumler[n][0] - 3000))
            t = Boylar(M, h)._tutan(c, n)
            self.assertTrue(t[1])
            self.assertEqual((bool(t[2]), bool(t[3])), (ust, alt), z)

    def test_elle_boy(self):
        a, b = self.coz()[3]["b"], self.coz(boy={"b": {"b": 1500.0}})[3]["b"]
        self.assertLess(b.oran, a.oran)
        self.assertEqual(b.boy[2], 1500)
        self.assertTrue(b.notlar)

    def test_genel_analiz_cerceveyi_bozmaz(self):
        """Azaltilmis rijitlik cozumunden sonra ekrandaki kuvvetler eski rijitlige gore kalir; fiktif yuk kolona moment verir."""
        M, h, s, T = self.coz()
        np.testing.assert_allclose(s.C.kuvvet(s.u[:, 0], sum(v * s.Y.W[a] for a, v in s.birlesim[0][1].items() if a in s.Y.W)), s.f[:, :, 0], atol=1e-3)
        self.assertGreater(s.t2["ek"].max(), 0)
        self.assertLess(s.t2["b2"], 1.7)
        self.assertGreater(T["k0"].oran, 0)

    def test_taninmayan_malzeme(self):
        y = Yapay()
        for r in y.r:
            if r.get("id") == "b":
                r["m"] = "XYZ"
        with tempfile.TemporaryDirectory() as d:
            h = oku(y.yaz(d))
        M, q = kur(h), an.bos_yuk()
        q["ruzgar"]["var"] = q["deprem"]["var"] = False
        q["cati"] = {"g": 0, "s": 0, "qr": 0}
        T = tahkik(M, h, an.analiz(M, h, q))
        self.assertIsNone(T["b"].oran)
        self.assertIn("XYZ", T["b"].neden)

class Guse(unittest.TestCase):
    """HEB220 ucunda PL8 govde + PL12*160 baslikli, 332 mm'den 0'a inen guse."""

    def kur(self, baslik=True):
        from types import SimpleNamespace as N
        c = N(id="k", a=np.array([100.0, 50, 3000]), yon=np.array([1.0, 0, 0]), yerel=np.array([0, 0, 1.0]), L=6000.0, tur="kiris", profil="P", asil="P")

        def levha(ks, y):                                    # ks: xz duzleminde cokgen, y: yari genislik
            on, ar = ([[100 + u, 50 + v, 3000 + w] for u, w in ks] for v in (y, -y))
            return {"m": "S235JR", "main": "k", "f": [[on], [ar]]}
        P = {"k": {"m": "S235JR", "main": "k", "f": []}, "g": levha([(20, -110), (740, -110), (20, -430)], 4)}
        if baslik:
            P["b"] = levha([(20, -430), (740, -110), (740, -123), (20, -443)], 80)
        return c, guse.guseler(N(cubuklar={"k": c}), N(parts=P, welds=[], secs={"P": {"type": "I", "HEIGHT": 220, "WIDTH": 220}}))

    def test_bulma(self):
        c, G = self.kur()
        g, = G["k"]
        self.assertEqual((g.yon, g.tw, g.b), (-1, 8.0, 160.0))
        self.assertAlmostEqual(g.t, 12, delta=0.5)
        self.assertAlmostEqual(g.derinlik(0), 332.6, delta=2)   # alin levhasi boslugunda da surer
        self.assertEqual(g.derinlik(1000), 0)
        self.assertEqual(self.kur(baslik=False)[1], {})      # yalniz berkitme levhasi guse degil

    def test_dayanim(self):
        """Paralel eksen ve alan esitligiyle elle: IPB220 + 320x8 + 160x12."""
        k = Kesit(9100, 8.091e7, 2.843e7, 7.66e5, 8.27e5, 3.94e5, 220, 220, 9.5, 16)
        g = guse.Guse(np.array([0.0, 700]), np.array([332.0, 0]), -1, 8.0, 160.0, 12.0, "S235JR")
        I, W = guse.kesit(k, g, 0)
        o = (2560 * 270 + 1920 * 436) / (9100 + 2560 + 1920)
        el = 8.091e7 + 9100 * o**2 + 8 * 320**3 / 12 + 2560 * (270 - o) ** 2 + 160 * 12**3 / 12 + 1920 * (436 - o) ** 2
        self.assertAlmostEqual(I / el, 1, delta=1e-6)
        self.assertAlmostEqual(W / (el / (442 - o)), 1, delta=1e-6)
        self.assertGreater(guse.plastik(k, g, 0), W)
        self.assertAlmostEqual(guse.plastik(k, guse.Guse(g.x, g.d, -1, 1e-9, 1e-9, 12.0, "S235JR"), 0) / k.Wply, 1, delta=0.02)
        self.assertEqual(guse.kesit(k, g, 900)[0], k.Iy)

if __name__ == "__main__":
    unittest.main()
