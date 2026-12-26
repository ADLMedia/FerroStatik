"""Stud'lu kiris, sehim, civata, oteleme ve rapor. Beklenen degerler elle hesap."""
import csv
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ferrostatik import analiz as an
from ferrostatik import afad, kapasite, kompozit, rapor
from ferrostatik.civata import civatalar
from ferrostatik.codes import celik
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from ferrostatik.sehim import sehimler
from ferrostatik.tahkik import tahkik
from tests.test_hepsi import Yapay

IPE200 = {"type": "I", "HEIGHT": 200, "WIDTH": 100, "P_WEB_THICKNESS": 5.6, "P_FLANGE_THICKNESS": 8.5, "P_ROUNDING_RADIUS_1": 12, "P_CROSS_SECTION_AREA": 2848,
          "P_MOMENT_OF_INERTIA_X": 1.943e7, "P_MOMENT_OF_INERTIA_Y": 1.424e6, "P_TORSIONAL_CONSTANT": 6.98e4, "P_PLASTIC_MODULUS_X": 2.206e5, "P_PLASTIC_MODULUS_Y": 4.46e4}
D = {**kompozit.bos(), "var": True, "h": 120.0, "hr": 52.0, "fck": 30.0, "d": 19.0, "hs": 100.0, "ara": 400.0, "fu": 450.0}


class Studlu(unittest.TestCase):
    e = celik.enkesit(IPE200)[0]

    def test_stud(self):
        """O19, fu 450, hadve dik: 0.6 * 283.5 * 450 = 76.6 kN; sacsiz 0.75."""
        self.assertAlmostEqual(kompozit.stud(D) / 1e3, 76.55, delta=0.05)
        self.assertAlmostEqual(kompozit.stud({**D, "hr": 0.0}) / 1e3, 95.7, delta=0.1)
        self.assertAlmostEqual(kompozit.stud({**D, "sira": 2}) / kompozit.stud(D), 0.85, 6)

    def test_tam_etkilesim(self):
        """Tarafsiz eksen betonda: Mn = As Fy (h/2 + 120 - a/2)."""
        As = 2 * 850 + 183 * 5.6
        M, C = kompozit.moment(self.e, 235, 1375, 120, 52, 30, 1e9)
        a = As * 235 / (0.85 * 30 * 1375)
        self.assertAlmostEqual(C, As * 235, 3)
        self.assertAlmostEqual(M / (As * 235 * (100 + 120 - a / 2)), 1, 9)

    def test_studsuz_celige_iner(self):
        M, _ = kompozit.moment(self.e, 235, 1375, 120, 52, 30, 1e-6)
        self.assertAlmostEqual(M / (235 * (100 * 8.5 * 191.5 + 5.6 * 183**2 / 4)), 1, 6)

    def test_kismi(self):
        """C = 300 kN: celik basinc alani (As Fy - C) / 2Fy ust baslikta kalir."""
        As = 2 * 850 + 183 * 5.6
        d2 = (As * 235 - 3e5) / 2 / 235 / 100
        self.assertLess(d2, 8.5)
        a = 3e5 / (0.85 * 30 * 1375)
        el = 3e5 * (120 - a / 2 + d2 / 2) + As * 235 * (100 - d2 / 2)   # Denk. 12.18
        self.assertAlmostEqual(kompozit.moment(self.e, 235, 1375, 120, 52, 30, 3e5)[0] / el, 1, 9)

    def test_uygunluk(self):
        self.assertEqual(kompozit.uygunluk(D, 8.5), [])
        k = kompozit.kiris(self.e, 235.0, 5500, 1364, {**D, "h": 100.0, "hs": 75.0})
        self.assertFalse(k.aktif)
        self.assertTrue(any("38 mm" in m for m in k.neden) and any("50 mm" in m for m in k.neden))
        self.assertTrue(any("en çok 900" in m for m in kompozit.uygunluk({**D, "ara": 1300.0}, 8.5)))
        self.assertFalse(kompozit.kiris(self.e, 235.0, 5500, 1364, {**D, "ara": 850.0}).aktif)   # etkilesim %50 alti

    def test_kiris(self):
        k = kompozit.kiris(self.e, 235.0, 5500, 1364, D)
        self.assertTrue(k.aktif)
        self.assertEqual((k.n, k.b), (6, 1364))
        self.assertGreater(k.Md, 1.8 * celik.egilme_y(self.e, 235, 1.0))
        self.assertTrue(self.e.k.Iy < k.I2 < k.I)
        self.assertEqual(kompozit.kiris(self.e, 235.0, 5500, 1364, {**D, "dikme": True}).yapim, 0)

    def test_eksik(self):
        self.assertEqual(kompozit.eksik(kompozit.bos()), [])
        self.assertEqual(len(kompozit.eksik({**kompozit.bos(), "var": True})), 7)


