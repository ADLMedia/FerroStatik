"""Motor denetimi: diyafram + rijit kol kutlesi (SAP2000 ile sinandi), mod sayisi, catiyi bastiran ruzgar, kusak egilmesi, net kesit."""
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from ferrostatik import analiz as an, civata
from ferrostatik.codes import celik, tr
from ferrostatik.export import s2k
from ferrostatik.solver.cerceve import Cerceve
from ferrostatik.solver.kesit import Kesit

KOLON = Kesit(7808, 8.091e7, 2.843e7, 5e5, 6e5, 3e5, 230, 240, 7.5, 12)
KIRIS = Kesit(8446, 2.313e8, 1.318e7, 5e5, 1.3e6, 2e5, 400, 180, 8.6, 13.5)
RIJIT = Kesit(1e6, 1e12, 1e12, 1e12, 1, 1, 1, 1, 1, 1)


def katli(cubuk_kol, kol=300.0):
    """Iki katli cerceve; alt kat kirisleri kolon dugumunden `kol` kadar yukarida. Baglanti rijit kol ya da cok rijit cubuk."""
    X, ix, el, kl = [], {}, [], []
    for a in range(3):
        for b in range(2):
            for z in (0, 4000, 4000 + kol, 7000):
                ix[a, b, z] = len(X)
                X.append([6000 * a, 5000 * b, z])
    u = 4000 + kol
    for a in range(3):
        for b in range(2):
            el += [(ix[a, b, 0], ix[a, b, 4000], KOLON, [1, 0, 0]), (ix[a, b, 4000], ix[a, b, 7000], KOLON, [1, 0, 0])]
            kl.append((ix[a, b, 4000], ix[a, b, u]))
            for z in (u, 7000):
                if a < 2:
                    el.append((ix[a, b, z], ix[a + 1, b, z], KIRIS, [0, 0, 1]))
                if b < 1:
                    el.append((ix[a, b, z], ix[a, b + 1, z], KIRIS, [0, 0, 1]))
    C = Cerceve(X)
    for e in el:
        C.eleman(*e)
    if cubuk_kol:
        for i, j in kl:
            C.eleman(i, j, RIJIT, [1, 0, 0])
    else:
        C.kol = kl
    for a in range(3):
        for b in range(2):
            C.mesnet(ix[a, b, 0])
    C.diyafram = [[ix[a, b, u] for a in range(3) for b in range(2)]]
    m = np.zeros(len(X))
    for k, ((a, b, z), i) in enumerate(ix.items()):
        m[i] = 0 if z in (0, 4000) else (8 + k % 5 if z == u else 2 + k % 3)
    C.hazirla()
    return C, m


