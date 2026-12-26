"""Guse levhalari: elle hesaplanmis degerler (S235, Fu 360)."""
import math
import unittest
from collections import defaultdict
from types import SimpleNamespace as N

import numpy as np

from ferrostatik import baglanti as bg
from ferrostatik.model.kur import Cubuk
from tests.test_hepsi import kutu


class Parcalar(unittest.TestCase):
    def test_blok(self):
        """2M16 (de 20) kuvvet dogrultusunda, aralik 50, uc 40, yan kenar 55, t 10: tek kesme yuzeyi."""
        Ant, Agv, Anv = (55 - 10) * 10, 90 * 10, (90 - 1.5 * 20) * 10
        el = 0.75 * (min(0.6 * 360 * Anv, 0.6 * 235 * Agv) + 360 * Ant)
        self.assertAlmostEqual(bg.blok(10, 235, 360, 20, [0, 50], [0], 90, (55, 55)), el)
        # yan yana iki civata, aralik 50: ortadaki blok iki kesme yuzeyiyle
        el = 0.75 * (min(0.6 * 360 * 2 * 300, 0.6 * 235 * 2 * 400) + 360 * 300)
        self.assertAlmostEqual(bg.blok(10, 235, 360, 20, [0], [-25, 25], 40, (None, None)), el)

    def test_kaynak_grubu(self):
        """200 mm dikey dikis, iki tarafta 5 mm: merkezden ve 60 mm kaciktan gecen yatay kuvvet."""
        T = [(0, y, 2, (5, 5)) for y in range(-99, 100, 2)]
        x = np.array([1.0, 0])
        a, L, P, s = 0.7071 * 10, 200, 50e3, 0.75 * 0.6 * 360
        r = bg.kaynak_grubu(T, [(x, np.array([0.0, 0]), np.array([P]), np.zeros(1))], 360)[0]
        self.assertAlmostEqual(r, P / (a * L) / s, 6)
        r = bg.kaynak_grubu(T, [(x, np.array([0.0, 60]), np.array([P]), np.zeros(1))], 360)[0]
        self.assertAlmostEqual(r, (P / (a * L) + P * 60 * 6 / (a * L**2)) / s, delta=0.02 * r)
        # ayni dogrultudaki iki yarim capraz: deprem kuvveti levhadan gecer, kaynaga kalmaz
        F = [(x, np.zeros(2), np.zeros(1), np.array([P])), (-x, np.array([9.0, 0]), np.zeros(1), np.array([P]))]
        self.assertAlmostEqual(bg.kaynak_grubu(T, F, 360)[0], 0, 9)
        self.assertIsNone(bg.kaynak_grubu([(0, 0, 2, (0, 0))], F, 360))

    def test_burkulma(self):
        """t 10, b 100, L 100: lam 41.6; kaciklik payi 5 mm."""
        lam = 1.2 * 100 * math.sqrt(12) / 10
        Pn = 0.9 * 1000 * 0.658 ** (235 * lam**2 / (math.pi**2 * 2e5)) * 235
        z, l = bg.egilme_burkulma(np.array([60e3]), 10, 100, 235, 100, 5)
        self.assertAlmostEqual(l, lam)
        self.assertAlmostEqual(z[0], 60e3 / Pn + 8 / 9 * 60e3 * 5 / (0.9 * 235 * 2500), 9)


def ornek(guse_kaynak=(5, 5), komsu=False):
    """RHS80x80x5 boru (x yonunde), catal PL10*110, guse PL10*110, IPE benzeri mesnet x = -200. 2M16."""
    p = {}

    def parca(i, prof, a, b, ana=None, f=None):
        p[i] = {"id": i, "p": prof, "m": "S235JR", "min": a, "max": b, "main": ana or i, "f": f or kutu(np.array(a, float), np.array(b, float))}
    parca("c", "RHS80", [0, -40, -40], [3000, 40, 40])
    parca("k", "KUTU", [-300, -300, -300], [-200, 300, 300])
    ust = [[150, 55], [-120, 55], [-120, -55], [150, -55], [150, -40], [0, -40], [0, 40], [150, 40]]
    parca("l", "PL10*110", [-120, -55, -5], [150, 55, 5], "c", [[[[x, y, z] for x, y in ust]] for z in (-5, 5)])
    parca("g", "PL10*110", [-200, -55, 5], [-20, 55, 15], "k")
    W = [{"a": "c", "b": "l", "s1": 5, "s2": 5}, {"a": "k", "b": "g", "s1": guse_kaynak[0], "s2": guse_kaynak[1]}]
    if komsu:
        parca("d", "PL20*300", [-200, 55, -100], [-20, 75, 100])
    c = Cubuk("c", "CAPRAZ", "RHS80", "S235JR", np.zeros(3), np.array([3000.0, 0, 0]), np.array([0, 0, 1.0]), "capraz", ["mafsal", "bos"])
    k = Cubuk("k", "KOLON", "KUTU", "S235JR", np.array([-250.0, 0, -2000]), np.array([-250.0, 0, 2000]), np.array([1.0, 0, 0]), "kolon", ["mesnet", "bos"])
    h = N(parts=p, welds=W, secs={"RHS80": {"type": "M", "HEIGHT": 80, "WIDTH": 80, "PLATE_THICKNESS": 5}},
          bolts=[{"real": True, "d": 16, "parts": ["l", "g"], "pos": [[-85, 0, 5], [-35, 0, 5]], "dir": [0, 0, 1]}])
    return N(cubuklar={"c": c, "k": k}, bagsiz=set()), h


