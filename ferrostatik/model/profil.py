"""Programda denenen profiller: hazir seriler (EN 10365 olculeri), yazilan adi kesite cevirme, tahmini doluluk. Tekla modeli degismez."""
from __future__ import annotations

import math
import re

from ..codes import celik, ince
from ..solver.kesit import cokgenden, kesit

# h: (h, b, tw, tf, r, kg/m)
IPE = {80: (80, 46, 3.8, 5.2, 5, 6.0), 100: (100, 55, 4.1, 5.7, 7, 8.1), 120: (120, 64, 4.4, 6.3, 7, 10.4), 140: (140, 73, 4.7, 6.9, 7, 12.9), 160: (160, 82, 5.0, 7.4, 9, 15.8),
       180: (180, 91, 5.3, 8.0, 9, 18.8), 200: (200, 100, 5.6, 8.5, 12, 22.4), 220: (220, 110, 5.9, 9.2, 12, 26.2), 240: (240, 120, 6.2, 9.8, 15, 30.7), 270: (270, 135, 6.6, 10.2, 15, 36.1),
       300: (300, 150, 7.1, 10.7, 15, 42.2), 330: (330, 160, 7.5, 11.5, 18, 49.1), 360: (360, 170, 8.0, 12.7, 18, 57.1), 400: (400, 180, 8.6, 13.5, 21, 66.3), 450: (450, 190, 9.4, 14.6, 21, 77.6),
       500: (500, 200, 10.2, 16.0, 21, 90.7), 550: (550, 210, 11.1, 17.2, 24, 106), 600: (600, 220, 12.0, 19.0, 24, 122)}
HEA = {100: (96, 100, 5, 8, 12, 16.7), 120: (114, 120, 5, 8, 12, 19.9), 140: (133, 140, 5.5, 8.5, 12, 24.7), 160: (152, 160, 6, 9, 15, 30.4), 180: (171, 180, 6, 9.5, 15, 35.5),
       200: (190, 200, 6.5, 10, 18, 42.3), 220: (210, 220, 7, 11, 18, 50.5), 240: (230, 240, 7.5, 12, 21, 60.3), 260: (250, 260, 7.5, 12.5, 24, 68.2), 280: (270, 280, 8, 13, 24, 76.4),
       300: (290, 300, 8.5, 14, 27, 88.3), 320: (310, 300, 9, 15.5, 27, 97.6), 340: (330, 300, 9.5, 16.5, 27, 105), 360: (350, 300, 10, 17.5, 27, 112), 400: (390, 300, 11, 19, 27, 125),
       450: (440, 300, 11.5, 21, 27, 140), 500: (490, 300, 12, 23, 27, 155)}
HEB = {100: (100, 100, 6, 10, 12, 20.4), 120: (120, 120, 6.5, 11, 12, 26.7), 140: (140, 140, 7, 12, 12, 33.7), 160: (160, 160, 8, 13, 15, 42.6), 180: (180, 180, 8.5, 14, 15, 51.2),
       200: (200, 200, 9, 15, 18, 61.3), 220: (220, 220, 9.5, 16, 18, 71.5), 240: (240, 240, 10, 17, 21, 83.2), 260: (260, 260, 10, 17.5, 24, 93.0), 280: (280, 280, 10.5, 18, 24, 103),
       300: (300, 300, 11, 19, 27, 117), 320: (320, 300, 11.5, 20.5, 27, 127), 340: (340, 300, 12, 21.5, 27, 134), 360: (360, 300, 12.5, 22.5, 27, 142), 400: (400, 300, 13.5, 24, 27, 155),
       450: (450, 300, 14, 26, 27, 171), 500: (500, 300, 14.5, 28, 27, 187)}
