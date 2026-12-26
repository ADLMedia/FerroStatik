"""Programda profil deneme: seri olculeri, ad cozme, model ve agirlik, tahmin."""
import json
import tempfile
import unittest
from pathlib import Path

from ferrostatik import analiz as an
from ferrostatik.model import profil, proje
from ferrostatik.solver.kesit import kesit
from ferrostatik.tahkik import tahkik
from tests.test_hepsi import Yapay


class Seriler(unittest.TestCase):
    def test_agirliklar(self):
        """Olculerden bulunan agirlik katalog agirligini verir: yanlis yazilan olcu burada yakalanir."""
        for seri, L in profil.SERI.items():
            for n, q in L.items():
                self.assertAlmostEqual(profil.kg_m(profil.coz(f"{seri}{n}")) / q[5], 1, delta=0.012, msg=f"{seri}{n}")

    def test_upn(self):
        """Tablo degerleri dikdortgen parcali kesitle yakin; Iz egimli baslikta farklidir."""
        for n, (b, tw, tf, A, Iy, _) in profil.UPN.items():
            k = kesit({"type": "U", "HEIGHT": n, "WIDTH": b, "P_WEB_THICKNESS": tw, "P_FLANGE_THICKNESS": tf})
            self.assertAlmostEqual(k.A / A / 100, 1, delta=0.03, msg=n)
            self.assertAlmostEqual(k.Iy / Iy / 1e4, 1, delta=0.04, msg=n)

    def test_adlar(self):
        a, b = profil.coz("CC200-2-20-80"), profil.coz("c200x80x20x2")
        self.assertEqual(a, b)
        self.assertAlmostEqual(a["P_CROSS_SECTION_AREA"], 784, 6)
        self.assertEqual(profil.coz("P60x120x3")["p"], "P60*120*3")
        self.assertEqual(profil.coz("CFRHS80X80X5")["type"], "M")
        self.assertAlmostEqual(profil.coz("L70*70*7")["P_CROSS_SECTION_AREA"], 931, 6)
        self.assertAlmostEqual(profil.coz("UPN160")["P_MOMENT_OF_INERTIA_X"], 9.25e6, 0)
        for m in ("IPE210", "C200", "P10*10*6", "L10*10*10", "abc", "", "CC200-2-20-300"):
            self.assertIsNone(profil.coz(m), m)


class Deneme(unittest.TestCase):
    def test_model(self):
        with tempfile.TemporaryDirectory() as d:
            Yapay(levha=160).yaz(d)
            (Path(d) / "kararlar.json").write_text(json.dumps({"surum": 1, "uc": {}, "mesnet": {}, "tamam": [], "boy": {}}), encoding="utf-8")   # eski proje: profil alani yok
            p = proje.Proje(d)
            y = an.bos_yuk()
            y["ruzgar"]["var"] = y["deprem"]["var"] = False
            y["cati"] = {"g": 0, "s": 0, "qr": 0}
            y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 10.0, "yon": "-Z", "yer": 0.5}]

            def coz():
                s = an.analiz(p.model, p.ham, y)
                return s, tahkik(p.model, p.ham, s)["b"]
            for r in p.ham.parts.values():
                r["w"] = 100.0
            s0, x0 = coz()
            dugum = p.model.cubuklar["b"].dugum
            eski = {**p.ham.secs["IPE300"]}
            p.profil_sec(["b"], "ipe360")
            c = p.model.cubuklar["b"]
            self.assertEqual((c.profil, c.tekla, c.asil, c.dugum), ("IPE360", "IPE300", "IPE300", dugum))
            s1, x1 = coz()
            t = profil.tahmin(eski, p.ham.secs["IPE360"], c, x0)
            self.assertLess(x1.oran, 0.8 * x0.oran)
            self.assertAlmostEqual(t / x1.oran, 1, delta=0.03)
            self.assertGreater(s1.Y.bilgi["celik_kN"], s0.Y.bilgi["celik_kN"])
            self.assertTrue(any("IPE300 → IPE360" in v for v in s1.varsayim))
            self.assertEqual(proje.Proje(d).model.cubuklar["b"].profil, "IPE360")   # kaydedildi
            p.profil_sec(["b"], "HEZ999")                    # taninmayan ad modeli bozmaz
            self.assertEqual(p.model.cubuklar["b"].profil, "IPE300")
            p.profil_sec(["b"], None)
            self.assertEqual(p.kararlar["profil"], {})
            self.assertAlmostEqual(coz()[1].oran, x0.oran, 9)


if __name__ == "__main__":
    unittest.main()