class Afad(unittest.TestCase):
    M = "Deprem Yer Hareketi Düzeyi DD-2\nYerel Zemin Sınıfı ZE\nSS : Kısa periyot katsayısı\nSS = 0.496 S1 = 0.131 PGA = 0.209\nSDS = 0.850 SD1 = 0.5"

    def test_oku(self):
        self.assertEqual(afad.oku(self.M), {"duzey": 2, "ss": 0.496, "s1": 0.131, "zemin": "ZE"})
        self.assertEqual(afad.oku(self.M.replace("SS = 0.496", "S\ns = 0,496"))["ss"], 0.496)

    def test_supheliyi_reddeder(self):
        for m in (self.M.replace("DD-2", ""), self.M + " DD-3", self.M + " SS = 0.7", self.M.replace("S1 =", "S1"), self.M.replace("0.131", "0.9")):
            with self.assertRaises(afad.Okunamadi):
                afad.oku(m)

    def test_koordinat(self):
        self.assertEqual(afad.koordinat("39.9208, 32.8541"), (39.9208, 32.8541))
        self.assertEqual(afad.koordinat(" 39,9208  32,8541 "), (39.9208, 32.8541))
        for m in ("", "39.9", "32.8541, 39.9208", "51.5, 30.1", "a, b"):
            with self.assertRaises(afad.Okunamadi):
                afad.koordinat(m)

    def test_sorgula(self):
        """Ag kullanmaz: site yaniti taklit edilir (37.2 / 39.7 noktasinin gercek yaniti)."""
        Y = {"DD-2": {"level": "DD2", "ss": 0.40299999713, "s1": 0.155}, "DD-3": {"level": "DD3", "ss": 0.157, "s1": 0.064}}
        self.assertEqual(afad.sorgula(39.7, 37.2, lambda yol, **p: Y[p["level"]]), {2: {"ss": 0.403, "s1": 0.155}, 3: {"ss": 0.157, "s1": 0.064}})
        for kotu in ({}, [], {"error": "x"}, {"level": "DD1", "ss": 0.4, "s1": 0.1}, {"level": "DD2", "ss": None, "s1": 0.1}):
            with self.assertRaises(afad.Okunamadi):
                afad.sorgula(39.7, 37.2, lambda yol, **p: kotu)

    @staticmethod
    def _pdf(yol, satirlar):
        """Tek sayfalik, yerlesik yazi tipli PDF; bilgisayardaki yazi tiplerine bagli degil."""
        ic = ("BT /F1 12 Tf 40 700 Td " + " ".join(f"({m}) Tj 0 -20 Td" for m in satirlar) + " ET").encode()
        L = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(ic), ic), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
        b, yer = b"%PDF-1.4\n", []
        for n, o in enumerate(L, 1):
            yer.append(len(b))
            b += b"%d 0 obj%s endobj\n" % (n, o)
        x = len(b)
        b += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x
        Path(yol).write_bytes(b)

    def test_pdf(self):
        from PySide6.QtWidgets import QApplication       # pencereli testlerle ayni surecte calisir
        self.app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:             # reddedilen dosya da kilitli kalmamali, yoksa klasor silinemez
            self._pdf(f"{d}/a.pdf", ["Duzey DD-2", "SS = 0.496  S1 = 0.131"])
            self._pdf(f"{d}/bos.pdf", [])
            self.assertEqual(afad.oku(afad.pdf_metni(f"{d}/a.pdf"))["ss"], 0.496)
            with self.assertRaises(afad.Okunamadi):
                afad.pdf_metni(f"{d}/bos.pdf")