# h: (b, tw, tf, A cm2, Iy cm4, Iz cm4); baslik egimli oldugu icin tablo degerleri
UPN = {80: (45, 6, 8, 11.0, 106, 19.4), 100: (50, 6, 8.5, 13.5, 206, 29.3), 120: (55, 7, 9, 17.0, 364, 43.2), 140: (60, 7, 10, 20.4, 605, 62.7), 160: (65, 7.5, 10.5, 24.0, 925, 85.3),
       180: (70, 8, 11, 28.0, 1350, 114), 200: (75, 8.5, 11.5, 32.2, 1910, 148), 220: (80, 9, 12.5, 37.4, 2690, 197), 240: (85, 9.5, 13, 42.3, 3600, 248), 260: (90, 10, 14, 48.3, 4820, 317),
       280: (95, 10, 15, 53.3, 6280, 399), 300: (100, 10, 16, 58.8, 8030, 495)}
SERI = {"IPE": IPE, "HEA": HEA, "HEB": HEB}
KUTU = [(h, t) for h, T in ((40, (2, 3)), (50, (2, 3, 4)), (60, (3, 4, 5)), (70, (3, 4, 5)), (80, (3, 4, 5, 6)), (90, (3, 4, 5, 6)), (100, (3, 4, 5, 6, 8)), (120, (4, 5, 6, 8, 10)), (140, (5, 6, 8, 10)), (150, (5, 6, 8, 10)),
                           (160, (5, 6, 8, 10)), (180, (6, 8, 10)), (200, (6, 8, 10, 12))) for t in T]
KORNIYER = [(40, 4), (50, 5), (60, 6), (70, 7), (80, 8), (90, 9), (100, 10), (120, 12), (150, 15)]
_S = r"(\d+(?:[.,]\d+)?)"


def _yaz(v):
    return f"{v:g}"


