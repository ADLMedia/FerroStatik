"""SAP2000 dosyasindaki deprem: dosya geri okunur, ayni model bastan kurulup spektrumla cozulur, program sonucuyla karsilastirilir."""
import re
import shlex
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

import numpy as np

from ferrostatik import analiz as an
from ferrostatik.export import s2k
from ferrostatik.model.kur import kur
from ferrostatik.model.oku import oku
from ferrostatik.solver.cerceve import Cerceve, cqc
from ferrostatik.solver.kesit import Kesit


def tablolar(yol):
    out = {}
    for b in re.split(r"\n(?=TABLE:)", Path(yol).read_text(encoding="cp1254"))[1:]:
        ad, *L = b.split("\n")
        out[ad.split('"')[1]] = [dict(p.split("=", 1) for p in shlex.split(s)) for s in L if s.startswith("   ")]
    return out


def deprem_dosyadan(t):
    """{birlesim: (2, 6n eleman uc kuvveti)}: dosyadaki spektrum, kutle, burulma ve carpanlarla bulunan en buyuk deprem kuvvetleri."""
    J = {int(q["Joint"]): k for k, q in enumerate(t["JOINT COORDINATES"])}
    C = Cerceve([[1e3 * float(q[a]) for a in ("XorR", "Y", "Z")] for q in t["JOINT COORDINATES"]])
    v = lambda q, a, c: float(q[a]) * c
    ks = {q["SectionName"]: Kesit(A=v(q, "Area", 1e6), Iy=v(q, "I33", 1e12), Iz=v(q, "I22", 1e12), It=v(q, "TorsConst", 1e12), Wply=1, Wplz=1, h=100, b=100, tw=5, tf=5) for q in t["FRAME SECTION PROPERTIES 01 - GENERAL"]}
    bos = {q["Frame"]: [d for a, d in (("TI", 3), ("M2I", 5), ("M3I", 4), ("TJ", 9), ("M2J", 11), ("M3J", 10)) if q[a] == "Yes"] for q in t.get("FRAME RELEASE ASSIGNMENTS 1 - GENERAL", [])}
    kes = {q["Frame"]: ks[q["AnalSect"]] for q in t["FRAME SECTION ASSIGNMENTS"]}
    aci = {q["Frame"]: np.radians(float(q["Angle"])) for q in t["FRAME LOCAL AXES ASSIGNMENTS 1 - TYPICAL"]}
    for q in t["CONNECTIVITY - FRAME"]:
        i, j = J[int(q["JointI"])], J[int(q["JointJ"])]
        x = (C.X[j] - C.X[i]) / np.linalg.norm(C.X[j] - C.X[i])
        z = np.array([1.0, 0, 0]) if np.hypot(x[0], x[1]) < 1e-3 else np.array([0, 0, 1.0]) - x[2] * x
        z /= np.linalg.norm(z)
        a = aci[q["Frame"]]
        C.eleman(i, j, kes[q["Frame"]], z * np.cos(a) + np.cross(x, z) * np.sin(a), tuple(bos.get(q["Frame"], ())))
    for q in t["JOINT RESTRAINT ASSIGNMENTS"]:
        C.mesnet(J[int(q["Joint"])], [d for d, a in enumerate(("U1", "U2", "U3", "R1", "R2", "R3")) if q[a] == "Yes"])
    g = defaultdict(list)
    for q in t.get("JOINT CONSTRAINT ASSIGNMENTS", []):
        g[q["Constraint"]].append(J[int(q["Joint"])])
    C.kol = [(L[0], b) for a, L in g.items() if a.startswith("RB") for b in L[1:]]
    C.diyafram = [L for a, L in g.items() if a.startswith("DIY")]
    C.hazirla()
    m = np.zeros(len(C.X))
    for q in t["JOINT ADDED MASS ASSIGNMENTS"]:
        m[J[int(q["Joint"])]] = float(q["Mass1"])
    T, U, gm, _ = C.modlar(m)
    E = {}
    for q in t["CASE - RESPONSE SPECTRUM 2 - LOAD ASSIGNMENTS"]:
        S = np.array([(float(p["Period"]), float(p["Accel"])) for p in t["FUNCTION - RESPONSE SPECTRUM - USER"] if p["Name"] == q["Function"]])
        sd = gm[int(q["LoadName"][1]) - 1] * np.interp(T, *S.T) * float(q["TransAccSF"]) * 1e3 / (2 * np.pi / T) ** 2
        f = C.kuvvet(U) * sd
        E[q["Case"]] = np.sqrt(np.maximum(np.einsum("...k,kl,...l->...", f, cqc(T), f), 0))
    sf = {q["Case"]: float(q["LoadSF"]) for q in t["CASE - STATIC 1 - LOAD ASSIGNMENTS"]}
    TX = {}
    for a in ("TX", "TY"):
        P = np.zeros(6 * len(C.X))
        for q in t["JOINT LOADS - FORCE"]:
            if q["LoadPat"] == a:
                P[6 * J[int(q["Joint"])]:][:3] += [1e3 * float(q[k]) for k in ("F1", "F2", "F3")]
        if P.any():
            TX[a] = C.kuvvet(C.coz(P)[0][:, 0]) * sf[a]
    K = defaultdict(dict)
    for q in t["COMBINATION DEFINITIONS"]:
        K[q["ComboName"]][q["CaseName"]] = float(q["ScaleFactor"])
    out = defaultdict(lambda: 0.0)
    for ad, k in K.items():
        if ad[0] == "D":
            b = np.abs(sum((k[a] * v for a, v in TX.items()), np.zeros_like(E["EX"]))) + sum(abs(k[a]) * v for a, v in E.items())
            out[ad.split("_")[0]] = np.maximum(out[ad.split("_")[0]], b)
    return out