class UcLevhasi(unittest.TestCase):
    """RHS80x80x5, PL10 200x110, 2M16 (±70), 4 mm kaynak: m = 26.8, e = 30, leff = 110."""

    def bak(self, N_, V=0.0, Fub=800.0, yer=((-10, 0, -70), (-10, 0, 70))):
        M, h = ornek()
        h.parts = {q: h.parts[q] for q in ("c", "k")}
        h.parts["u"] = {"id": "u", "p": "PL10*110", "m": "S235JR", "min": [-10, -55, -100], "max": [0, 55, 100], "main": "c", "f": kutu(np.array([-10.0, -55, -100]), np.array([0.0, 55, 100]))}
        h.welds = [{"a": "c", "b": "u", "s1": 4, "s2": 0}]
        B = defaultdict(list, u=[{"real": True, "d": 16, "parts": ["u", "v"], "pos": [list(q) for q in yer], "dir": [1, 0, 0]}])
        e = N(tip="M", k=N(h=80, b=80, tw=5, tf=5, A=1500.0))
        s = N(birlesim=[("1.4G", {}, 0)], deprem=None)
        return bg._alin(M, h, s, M.cubuklar["c"], 0, e, B, np.array([max(N_, 0.0)]), np.array([max(-N_, 0.0)]), np.array([V]), Fub)

    def test_levha(self):
        Mp, Ft = 0.9 * 235 * 110 * 100 / 4, 0.75 * 600 * math.pi * 64
        el = min(4 * Mp / 26.8, (2 * Mp + 30 * 2 * Ft) / 56.8, 2 * Ft)
        m = 70 - 40 - 0.8 * 4
        F, neden = bg.t_parcasi(1, 0.0, m, 30.0, 110.0, 10.0, 235.0, Ft)
        self.assertAlmostEqual(F, el, 3)
        self.assertEqual(neden, "Uç levhası akması")
        x = self.bak(40e3, Fub=400.0)                        # zayif civata: kaldirma etkisi belirler
        self.assertAlmostEqual(x.dayanim, (2 * Mp + 30 * Ft) / 56.8 / 1e3, 3)
        self.assertIn("kaldırma", x.neden)
        self.assertIn(bg.SINIFSIZ, self.bak(40e3, Fub=None).notlar)

    def test_kaynak(self):
        x = self.bak(-30e3, 40e3)
        self.assertEqual(x.neden, "Boru–uç levhası kaynağı")
        self.assertAlmostEqual(x.oran, 50e3 / (0.75 * 0.6 * 360 * 0.7071 * 4 * 160), 6)

    def test_duzen(self):
        for yer in (((-10, 0, -70), (-10, 0, 90)), ((-10, 0, 70),), ((-10, 0, 0), (-10, 0, 70)), ((-10, 30, -70), (-10, 30, 70))):
            with self.assertRaises(bg._Atla, msg=yer):
                self.bak(1e3, yer=yer)


class Uc(unittest.TestCase):
    def bak(self, F, **a):
        M, h = ornek(**a)
        B = defaultdict(list)
        for j in ("l", "g"):
            B[j] = h.bolts
        J = list(h.parts)
        h._kutu = J, np.array([h.parts[j]["min"] for j in J], float), np.array([h.parts[j]["max"] for j in J], float)
        e = N(tip="M", k=N(h=80, b=80, tw=5, tf=5, A=1500.0))
        s = N(birlesim=[("1.4G", {}, 0)], deprem=None)
        x, g = bg._bir(M, h, s, M.cubuklar["c"], 0, e, B, np.array([F]), np.zeros(1), False)
        bg._mesnet_kaynagi(M, h, s, [(x, *g)], B)
        return x

    def test_cekme(self):
        """Kollar: 2 x 15 x 10; akma 0.9 x 235 x 300 = 63.5 kN belirler."""
        x = self.bak(50e3)
        self.assertEqual((x.levha, x.neden), ("PL10 + PL10", "Levhanın boruya sarılan kolları"))
        self.assertAlmostEqual(x.dayanim, 0.9 * 235 * 300 / 1e3, 3)
        self.assertAlmostEqual(x.N, 50, 6)

    def test_basinc(self):
        """Serbest boy boru ucundan mesnede 200; iki levha arasi 10 mm, her birine 5 mm."""
        x = self.bak(-30e3)
        z, _ = bg.egilme_burkulma(np.array([30e3]), 10, 60, 235, 200, 5)
        self.assertIn("burkulması", x.neden)
        self.assertAlmostEqual(x.oran, float(z[0]), delta=0.01 * x.oran)
        self.assertAlmostEqual(x.N, -30, 6)

    def test_mesnet_kaynagi(self):
        """1 mm tek tarafli kaynak: 110 mm boyunca. Degen ama kaynaksiz kenar bildirilir."""
        x = self.bak(40e3, guse_kaynak=(1, 0))
        self.assertEqual(x.neden, "Guse–mesnet kaynağı")
        self.assertAlmostEqual(x.dayanim, 0.75 * 0.6 * 360 * 0.7071 * 110 / 1e3, delta=0.3)
        self.assertTrue(any("tek taraf" in n for n in x.notlar))
        x = self.bak(40e3, guse_kaynak=(1, 0), komsu=True)
        self.assertEqual(x.kenar[0], "PL20")
        self.assertLess(x.kenar[2], 0.8 * x.kenar[1])
        self.assertIn("kaynaksız kenar", x.neden)

    def test_olcusuz_kaynak(self):
        self.assertIn(bg.OLCUSUZ, self.bak(10e3, guse_kaynak=(0, 0)).notlar)


if __name__ == "__main__":
    unittest.main()