def coz(ad, h=None):
    """Profil adi -> kesit verisi (Tekla'dan gelenle ayni alanlar) ya da None. Modeldeki profil varsa onun degerleri kullanilir."""
    ad = ad.strip()
    if h is not None:
        k = next((k for k, s in h.secs.items() if k.upper() == ad.upper() and s.get("type") in ("I", "U", "L", "M", "RO", "RU", "C", "ZZ") and s.get("P_CROSS_SECTION_AREA")), None)
        if k:
            return {**h.secs[k], "p": k}
    a = ad.upper().replace(" ", "").replace("×", "X").replace("*", "X")
    if m := re.fullmatch(r"(IPE|HEA|HEB)(\d+)", a):
        q = SERI[m[1]].get(int(m[2]))
        if not q:
            return None
        s = {"type": "I", "HEIGHT": q[0], "WIDTH": q[1], "P_WEB_THICKNESS": q[2], "P_FLANGE_THICKNESS": q[3], "P_ROUNDING_RADIUS_1": q[4]}
        return _tam(a, s)
    if m := re.fullmatch(r"UPN?(\d+)", a):
        q = UPN.get(int(m[1]))
        if not q:
            return None
        return _tam("UPN" + m[1], {"type": "U", "HEIGHT": int(m[1]), "WIDTH": q[0], "P_WEB_THICKNESS": q[1], "P_FLANGE_THICKNESS": q[2], "P_CROSS_SECTION_AREA": q[3] * 1e2, "P_MOMENT_OF_INERTIA_X": q[4] * 1e4, "P_MOMENT_OF_INERTIA_Y": q[5] * 1e4})
    sayi = lambda m, *k: [float(m[i].replace(",", ".")) for i in k]
    m, n = re.fullmatch(rf"(?:CC?|ZZ?){_S}-{_S}-{_S}-{_S}", a), re.fullmatch(rf"(?:CC?|ZZ?){_S}X{_S}X{_S}X{_S}", a)
    if m or n:                                               # Tekla: yukseklik-kalinlik-dudak-genislik; elle: yukseklik x genislik x dudak x kalinlik
        H, b, c, t = sayi(m, 1, 4, 3, 2) if m else sayi(n, 1, 2, 3, 4)
        z = a[0] == "Z"
        k, _ = ince.kesit(H, b, c, t, 235.0, z=z)
        return k and {"k": "sec", "p": f"{'ZZ' if z else 'CC'}{_yaz(H)}-{_yaz(t)}-{_yaz(c)}-{_yaz(b)}", "type": "ZZ" if z else "C", "HEIGHT": H, "WIDTH": b, "P_PLATE_THICKNESS": t, "P_CROSS_SECTION_AREA": float(k.A), "P_MOMENT_OF_INERTIA_X": float(k.Iy),
                      "P_MOMENT_OF_INERTIA_Y": float(k.Iz), "P_TORSIONAL_CONSTANT": float(k.It), "P_PLASTIC_MODULUS_X": float(k.Wy), "P_PLASTIC_MODULUS_Y": float(k.Wz)}
    if m := re.fullmatch(rf"(P|CFRHS|CFSHS|RHS|SHS|KUTU){_S}X{_S}(?:X{_S})?", a):
        H, b, t = sayi(m, 2, 3, 4) if m[4] else sayi(m, 2, 2, 3)
        return _tam(f"{'P' if m[1] == 'KUTU' else m[1]}{_yaz(H)}*{_yaz(b)}*{_yaz(t)}", {"type": "M", "HEIGHT": H, "WIDTH": b, "P_PLATE_THICKNESS": t}) if 0 < 2 * t < min(H, b) else None
    if m := re.fullmatch(rf"L{_S}X{_S}(?:X{_S})?", a):
        H, b, t = sayi(m, 1, 2, 3) if m[3] else sayi(m, 1, 1, 2)
        if not 0 < t < min(H, b):
            return None
        A, Iy, Iz, Wy, Wz = map(float, cokgenden([[(0, 0), (b, 0), (b, t), (t, t), (t, H), (0, H)]]))
        return {"k": "sec", "p": f"L{_yaz(H)}*{_yaz(b)}*{_yaz(t)}", "type": "L", "HEIGHT": H, "WIDTH": b, "P_PLATE_THICKNESS": t, "P_CROSS_SECTION_AREA": A, "P_MOMENT_OF_INERTIA_X": Iy, "P_MOMENT_OF_INERTIA_Y": Iz,
                "P_TORSIONAL_CONSTANT": A * t * t / 3, "P_PLASTIC_MODULUS_X": Wy, "P_PLASTIC_MODULUS_Y": Wz}
    if m := re.fullmatch(rf"(PD|O|CHS){_S}X{_S}", a):
        d, t = sayi(m, 2, 3)
        return _tam(f"{m[1]}{_yaz(d)}*{_yaz(t)}", {"type": "RO", "HEIGHT": d, "WIDTH": d, "P_DIAMETER": d, "P_PLATE_THICKNESS": t}) if 0 < 2 * t < d else None
    if m := re.fullmatch(rf"D{_S}", a):
        d, = sayi(m, 1)
        return _tam(f"D{_yaz(d)}", {"type": "RU", "HEIGHT": d, "WIDTH": d, "P_DIAMETER": d}) if d > 0 else None
    return None


def _tam(ad, s):
    k = kesit(s)
    return {"k": "sec", "p": ad, "P_CROSS_SECTION_AREA": k.A, "P_MOMENT_OF_INERTIA_X": k.Iy, "P_MOMENT_OF_INERTIA_Y": k.Iz, "P_TORSIONAL_CONSTANT": k.It, "P_PLASTIC_MODULUS_X": k.Wply, "P_PLASTIC_MODULUS_Y": k.Wplz, **s}


def kg_m(s):
    return kesit(s).A * 7.85e-3