class Deprem(unittest.TestCase):
    def test_geri_oku(self):
        from ferrostatik.model import paylas, proje as pr
        eski = pr.Proje._yaz, pr.Proje.yuk_yaz
        pr.Proje._yaz = pr.Proje.yuk_yaz = lambda s: None
        try:
            with tempfile.TemporaryDirectory() as d:
                p = pr.Proje(paylas.ac(Path(__file__).parent.parent / "sample_data" / "ornek_hangar.fstatik", d))
                s = an.analiz(p.model, p.ham, p.yukler, B=p.bolgeler)
                s2k.yaz(Path(d) / "a.s2k", p.model, s.C, s.Y, s.birlesim, s.deprem)
                t = tablolar(Path(d) / "a.s2k")
        finally:
            pr.Proje._yaz, pr.Proje.yuk_yaz = eski
        B = deprem_dosyadan(t)
        dep = [e for *_, e in s.birlesim if e]
        self.assertEqual(len(B), len(dep))
        for k, e in enumerate(dep):
            f, g = s.deprem_f(e), B[f"D{k + 1}"]
            for q in (slice(0, 3), slice(3, 6)):
                self.assertLess(np.abs(f[:, q] - g[:, q]).max() / f[:, q].max(), 0.01)
        self.assertGreater(max(np.abs(v).max() for v in s.deprem["burulma"]), 0)
        self.assertEqual({q["Case"] for q in t["LOAD CASE DEFINITIONS"]} >= {"MOD", "EX", "EY"}, True)

    def test_depremsiz(self):
        with tempfile.TemporaryDirectory() as d:
            from tests.test_hepsi import Yapay
            h = oku(Yapay().yaz(d))
            M, y = kur(h), an.bos_yuk()
            y["ruzgar"]["var"] = y["deprem"]["var"] = False
            y["cati"] = {"g": 0, "s": 0, "qr": 0}
            y["ek"] = [{"cubuk": "b", "durum": "Q", "tur": "yayili", "deger": 1.0, "yon": "-Z", "yer": 0.5}]
            s = an.analiz(M, h, y)
            s2k.yaz(Path(d) / "a.s2k", M, s.C, s.Y, s.birlesim, s.deprem)
            t = tablolar(Path(d) / "a.s2k")
        self.assertFalse([a for a in t if "SPECTRUM" in a or "MODAL" in a or "MASS" in a])


if __name__ == "__main__":
    unittest.main()
