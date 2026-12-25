"""Kesit degerleri. Tekla katalogunda olmayanlar (burulma, plastik modul) boyutlardan hesaplanir. mm."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Kesit:
    A: float
    Iy: float    # kuvvetli eksen
    Iz: float    # zayif eksen
    It: float
    Wply: float
    Wplz: float
    h: float
    b: float
    tw: float
    tf: float
    tahmini: bool = False


def kesit(s: dict) -> Kesit:
    g = lambda *k: next((float(s[i]) for i in k if s.get(i, 0) and float(s[i]) > 0), 0.0)
    t, h, b = s.get("type"), g("HEIGHT"), g("WIDTH")
    tw = g("P_WEB_THICKNESS", "P_PLATE_THICKNESS", "WEB_THICKNESS")
    tf = g("P_FLANGE_THICKNESS", "P_PLATE_THICKNESS", "FLANGE_THICKNESS") or tw
    r = g("P_ROUNDING_RADIUS_1")
    if t in ("RO", "RU"):
        d = g("P_DIAMETER") or h or b
        i = d - 2 * tw if t == "RO" and 0 < 2 * tw < d else 0.0
        A, I = math.pi / 4 * (d * d - i * i), math.pi / 64 * (d**4 - i**4)
        W = (d**3 - i**3) / 6
        v = (A, I, I, 2 * I, W, W)
        h = b = d
    elif t == "M":
        hi, bi = h - 2 * tw, b - 2 * tw
        am = (h - tw) * (b - tw)
        v = (h * b - hi * bi, (b * h**3 - bi * hi**3) / 12, (h * b**3 - hi * bi**3) / 12, 4 * am * am * tw / (2 * (h + b - 2 * tw)),
             (b * h * h - bi * hi * hi) / 4, (h * b * b - hi * bi * bi) / 4)
    else:
        ic = h - 2 * tf
        kose = (4 - math.pi) * r * r if t == "I" else 0.0
        z = h / 2 - tf - 0.2234 * r
        n = 2 if t == "I" else 1
        A = 2 * b * tf + ic * tw + kose
        Iy = tw * ic**3 / 12 + 2 * b * tf * ((h - tf) / 2) ** 2 + 2 * b * tf**3 / 12 + kose * z * z
        Iz = 2 * tf * b**3 / 12 + ic * tw**3 / 12 if n == 2 else 2 * tf * b**3 / 12 * 0.6
        v = (A, Iy, Iz, (2 * b * tf**3 + ic * tw**3) / 3, b * tf * (h - tf) + tw * ic * ic / 4 + kose * z, tf * b * b / 2 + ic * tw * tw / 4)
    k = (g("P_CROSS_SECTION_AREA"), g("P_MOMENT_OF_INERTIA_X"), g("P_MOMENT_OF_INERTIA_Y"), g("P_TORSIONAL_CONSTANT"),
         g("P_PLASTIC_MODULUS_X"), g("P_PLASTIC_MODULUS_Y"))
    return Kesit(*[a or x for a, x in zip(k, v)], h, b, tw, tf, not (k[0] and k[1] and k[2]))


def _cokgen(p):
    """Kapali cokgenin alan, birinci ve ikinci momentleri (isaretli)."""
    x, y = p[:, 0], p[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    c = x * y1 - x1 * y
    return np.array([c.sum() / 2, ((x + x1) * c).sum() / 6, ((y + y1) * c).sum() / 6, ((x * x + x * x1 + x1 * x1) * c).sum() / 12, ((y * y + y * y1 + y1 * y1) * c).sum() / 12])


def _ust(p, y0):
    """Cokgenin y > y0 kismi (Sutherland-Hodgman)."""
    out = []
    for a, b in zip(p, np.roll(p, -1, 0)):
        if a[1] >= y0:
            out.append(a)
        if (a[1] >= y0) != (b[1] >= y0):
            out.append(a + (b - a) * (y0 - a[1]) / (b[1] - a[1]))
    return np.array(out) if len(out) > 2 else np.zeros((3, 2))


def cokgenden(halkalar):
    """Kesit cokgenlerinden (y yatay, z dusey) A, Iy, Iz, Wply, Wplz. Ilk halka dis, digerleri delik."""
    H = []
    for k, q in enumerate(halkalar):
        q = np.asarray(q, float)
        H.append(q if (_cokgen(q)[0] > 0) == (k == 0) else q[::-1])
    A, Sy, Sz, Iyy, Izz = sum(_cokgen(q) for q in H)
    cy, cz = Sy / A, Sz / A

    def plastik(e):
        G = [q if e == 1 else q[:, ::-1] * [1, 1] for q in H]
        yon = 1 if e == 1 else -1                            # eksen degisince isaret doner
        a, b = min(q[:, 1].min() for q in G), max(q[:, 1].max() for q in G)
        for _ in range(60):
            m = (a + b) / 2
            ust = sum(_cokgen(_ust(q, m))[0] for q in G) * yon
            a, b = (m, b) if ust > A / 2 else (a, m)
        m = (a + b) / 2
        u = sum(_cokgen(_ust(q, m)) for q in G) * yon
        top = sum(_cokgen(q) for q in G) * yon
        return (u[2] - m * u[0]) + (m * (A - u[0]) - (top[2] - u[2]))
    return A, Izz - A * cz * cz, Iyy - A * cy * cy, plastik(1), plastik(0)


def tamamla(h, cubuklar):
    """Tekla katalogunda alan/atalet degeri olmayan profilleri, parcanin 3B uc yuzeyinden hesaplar."""
    eksik = {p for p, s in h.secs.items() if not (s.get("P_CROSS_SECTION_AREA") and s.get("P_MOMENT_OF_INERTIA_X") and s.get("P_MOMENT_OF_INERTIA_Y"))}
    for c in cubuklar.values():
        if c.profil not in eksik:
            continue
        z = np.asarray(c.yerel, float)
        y = np.cross(z, c.yon)
        en, bul = 0.0, None
        for f in h.parts[c.id]["f"]:
            q = [np.array(l, float) for l in f]
            n = np.cross(q[0] - q[0][0], np.roll(q[0], -1, 0) - q[0][0]).sum(0)
            a = np.linalg.norm(n)
            if a > 0 and abs(n @ c.yon) / a > 0.9999 and a > en:
                en, bul = a, q
        if bul is None:
            continue
        o = bul[0][0]
        A, Iy, Iz, Wy, Wz = cokgenden([np.c_[(l - o) @ y, (l - o) @ z] for l in bul])
        s = h.secs[c.profil]
        t = s.get("P_PLATE_THICKNESS") or s.get("WEB_THICKNESS") or 0
        s.update(P_CROSS_SECTION_AREA=A, P_MOMENT_OF_INERTIA_X=Iy, P_MOMENT_OF_INERTIA_Y=Iz, P_PLASTIC_MODULUS_X=Wy, P_PLASTIC_MODULUS_Y=Wz, kaynak="3B kesit")
        if s.get("type") not in ("M", "RO", "RU") and t:
            s["P_TORSIONAL_CONSTANT"] = A * t * t / 3            # ince cidarli acik kesit
        eksik.discard(c.profil)
    return eksik