def adaylar(s, h):
    """Ayni turden denenebilecek profiller, hafiften agira. Adi taninmayan seride bos."""
    ad, t = s["p"].upper(), s["type"]
    if t == "I":
        L = [f"{k}{n}" for k in (("IPE",) if ad.startswith("IPE") else ("HEA", "HEB") if ad.startswith("HE") else SERI) for n in SERI[k]]
    elif t == "U":
        L = [f"UPN{n}" for n in UPN]
    elif t == "M":
        on = next((o for o in ("CFRHS", "CFSHS", "RHS", "SHS") if ad.startswith(o)), "P")
        L = [f"{on}{a}*{a}*{k}" for a, k in KUTU]
    elif t == "L" and ad.startswith("L"):
        L = [f"L{a}*{a}*{k}" for a, k in KORNIYER]
    elif t in ("C", "ZZ"):
        H, b, k = s["HEIGHT"], s["WIDTH"], s["P_PLATE_THICKNESS"]
        c = round(ince.dudak(H, b, k, kesit(s).A), 1)
        L = [f"{'ZZ' if t == 'ZZ' else 'CC'}{_yaz(a)}-{_yaz(q)}-{_yaz(d)}-{_yaz(e)}" for a in sorted({H, 160, 180, 200, 220, 250, 300}) for q in sorted({k, 1.5, 2, 2.5, 3}) for d, e in ((c, b), (c + 5, b + 20))]
    else:
        L = []
    v = {q["p"]: q for q in (coz(a, h) for a in [s["p"], *L]) if q and q["type"] == t}
    g = kg_m(s)
    return sorted((q for q in v.values() if 0.55 * g <= kg_m(q) <= 2.6 * g), key=kg_m)


def _doluluk(s, c, x, cd):
    """Belirleyen ic kuvvetlerle sade etkilesim; yalniz iki profili oranlamak icin."""
    Ly, Lz, Lb = x.boy
    N, My, Mz = abs(x.N) * 1e3, x.My * 1e6, x.Mz * 1e6
    if s["type"] in ("C", "ZZ"):
        t = s["P_PLATE_THICKNESS"]
        Fy = celik.akma(c.malzeme, t)
        k = Fy and ince.kesit(s["HEIGHT"], s["WIDTH"], max(ince.dudak(s["HEIGHT"], s["WIDTH"], t, s["P_CROSS_SECTION_AREA"]), 0.0), t, Fy, z=s["type"] == "ZZ")[0]
        if not k:
            return None
        M = ince.FI * Fy * k.Weff
        if Lz > 1 and k.z:
            return None
        if Lz > 1:
            return N / ince.basinc(k, Ly, Lz, max(Lb, 1.0)) + My / ince.egilme_serbest(k, max(Lb, 1.0), True) + Mz / (ince.FI * Fy * k.Wz)
        if x.neden.startswith("Serbest"):
            M *= ince.kaldirma(k, ince.serbest_baslik(k, cd or 0.0), max(Lb, Ly))[0]
        return My / M + N / (ince.FI * Fy * k.Aeff)
    e = celik.enkesit(s)[0]
    Fy = e and celik.akma(c.malzeme, max(e.k.tw, e.k.tf))
    if not Fy:
        return None
    P = celik.basinc(e, Fy, max(Ly, 1.0), max(Lz, 1.0))[0] if x.N > 0 else celik.cekme(e, Fy)
    lt, d = celik.egilme_parca(e, Fy, max(Lb, 1.0))
    if min(P, lt, d) <= 0:
        return None
    a, m = N / P, My / min(x.Cb * lt, d) + Mz / celik.egilme_z(e, Fy, max(Ly, Lz, 1.0))
    return a + 8 / 9 * m if a >= 0.2 else a / 2 + m


def tahmin(eski, yeni, c, x, cd=None):
    """Yeni profille yaklasik doluluk (ic kuvvetler ayni kalirsa). Kesme ve yapim asamasinda None."""
    if x is None or x.oran is None or x.neden == "Kesme" or "Beton" in x.neden:
        return None
    a, b = _doluluk(eski, c, x, cd), _doluluk(yeni, c, x, cd)
    return x.oran * b / a if a and b and math.isfinite(b / a) else None
