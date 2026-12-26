import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
from ferrostatik.model import proje, ucgen  # noqa: E402
from ferrostatik.model.kur import kur  # noqa: E402
from ferrostatik.model.oku import oku  # noqa: E402
from ferrostatik.solver.cerceve import E_, G_, Cerceve, modelden  # noqa: E402
from ferrostatik.solver.kesit import Kesit, kesit  # noqa: E402

K = Kesit(5000, 8e7, 2e7, 3e5, 6e5, 2e5, 300, 150, 7, 10)


def kutu(a, b):
    a, b = np.minimum(a, b), np.maximum(a, b)
    f = []
    for e in range(3):
        for v in (a[e], b[e]):
            u, w = [i for i in range(3) if i != e]
            q = []
            for s, t in ((a, a), (b, a), (b, b), (a, b)):
                p = [0.0] * 3
                p[e], p[u], p[w] = float(v), float(s[u]), float(t[w])
                q.append(p)
            f.append([q])
    return f


class Yapay:
    """Tek acikli portal: 2 HEA200 kolon + IPE300 kiris, alin levhali; istenirse mafsalli (kisa levha)."""

    def __init__(self, levha=320, kopuk=False, taban=True):
        self.r = [{"k": "info", "name": "T.db1", "path": "C:\\T", "version": "x", "origin": [0, 0, 0], "xaxis": [1, 0, 0], "yaxis": [0, 1, 0]},
                  {"k": "sec", "p": "HEA200", "type": "I", "HEIGHT": 190, "WIDTH": 200, "P_WEB_THICKNESS": 6.5, "P_FLANGE_THICKNESS": 10, "P_ROUNDING_RADIUS_1": 18, "P_CROSS_SECTION_AREA": 5380, "P_MOMENT_OF_INERTIA_X": 3.692e7, "P_MOMENT_OF_INERTIA_Y": 1.336e7},
                  {"k": "sec", "p": "IPE300", "type": "I", "HEIGHT": 300, "WIDTH": 150, "P_WEB_THICKNESS": 7.1, "P_FLANGE_THICKNESS": 10.7, "P_ROUNDING_RADIUS_1": 15, "P_CROSS_SECTION_AREA": 5380, "P_MOMENT_OF_INERTIA_X": 8.356e7, "P_MOMENT_OF_INERTIA_Y": 6.04e6},
                  {"k": "sec", "p": "PL", "type": "B"}, {"k": "sec", "p": "D20", "type": "RU", "HEIGHT": 20, "WIDTH": 20}]
        self.n = 0
        for i, x in ((0, 0), (1, 6000)):
            self.parca(f"k{i}", "KOLON", "HEA200", [x, 0, 0], [x, 0, 4000], [1, 0, 0], ([x - 95, -100, 0], [x + 95, 100, 4000]))
            if taban:
                self.parca(f"t{i}", "BASEPLATE", "PL", None, None, None, ([x - 200, -200, -20], [x + 200, 200, 0]), f"k{i}")
                self.parca(f"an{i}", "ANCHOR ROD", "D20", [x, 100, -500], [x, 100, 50], [1, 0, 0], ([x - 10, 90, -500], [x + 10, 110, 50]))
                self.kaynak(f"k{i}", f"t{i}")
                self.r.append({"k": "bolt", "id": f"ab{i}", "std": "A", "d": 20, "real": False, "parts": [f"t{i}", f"an{i}"], "pos": [[x, 100, 0]], "dir": [0, 0, 1], "fc": ""})
        self.parca("b", "KIRIS", "IPE300", [110, 0, 3700], [5890, 0, 3700], [0, 0, 1], ([110, -75, 3550], [5890, 75, 3850]))
        for i, x in ((0, 95), (1, 5890)):
            self.parca(f"l{i}", "END PLATE", "PL", None, None, None, ([x, -75, 3700 - levha / 2], [x + 15, 75, 3700 + levha / 2]), "b")
            self.kaynak("b", f"l{i}")
            if not (kopuk and i):
                z = levha / 2 - 40
                self.r.append({"k": "bolt", "id": f"c{i}", "std": "8.8", "d": 20, "real": True, "parts": [f"k{i}", f"l{i}"], "pos": [[x, y, 3700 + s * z] for y in (-40, 40) for s in (-1, 1)], "dir": [1, 0, 0], "fc": ""})

    def parca(self, i, ad, p, a, b, ay, kt, ana=None):
        self.n += 1
        cl = [a, b] if a else []
        ax = [(v - u) / np.linalg.norm(np.subtract(b, a)) for u, v in zip(a, b)] if a else [1, 0, 0]
        self.r.append({"k": "part", "id": i, "t": "Beam", "n": ad, "p": p, "m": "S235JR", "c": "1", "cl": cl, "ax": ax, "ay": ay or [0, 1, 0],
                       "len": float(np.linalg.norm(np.subtract(b, a))) if a else 0, "w": 1, "min": kt[0], "max": kt[1], "main": ana or i, "fc": "", "f": kutu(*map(np.array, kt))})

    def kaynak(self, a, b):
        self.r.append({"k": "weld", "a": a, "b": b, "s1": 5, "s2": 5})

    def yaz(self, d, son=True):
        y = Path(d) / "model.jsonl"
        y.write_text("\n".join(json.dumps(r) for r in self.r + ([{"k": "end", "parts": self.n, "skipped": 0}] if son else [])), encoding="utf-8")
        return y