class Motor(unittest.TestCase):
    def test_diyafram_ve_kol(self):
        """Kisitla kurulan rijit kol ile cok rijit gercek cubuk ayni periyotlari vermeli."""
        T = [np.sort(C.modlar(m)[0])[::-1][:8] for C, m in (katli(False), katli(True))]
        np.testing.assert_allclose(T[0], T[1], rtol=2e-3)

    def test_mod_sayisi(self):
        """Kutle katilimi erken dolsa da mod eklemeyi surdurur (en az 120)."""
        C = Cerceve([[0, 0, 100 * k] for k in range(101)])
        for k in range(100):
            C.eleman(k, k + 1, KOLON, [1, 0, 0])
        C.mesnet(0)
        C.hazirla()
        T, _, _, oran = C.modlar(np.r_[0, np.ones(100)])
        self.assertGreaterEqual(len(T), 120)
        self.assertLessEqual(oran.sum(1).max(), 1 + 1e-6)

    def test_bastirma(self):
        self.assertEqual(tr.cpe_cati_bastirma(3), (0.2, 0.2, 0.2))
        for a, b in ((5, (0.0, 0.2, 0.0)), (15, (0.2, 0.0, 0.0)), (30, (0.4, 0.0, 0.0))):
            np.testing.assert_allclose(tr.cpe_cati_bastirma(a), b)
        K = tr.birlesimler({"G", "S", "W+X", "W+Xb", "Wi"})
        b = [k for _, k, _ in K if "W+Xb" in k]
        self.assertEqual(len(b), 2)                           # 1.6S + 0.8W ve 1.6W; 0.9G ile yok
        self.assertTrue(all(k["G"] == 1.2 and k["Wi"] < 0 for k in b))

    def test_kusak(self):
        """Iki kolon arasindaki kusak basit kiris gibi egilir, toplam yatay yuk degismez."""
        X = [[0, 0, 0], [0, 0, 2000], [0, 0, 4000], [6000, 0, 0], [6000, 0, 2000], [6000, 0, 4000]]
        C = Cerceve(X)
        for i, j in ((0, 1), (1, 2), (3, 4), (4, 5)):
            C.eleman(i, j, KOLON, [1, 0, 0])
        C.eleman(1, 4, KIRIS, [0, 1, 0], (4, 5, 10, 11))
        C.mesnet(0), C.mesnet(3)
        C.meta = [("a", 0, 2000), ("a", 2000, 4000), ("b", 0, 2000), ("b", 2000, 4000), ("k", 0, 6000)]
        C.hazirla()
        M = NS(cubuklar={"a": NS(tur="kolon", dugum=[(0, 0), (2000, 1), (4000, 2)]), "b": NS(tur="kolon", dugum=[(0, 3), (2000, 4), (4000, 5)]), "k": NS(tur="kusak", dugum=[(0, 1), (6000, 4)])})
        W = np.zeros((5, 3))
        W[:4, 1] = 2.0                                       # kolonlar cephe yukunu tam almis
        Y, w = an.Yukleme({"W+Y": W}, {}), np.zeros((5, 3))
        w[4, 1] = 1.5
        once = C.yuk(W)[1::6].sum()
        an._kusaga(M, C, Y, "W+Y", w)
        F = C.yuk(Y.W["W+Y"], Y.F["W+Y"])
        self.assertAlmostEqual(F[1::6].sum(), once, 6)
        f = C.kuvvet(C.coz(F)[0], Y.W["W+Y"][:, :, None])[4, :, 0]
        self.assertAlmostEqual(abs(f[2]) * 6000 / 4 / (1.5 * 6000**2 / 8), 1, 6)   # V L / 4 = w L2 / 8

    def test_net_kesit(self):
        """L80x8, tek kolda 2M16 (aralik 60): An = Ag - 20 x 8; x = 22.6 -> U = max(1 - 22.6/60, 0.60) = 0.62."""
        e = celik.enkesit({"type": "L", "HEIGHT": 80, "WIDTH": 80, "P_PLATE_THICKNESS": 8, "P_WEB_THICKNESS": 8, "P_FLANGE_THICKNESS": 8, "P_CROSS_SECTION_AREA": 1230})[0]
        xs, y, z = np.eye(3)
        x = e.k.b - e.k.Iz / e.Wez
        R = civata.net_kesit(e, 360, 18, [xs * 40, xs * 100], xs, y, False)
        self.assertAlmostEqual(R / (0.75 * 360 * (1 - x / 60) * (e.k.A - 20 * 8)), 1, 6)
        self.assertAlmostEqual(x, 22.6, delta=1.0)
        tek = civata.net_kesit(e, 360, 18, [xs * 40], xs, y, False)   # tek civata: bagli kolun alan orani
        self.assertAlmostEqual(tek / (0.75 * 360 * 80 * 8 / e.k.A * (e.k.A - 20 * 8)), 1, 6)

    def test_guseli_sap_dosyasi(self):
        """Guse yuzunden ataleti degisen parcalar ayri kesit adiyla yazilir; ayni deger tekrar yazilmaz."""
        g = replace(KIRIS, Iy=3e8)
        C = Cerceve([[0, 0, 0], [1000, 0, 0], [5000, 0, 0], [6000, 0, 0]])
        for i, k in enumerate((g, KIRIS, replace(KIRIS, Iy=3e8))):
            C.eleman(i, i + 1, k, [0, 0, 1])
        C.mesnet(0)
        C.hazirla()
        C.meta, C.ks = [("b", 0, 1000), ("b", 1000, 5000), ("b", 5000, 6000)], {"IPE400": KIRIS}
        with tempfile.TemporaryDirectory() as t:
            s2k.yaz(Path(t) / "a.s2k", NS(cubuklar={"b": NS(profil="IPE400")}), C, an.Yukleme({"G": np.full((3, 3), -1.0)}, {}))
            S = (Path(t) / "a.s2k").read_text(encoding="cp1254")
        self.assertEqual(re.findall(r'AnalSect="([^"]+)"', S), ["IPE400 G1", "IPE400", "IPE400 G1"])
        self.assertEqual(S.count("SectionName="), 2)


if __name__ == "__main__":
    unittest.main()