class Kapasite(unittest.TestCase):
    def test_bul(self):
        """a: 0.2 + q/500 -> 400; b hep yetersiz, sayilmaz; ara degerden sapan egri yeniden analizle dusurulur."""
        from types import SimpleNamespace as N
        M = N(cubuklar={"a": N(ad="K", profil="P1"), "b": N(ad="M", profil="P2")})
        r = kapasite.bul(M, None, None, None, "x", hesap=lambda q: {"a": 0.2 + q / 500, "b": 1.1})
        self.assertEqual((r.q, r.bastan, r.satir[0][3]), (400, {"b"}, 400))
        r = kapasite.bul(M, None, None, None, "x", hesap=lambda q: {"a": 0.2 + q / 500 + (0.05 if q % 250 else 0), "b": 0.5})
        self.assertTrue(350 <= r.q <= 375)
        r = kapasite.bul(M, None, None, None, "x", hesap=lambda q: {"a": 0.2, "b": 0.5})
        self.assertTrue(r.ust)


class Portal(unittest.TestCase):
    """6 m mafsalli IPE300 kiris, q = 10 kN/m; ucta 4M20 8.8, 15 mm levha."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.h = oku(Yapay(levha=160).yaz(d))
        cls.M, q = kur(cls.h), an.bos_yuk()
        q["ruzgar"]["var"] = False
        q["deprem"].update(ss=0.5, s1=0.15, zemin="ZC", Rx=4, Ry=4, Dx=2, Dy=2, I=1.0, n=0.3)
        q["cati"] = {"g": 0, "s": 0, "qr": 0}
        q["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 10.0, "yon": "-Z", "yer": 0.5}]
        cls.y, cls.s = q, an.analiz(cls.M, cls.h, q)

    def test_sehim(self):
        """5 w L^4 / 384 E I = 9.62 mm; sinir 6000/360."""
        S = sehimler(self.M, self.h, self.s)["b"]
        el = 5 * 10 * 6000**4 / 384 / 200000 / 8.356e7
        q = an.sekil(self.s, self.s.durum_u["Q"], self.s.Y.W["Q"])
        self.assertAlmostEqual(-q[[i == "b" for i, _, _ in self.s.C.meta], :, 2].min() / el, 1, delta=0.03)
        self.assertEqual(S.L, 6000)
        self.assertFalse(S.konsol)
        self.assertAlmostEqual(S.oran, S.mm / 6000 * S.sinir, 6)
        self.assertNotIn("k0", sehimler(self.M, self.h, self.s))

    def test_civata(self):
        """Kesme (1.2g + 1.6q) L/2 dort civataya; M20 8.8: 0.75 * 360 * 314.2 = 84.8 kN."""
        L, say = civatalar(self.M, self.h, self.s, "8.8")
        self.assertEqual({(x.cubuk, x.adet) for x in L}, {("b", 4)})
        self.assertAlmostEqual(L[0].dayanim, 84.82, delta=0.05)
        g = next(-self.s.Y.W["G"][q, 2] for q, (i, _, _) in enumerate(self.s.C.meta) if i == "b")
        self.assertAlmostEqual(L[0].V, (1.2 * g + 16) * 3, delta=0.5)
        self.assertAlmostEqual(L[0].oran, L[0].V / 4 / 84.82, delta=0.003)
        self.assertAlmostEqual(civatalar(self.M, self.h, self.s, "8.8", True)[0][0].dayanim / L[0].dayanim, 0.563 / 0.45, 3)
        self.assertEqual(civatalar(self.M, self.h, self.s, "5.6", True)[0][0].dayanim, civatalar(self.M, self.h, self.s, "5.6")[0][0].dayanim)
        self.assertEqual(civatalar(self.M, self.h, self.s, None)[0], [])

    def test_kolon_oteleme(self):
        d = self.s.deprem
        self.assertEqual({(i, q) for i, q, *_ in d["otele"]}, {(k, q) for k in ("k0", "k1") for q in (0, 1)})
        i, q, h, v, r = d["otele"][0]
        self.assertAlmostEqual(r, 4 * v / h, 9)               # lambda = 1, R/I = 4
        y = {**self.y, "deprem": {**self.y["deprem"], "ss3": 0.2, "s13": 0.06}}
        s = an.analiz(self.M, self.h, y)
        self.assertAlmostEqual(s.deprem["otele"][0][3], v, 6)
        self.assertLess(s.deprem["otele"][0][4], r)

    def test_D_katli_deprem(self):
        np.testing.assert_allclose(self.s.deprem_f(1, True), 2 * self.s.deprem_f(1))
        T = tahkik(self.M, self.h, self.s)
        self.assertEqual((T["k0"].D, T["b"].D), (0.0, 0.0))   # caprazsiz cercevede D katli moment istenmez (TBDY 9.4.1.3)
        from ferrostatik.tahkik import Boylar, _caprazli
        B = Boylar(self.M, self.h)
        self.assertEqual(_caprazli(self.M, B), set())
        from types import SimpleNamespace as N
        X = np.array([[0, 0, 0], [0, 0, 5600], [0, 0, 6000], [5000, 0, 0], [5000, 0, 6000], [0, 5000, 6000]], float)
        C = lambda t, *n: N(tur=t, a=X[n[0]], b=X[n[-1]], yon=(X[n[-1]] - X[n[0]]) / np.linalg.norm(X[n[-1]] - X[n[0]]), dugum=[(0, k) for k in n])
        c = {"k": C("kolon", 0, 1, 2), "x": C("capraz", 3, 1), "m": C("makas", 2, 4), "dik": C("makas", 2, 5)}
        uye = {n: [(i, n) for i, v in c.items() if n in [k for _, k in v.dugum]] for n in range(6)}
        self.assertEqual(_caprazli(N(cubuklar=c, bagsiz=set(), dugumler=X), N(capraz={"x"}, uye=uye, bul=lambda n: n)), {"k", "m"})   # capraz makasin 400 mm altinda

    def test_dogrultular_ayri(self):
        """TBDY Denk. 4.9: iki dogrultunun en buyukleri ayni birlesimde toplanmaz."""
        a, b = self.s.deprem["f"]
        ek = {e: self.s.t2["ek"][:, :, k] for k, (ad, _, e) in enumerate(self.s.birlesim) if e and ad.startswith("0.9G")}
        fk = ek[1] - ek[2]                                    # fiktif yuk iki birlesimde ayni
        np.testing.assert_allclose(fk, 0.7 * (a - b), atol=1e-6 * np.abs(a).max())

    def test_celik_agirligi(self):
        """Hesap cubuklari dugume uzasa da toplam, Tekla agirligini gecmez."""
        self.assertLessEqual(self.s.Y.bilgi["celik_kN"], sum(r["w"] for r in self.h.parts.values()) * 9.81e-3 * 1.0001)

    def test_ikinci_mertebe(self):
        """TBDY 4.9.2: teta = W * delta / (V * h) (ucgen sekil icin P-Delta carpani 1 ile 1.2 arasi); asilinca kuvvetler buyur."""
        y = {**self.y, "ek": [{**self.y["ek"][0], "deger": 45.0}]}
        s = an.analiz(self.M, self.h, y)
        C = s.C
        k = max(range(len(s.birlesim)), key=lambda k: 0 if s.birlesim[k][2] else -C.yuk(sum(v * s.Y.W[a] for a, v in s.birlesim[k][1].items() if a in s.Y.W))[2::6].sum())
        w = sum(v * s.Y.W[a] for a, v in s.birlesim[k][1].items() if a in s.Y.W)
        Fz = np.abs(C.yuk(w)[2::6])
        C.hazirla()
        F = np.zeros(6 * len(C.X))
        F[1::6] = 0.002 * Fz
        u = C.coz(F)[0][:, 0]
        p = C.parca[0]
        el = abs(u[6 * p[2] + 1] - u[6 * p[1] + 1]) / 0.002 / p[3]
        t, b = s.ikinci[1]
        self.assertTrue(0.8 * el < t < 1.3 * el, (t, el))
        self.assertAlmostEqual(b, 1.0 if t <= 0.06 else max(0.88 + 2 * t, 1), 9)
        self.assertGreater(b, 1.0)

    def test_tablo_sirasi_bool(self):
        """Qt siralamasi numpy bool kabul etmez, program coker."""
        from ferrostatik.ui.hesap import _Sayi
        self.assertIs(type(_Sayi.__lt__(_Sayi(np.float64(1.0)), _Sayi(np.float64(2.0)))), bool)

    def test_kabuller_yazilir(self):
        m = " ".join(self.s.varsayim)
        self.assertIn("ankastre", m)

    def test_cati_paneli(self):
        """Iki asik arasinda (1-5 m) makasin yan egilmesi panele gecer: V / asigin yarim acikliklari."""
        from types import SimpleNamespace as N
        X = np.array([[0, 0, 0], [1000, 0, 0], [5000, 0, 0], [6000, 0, 0], [1000, -3000, 0], [1000, 3000, 0], [5000, -3000, 0], [5000, 3000, 0]], float)
        c = {"m": N(id="m", tur="makas", dugum=[(0, 0), (1000, 1), (5000, 2), (6000, 3)])}
        for k, (a, o, b) in {"p": (4, 1, 5), "r": (6, 2, 7)}.items():
            c[k] = N(id=k, tur="asik", dugum=[(0, a), (3000, o), (6000, b)])
        f = np.zeros((3, 12, 1))
        f[:, 1, 0], f[:, 7, 0] = (9e3, 4e3, 9e3), (-9e3, -4e3, -9e3)
        s = N(C=N(kol=[], meta=[("m", 0, 1000), ("m", 1000, 5000), ("m", 5000, 6000)], el=[(0, 1), (1, 2), (2, 3)], X=X), f=np.zeros((3, 12)), t2={"f": f, "ek": np.full((3, 12, 1), 2e3)}, panel=set(), varsayim=[])
        an._panel(N(cubuklar=c, bagsiz=set()), s, None)
        self.assertEqual(s.panel, {1})                        # uctaki parcalar makasta kalir
        self.assertAlmostEqual(s.panel_kuvvet[1], 6 / 3, 9)   # (4 + 2) kN / (1.5 + 1.5) m
        self.assertIn("2.0 kN/m", s.varsayim[0])

    def test_rapor(self):
        from types import SimpleNamespace as N
        p = N(model=self.M, ham=self.h, yukler=self.y, bolgeler=[])
        self.h.info["name"] = "<b>T.db1"
        T, S = tahkik(self.M, self.h, self.s), sehimler(self.M, self.h, self.s)
        L = [*rapor.tablolar(p, self.s, T, S, civatalar(self.M, self.h, self.s, None)), rapor.mesnet(self.s, self.M)]
        m = rapor.html_rapor(p, self.s, T, L)
        self.assertIn("&lt;b&gt;T", m)
        self.assertIn("ön hesap", m)
        with tempfile.TemporaryDirectory() as d:
            rapor.csv_yaz(Path(d) / "a.csv", L)
            with open(Path(d) / "a.csv", encoding="utf-8-sig", newline="") as f:
                r = list(csv.reader(f, delimiter=";"))
        self.assertEqual(r[0], ["Kesit kontrolü"])


if __name__ == "__main__":
    unittest.main()