class Kurulum(unittest.TestCase):
    def kur(self, **k):
        with tempfile.TemporaryDirectory() as d:
            h = oku(Yapay(**k).yaz(d))
        return h, kur(h)

    def test_portal(self):
        _, M = self.kur()
        self.assertEqual(M.ozet()["tur"], {"kolon": 2, "kiris": 1})
        self.assertEqual(sorted(M.mesnetler.values()), ["ankastre"] * 2)
        self.assertEqual(M.cubuklar["b"].uc, ["rijit", "rijit"])
        self.assertFalse([s for s in M.sorunlar if s.seviye == "hata"], M.sorunlar)
        for _, n in M.cubuklar["b"].dugum:                    # kiris dugumu kolon eksenine uzamis olmali
            self.assertIn(round(M.dugumler[n][0]), (0, 6000))

    def test_kisa_levha_mafsal(self):
        self.assertEqual(self.kur(levha=160)[1].cubuklar["b"].uc, ["mafsal", "mafsal"])

    def test_kopuk_uc_ve_mesnetsiz_bildirilir(self):
        M = self.kur(kopuk=True)[1]
        self.assertEqual(M.cubuklar["b"].uc[1], "bos")
        self.assertTrue([s for s in M.sorunlar if s.tur == "Serbest uç" and "b" in s.parcalar])
        M = self.kur(taban=False)[1]
        self.assertIn("Mesnet yok", [s.tur for s in M.sorunlar])

    def test_eksik_dosya_reddedilir(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
            oku(Yapay().yaz(d, son=False))

    def test_kararlar_yeniden_cekmede_korunur(self):
        with tempfile.TemporaryDirectory() as d:
            Yapay().yaz(d)
            p = proje.Proje(Path(d))
            p.uc_sec("b", 0, "mafsal")
            p.mesnet_sec("k1", "mafsal")
            Yapay().yaz(d)
            q = proje.Proje(Path(d))
            self.assertEqual(q.model.cubuklar["b"].uc, ["mafsal", "rijit"])
            self.assertEqual(q.model.mesnetler[q.mesnet_dugumu("k1")], "mafsal")

    def test_kendi_agirligi_dengesi(self):
        h, M = self.kur()
        C, F = modelden(M, h)
        _, R = C.coz(F)
        self.assertAlmostEqual(sum(R[6 * n + 2, 0] for n in M.mesnetler), -F[2::6].sum(), delta=1e-3)


class Cozucu(unittest.TestCase):
    def test_konsol(self):
        L, P = 3000.0, 1000.0
        for yon, I in ((2, K.Iy), (1, K.Iz)):
            C = Cerceve([[0, 0, 0], [L / 2, 0, 0], [L, 0, 0]])
            C.eleman(0, 1, K, [0, 0, 1]); C.eleman(1, 2, K, [0, 0, 1]); C.mesnet(0)
            F = np.zeros(18); F[12 + yon] = P
            u, R = C.coz(F)
            self.assertAlmostEqual(u[12 + yon, 0] / (P * L**3 / 3 / E_ / I), 1, places=6)
            self.assertAlmostEqual(abs(R[4 if yon == 2 else 5, 0]) / (P * L), 1, places=6)

    def test_burulma_ve_eksenel(self):
        C = Cerceve([[0, 0, 0], [0, 0, 2000]]); C.eleman(0, 1, K, [1, 0, 0]); C.mesnet(0)
        F = np.zeros(12); F[8], F[11] = 1e4, 1e5
        u, _ = C.coz(F)
        self.assertAlmostEqual(u[8, 0], 1e4 * 2000 / E_ / K.A, places=9)
        self.assertAlmostEqual(u[11, 0], 1e5 * 2000 / G_ / K.It, places=9)

    def test_mafsalli_kiris(self):
        L, P = 6000.0, 1000.0
        C = Cerceve([[0, 0, 0], [L / 2, 0, 0], [L, 0, 0]])
        C.eleman(0, 1, K, [0, 0, 1], [4, 5]); C.eleman(1, 2, K, [0, 0, 1], [10, 11]); C.mesnet(0); C.mesnet(2)
        F = np.zeros(18); F[8] = -P
        self.assertAlmostEqual(-C.coz(F)[0][8, 0] / (P * L**3 / 48 / E_ / K.Iy), 1, places=6)

    def test_rijit_kol(self):
        """Eksenden 200 mm kacik yuk: kolon basinda P*e momenti."""
        L, e, P = 3000.0, 200.0, 1000.0
        C = Cerceve([[0, 0, 0], [0, 0, L], [e, 0, L]])
        C.eleman(0, 1, K, [1, 0, 0]); C.mesnet(0); C.kol = [(1, 2)]
        F = np.zeros(18); F[14] = -P
        u, R = C.coz(F)
        self.assertAlmostEqual(u[6, 0] / (P * e * L**2 / 2 / E_ / K.Iy), 1, places=6)
        self.assertAlmostEqual(R[2, 0], P, places=6)


class BaskaModeller(unittest.TestCase):
    """Farkli modellerde cikan durumlar."""

    def kur(self, y):
        with tempfile.TemporaryDirectory() as d:
            h = oku(y.yaz(d))
        return h, kur(h)

    def test_panel_cubuk_sayilmaz(self):
        y = Yapay()
        y.r.append({"k": "sec", "p": "PNL_1", "type": "Z", "HEIGHT": 120, "WIDTH": 1000})
        y.parca("pn", "PANEL", "PNL_1", [0, 0, 3900], [6000, 0, 3900], [0, 0, 1], ([0, -500, 3850], [6000, 500, 3970]))
        h, M = self.kur(y)
        self.assertNotIn("pn", M.cubuklar)
        self.assertFalse([s for s in M.sorunlar if s.seviye == "hata"])

    def test_boydan_boya_civatali_profiller(self):
        """Sirt sirta iki dikme cok civatayla bagliysa tek noktadan degil iki uctan baglanir (yoksa mentese olur)."""
        y = Yapay()
        for i, x in (("m1", 3000), ("m2", 3190)):
            y.parca(i, "DIKME", "HEA200", [x, 0, 5000], [x, 0, 8000], [1, 0, 0], ([x - 95, -100, 5000], [x + 95, 100, 8000]))
        y.r.append({"k": "bolt", "id": "s", "std": "8.8", "d": 16, "real": True, "parts": ["m1", "m2"], "pos": [[3095, 0, z] for z in range(5100, 8000, 400)], "dir": [1, 0, 0], "fc": ""})
        _, M = self.kur(y)
        n = {i: {q for _, q in M.cubuklar[i].dugum} for i in ("m1", "m2")}
        self.assertEqual(len([k for k in M.kollar if (k[0] in n["m1"] and k[1] in n["m2"]) or (k[1] in n["m1"] and k[0] in n["m2"])]), 2)

    def test_kesisen_kaynakli_caprazlar(self):
        """Ortada birbirine kaynakli X capraz: dugum kesisme noktasinda."""
        y = Yapay()
        for i, (p, q) in (("x1", ([0, 60, 200], [6000, 60, 3400])), ("x2", ([0, -60, 3400], [6000, -60, 200]))):
            y.parca(i, "CAPRAZ", "HEA200", p, q, [0, 1, 0], (np.minimum(p, q).tolist(), np.maximum(p, q).tolist()))
            y.kaynak("k0", i)
            y.kaynak("k1", i)
        y.kaynak("x1", "x2")
        _, M = self.kur(y)
        for i in ("x1", "x2"):
            self.assertEqual(len(M.cubuklar[i].dugum), 3)
            np.testing.assert_allclose(M.dugumler[M.cubuklar[i].dugum[1][1]][[0, 2]], [3000, 1800], atol=1)

    def test_bagsiz_ada_hesaptan_ayrilir(self):
        y = Yapay()
        y.parca("ada", "RAMPA", "HEA200", [20000, 0, 500], [24000, 0, 500], [0, 0, 1], ([20000, -100, 405], [24000, 100, 595]))
        h, M = self.kur(y)
        self.assertEqual(M.bagsiz, {"ada"})
        C, F = modelden(M, h)                                # oynak hatasi vermemeli
        self.assertNotIn("ada", {i for i, _, _ in C.meta})
        self.assertTrue(np.isfinite(C.coz(F)[0]).all())

    def test_butun_uclari_mafsalli_dugum_oynak_degil(self):
        y = Yapay(levha=160)
        h, M = self.kur(y)
        for i in ("k0", "k1"):
            M.cubuklar[i].uc[1] = "mafsal"
            M.cubuklar[i].dugum = [d for d in M.cubuklar[i].dugum if d[0] < 3900]
        C, F = modelden(M, h)
        self.assertTrue(np.isfinite(C.coz(F)[0]).all())


class Diger(unittest.TestCase):
    def test_ipe300_boyuttan(self):
        k = kesit({"type": "I", "HEIGHT": 300, "WIDTH": 150, "P_WEB_THICKNESS": 7.1, "P_FLANGE_THICKNESS": 10.7, "P_ROUNDING_RADIUS_1": 15})
        for v, b in ((k.A, 5381), (k.Iy, 8.356e7), (k.Iz, 6.038e6), (k.Wply, 628.4e3)):
            self.assertAlmostEqual(v / b, 1, delta=0.005)

    def test_delikli_yuz(self):
        X, t = ucgen.yuz([[[0, 0, 0], [100, 0, 0], [100, 100, 0], [0, 100, 0]], [[20, 20, 0], [20, 40, 0], [40, 40, 0], [40, 20, 0]], [[60, 60, 0], [80, 60, 0], [80, 80, 0], [60, 80, 0]]])
        q = X[np.array(t)]
        self.assertAlmostEqual(np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1).sum() / 2, 9200, places=6)

    def test_buyutme_okunur_deger(self):
        from ferrostatik.ui.hesap import _yuvarla
        self.assertEqual([_yuvarla(v) for v in (0.3, 1, 2.2, 48, 95, 1000)], [1, 1, 2, 50, 100, 1000])

    def test_kopru_modele_yazmaz(self):
        s = (KOK / "bridge/StatikBridge.cs").read_text(encoding="utf-8")
        s = re.sub(r"//.*", "", s)
        self.assertEqual(re.findall(r"\.(Insert|Modify|Delete|CommitChanges|SetCurrentTransformationPlane|SetUserProperty|SetReportProperty|Save\w*)\s*\(", s.replace("File.Delete(", "")), [])

    def test_program_internete_cikmaz(self):
        """Iki istisna. afad.py: kullanici dugmeye basinca yalniz koordinati AFAD'a sorar. sohbet/baglanti.py: kullanici soru yazinca Claude."""
        for y in (KOK / "ferrostatik").rglob("*.py"):
            if y.name == "afad.py":
                self.assertEqual(set(re.findall(r"https?://[^/\"']+", y.read_text(encoding="utf-8"))), {"https://tdth.afad.gov.tr"})
                continue
            m = y.read_text(encoding="utf-8")
            if y.parent.name == "sohbet" and y.name == "baglanti.py":                      # kendi sunucusu yalniz bu bilgisayara acik; disari yalniz anthropic paketi ya da `claude` cikar
                self.assertEqual(re.findall(r"(?m)^\s*(?:import|from)\s+((?:requests|urllib|http|httpx|aiohttp|socket)\S*)", m), ["http.server"])
                self.assertEqual(set(re.findall(r"https?://[^/\"':{]+", m)), {"http://127.0.0.1"})
                self.assertEqual(re.findall(r'Dinle\(\("([^"]+)"', m), ["127.0.0.1"])
                continue
            self.assertNotRegex(m, r"(?m)^\s*(import|from)\s+anthropic\b", y.name)
            self.assertNotRegex(m, r"(?m)^\s*(import|from)\s+(requests|urllib|http|httpx|aiohttp|socket)\b", y.name)


if __name__ == "__main__":
    unittest.main()
