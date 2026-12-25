"""SAP2000 metin dosyasi (.s2k). Birim: kN, m. Dugum, cubuk, kesit, mafsal, mesnet, rijit bag, yuk durumlari ve birlesimler."""
from __future__ import annotations

import numpy as np

from ..solver.cerceve import E_, G_

TIP = {"G": "Dead", "Q": "Live", "Qr": "Roof Live", "S": "Snow"}


def _aci(x, z):
    """SAP2000 varsayilan yerel 2 ekseninden kesit yuksekligi yonune donme acisi (derece)."""
    v = np.array([1.0, 0, 0]) if np.hypot(x[0], x[1]) < 1e-3 else np.array([0, 0, 1.0]) - x[2] * x
    v /= np.linalg.norm(v)
    return float(np.degrees(np.arctan2(np.cross(v, z) @ x, v @ z)))


def yaz(yol, M, C, Y, birlesim=(), deprem=None):
    X = C.X / 1000
    ad = {"W+X": "WXP", "W-X": "WXN", "W+Y": "WYP", "W-Y": "WYN", "W+Xb": "WXPB", "W-Xb": "WXNB", "W+Yb": "WYPB", "W-Yb": "WYNB"}
    n = lambda d: ad.get(d, d)
    durum = list(dict.fromkeys([*Y.W, *Y.F]))
    o = ["File FerroStatik on hesap modeli", ""]

    def tablo(b, satir):
        if satir:
            o.append(f'TABLE:  "{b}"')
            o.extend("   " + "   ".join(f'{k}={v}' for k, v in s.items()) for s in satir)
            o.append("")
    r = lambda v: f"{v:.10g}"
    tablo("PROGRAM CONTROL", [{"ProgramName": "SAP2000", "Version": "26.0.0", "CurrUnits": '"KN, m, C"'}])
    tablo("ACTIVE DEGREES OF FREEDOM", [{k: "Yes" for k in ("UX", "UY", "UZ", "RX", "RY", "RZ")}])
    tablo("MATERIAL PROPERTIES 01 - GENERAL", [{"Material": "CELIK", "Type": "Steel", "SymType": "Isotropic", "TempDepend": "No"}])
    tablo("MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES",
          [{"Material": "CELIK", "UnitWeight": 0, "UnitMass": 0, "E1": r(E_ * 1e3), "G12": r(G_ * 1e3), "U12": r(E_ / 2 / G_ - 1), "A1": "1.2E-05"}])
    # guseli parcalarda atalet cubuk boyunca degisir: her farkli deger ayri kesit adiyla yazilir
    ks, kes, sayac = {}, [], {}
    for (i, _, _), e in zip(C.meta, C.el):
        p, k = M.cubuklar[i].profil, e[2]
        an = (p, round(k.Iy, -2))
        if an not in ks:
            kok = p.replace('"', "")[:34]
            a = kok if k == C.ks[p] else f"{kok} G{sayac.setdefault(p, 0) + 1}"
            sayac[p] = sayac.get(p, 0) + (k != C.ks[p])
            ks[an] = ('"' + a + '"', k)
        kes.append(ks[an][0])
    tablo("FRAME SECTION PROPERTIES 01 - GENERAL", [{"SectionName": a, "Material": "CELIK", "Shape": "General", "t3": r(k.h / 1e3 or .1), "t2": r(k.b / 1e3 or .1), "Area": r(k.A / 1e6), "TorsConst": r(k.It / 1e12),
          "I33": r(k.Iy / 1e12), "I22": r(k.Iz / 1e12), "I23": 0, "AS2": 0, "AS3": 0, "S33": r(k.Wply / 1e9), "S22": r(k.Wplz / 1e9), "Z33": r(k.Wply / 1e9), "Z22": r(k.Wplz / 1e9)} for a, k in ks.values()])
    kul = sorted({q for e in C.el for q in e[:2]} | {q for k in C.kol for q in k})
    tablo("JOINT COORDINATES", [{"Joint": q + 1, "CoordSys": "GLOBAL", "CoordType": "Cartesian", "XorR": r(X[q][0]), "Y": r(X[q][1]), "Z": r(X[q][2])} for q in kul])
    tablo("CONNECTIVITY - FRAME", [{"Frame": q + 1, "JointI": e[0] + 1, "JointJ": e[1] + 1} for q, e in enumerate(C.el)])
    tablo("FRAME SECTION ASSIGNMENTS", [{"Frame": q + 1, "AutoSelect": "N.A.", "AnalSect": kes[q], "MatProp": "Default"} for q in range(len(C.el))])
    tablo("FRAME LOCAL AXES ASSIGNMENTS 1 - TYPICAL", [{"Frame": q + 1, "Angle": r(_aci(C.R3[q][0], C.R3[q][2])), "AdvanceAxes": "No"} for q in range(len(C.el))])
    # dugumleri program kurdu; SAP2000 yakindan gecen dugumde cubugu kendiliginden bolmesin
    tablo("FRAME AUTO MESH ASSIGNMENTS", [{"Frame": q + 1, "AutoMesh": "No"} for q in range(len(C.el))])
    ev = lambda b: "Yes" if b else "No"
    tablo("FRAME RELEASE ASSIGNMENTS 1 - GENERAL", [{"Frame": q + 1, "PI": "No", "V2I": "No", "V3I": "No", "TI": ev(3 in e[4]), "M2I": ev(5 in e[4]), "M3I": ev(4 in e[4]), "PJ": "No", "V2J": "No", "V3J": "No",
          "TJ": ev(9 in e[4]), "M2J": ev(11 in e[4]), "M3J": ev(10 in e[4]), "PartialFix": "No"} for q, e in enumerate(C.el) if e[4]])
    tablo("JOINT RESTRAINT ASSIGNMENTS", [{"Joint": q + 1, **{a: ev(6 * q + d in C.sabit) for d, a in enumerate(("U1", "U2", "U3", "R1", "R2", "R3"))}} for q in sorted({d // 6 for d in C.sabit})])
    g = {}
    for q in kul:
        g.setdefault(C._bul(q), []).append(q)
    g = [v for v in g.values() if len(v) > 1]
    tablo("CONSTRAINT DEFINITIONS - BODY", [{"Name": f"RB{k}", "CoordSys": "GLOBAL", **{a: "Yes" for a in ("UX", "UY", "UZ", "RX", "RY", "RZ")}} for k in range(len(g))])
    tablo("CONSTRAINT DEFINITIONS - DIAPHRAGM", [{"Name": f"DIY{k}", "CoordSys": "GLOBAL", "Axis": "Z", "MultiLevel": "No"} for k in range(len(C.diyafram))])
    ms = {d // 6 for d in C.sabit}
    tablo("JOINT CONSTRAINT ASSIGNMENTS", [{"Joint": q + 1, "Constraint": f"RB{k}", "Type": "Body"} for k, v in enumerate(g) for q in v]
          + [{"Joint": q + 1, "Constraint": f"DIY{k}", "Type": "Diaphragm"} for k, v in enumerate(C.diyafram) for q in sorted({C._bul(a) for a in v} - ms)])
    tablo("LOAD PATTERN DEFINITIONS", [{"LoadPat": n(d), "DesignType": TIP.get(d, "Wind"), "SelfWtMult": 0, **({"AutoLoad": "None"} if d[0] == "W" else {})} for d in durum])
    tablo("LOAD CASE DEFINITIONS", [{"Case": n(d), "Type": "LinStatic", "InitialCond": "Zero", "RunCase": "Yes"} for d in durum])
    tablo("CASE - STATIC 1 - LOAD ASSIGNMENTS", [{"Case": n(d), "LoadType": '"Load pattern"', "LoadName": n(d), "LoadSF": 1} for d in durum])
    dag, nok = [], []
    for d in durum:
        if d in Y.W:
            for q, w in enumerate(Y.W[d]):
                for e in range(3):
                    if abs(w[e]) > 1e-7:
                        dag.append({"Frame": q + 1, "LoadPat": n(d), "CoordSys": "GLOBAL", "Type": "Force", "Dir": "XYZ"[e], "DistType": "RelDist", "RelDistA": 0, "RelDistB": 1, "FOverLA": r(w[e]), "FOverLB": r(w[e])})
        if d in Y.F:
            F = Y.F[d].reshape(-1, 6)
            for q in np.flatnonzero(np.abs(F).max(1) > 1e-6):
                nok.append({"Joint": q + 1, "LoadPat": n(d), "CoordSys": "GLOBAL", **{a: r(F[q][i] / (1e3 if i < 3 else 1e6)) for i, a in enumerate(("F1", "F2", "F3", "M1", "M2", "M3"))}})
    tablo("FRAME LOADS - DISTRIBUTED", dag)
    tablo("JOINT LOADS - FORCE", nok)
    kom = []
    for k, (b, kat, dep) in enumerate(b for b in birlesim if not b[2]):
        for i, (d, c) in enumerate(kat.items()):
            kom.append({"ComboName": f"B{k + 1}", **({"ComboType": '"Linear Add"'} if not i else {}), "CaseType": '"Linear Static"', "CaseName": n(d), "ScaleFactor": r(c)})
    tablo("COMBINATION DEFINITIONS", kom)
    if deprem is not None:
        tablo("JOINT ADDED MASS ASSIGNMENTS", [{"Joint": q + 1, "CoordSys": "GLOBAL", "Mass1": r(deprem[q]), "Mass2": r(deprem[q]), "Mass3": 0, "MMI1": 0, "MMI2": 0, "MMI3": 0} for q in np.flatnonzero(deprem > 1e-12)])
        tablo("MASS SOURCE", [{"MassSource": "MSSSRC1", "Elements": "Yes", "Masses": "Yes", "Loads": "No", "IsDefault": "Yes"}])
    o.append("END TABLE DATA")
    with open(yol, "w", encoding="cp1254", errors="replace", newline="\r\n") as f:
        f.write("\n".join(o) + "\n")
