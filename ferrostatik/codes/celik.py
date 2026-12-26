"""Celik kesit dayanimlari, YDKT. Kaynak: CYTHYE (RG 04.02.2016/29614, deg. 15.02.2018), denklem numaralari yonetmeliktekiler. N, mm."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..solver.kesit import Kesit, kesit

E, G = 200000.0, 77200.0
# Tablo 2.1A / 2.1B: (t <= 40 mm, 40 < t <= 80 mm)
_FY = {"235": (235, 215), "275": (275, 255), "355": (355, 335), "420": (420, 390), "450": (440, 410), "460": (460, 430)}
_ESKI = {"37": "235", "44": "275", "52": "355"}               # St 37 / St 44 / St 52
ERW = 0.93                                                    # 5.4.2: elektrik direnc kaynakli boru ve kutuda tasarim kalinligi
NARIN_BASINC, NARIN_CEKME = 200.0, 300.0                      # 8.1.1, 7.1.1


def akma(malzeme: str, t: float):
    """Akma gerilmesi N/mm2; taninmayan malzemede None (deger uydurulmaz)."""
    m = re.match(r"\s*S\s*-?(235|275|355|420|450|460)(?!\d)", malzeme, re.I)
    e = re.match(r"\s*(?:R?St|Fe)\s*-?\s*(37|44|52)(?!\d)", malzeme, re.I)
    k = m.group(1) if m else _ESKI[e.group(1)] if e else None
    return None if k is None or t > 80 else float(_FY[k][t > 40])


@dataclass
class Enkesit:
    """Bir profilin tahkikte kullanilan buyuklukleri."""
    tip: str                      # I | U | M | RO | RU | L
    k: Kesit
    r: float = 0.0
    Cw: float = 0.0
    x0: float = 0.0               # U: kayma merkezi - agirlik merkezi
    imin: float = 0.0             # L: zayif asal eksen atalet yaricapi
    Wey: float = 0.0              # elastik mukavemet, kuvvetli eksen
    Wez: float = 0.0

    @property
    def iy(self):
        return math.sqrt(self.k.Iy / self.k.A)

    @property
    def iz(self):
        return math.sqrt(self.k.Iz / self.k.A)


def enkesit(s: dict):
    """Profil verisinden Enkesit; CYTHYE kapsaminda degilse (None, neden)."""
    tip = s.get("type")
    k = kesit(s)
    if tip in ("C", "ZZ"):                                            # tahkik.py bunu ince.py ile kontrol eder
        return None, "Soğuk şekillendirilmiş profilin ölçüleri okunamadı"
    if tip == "Z":
        return None, "Tekla kesit türünü vermedi; Z aşıksa adı ZZ200-2-20-70 (yükseklik-kalınlık-dudak-genişlik) biçiminde olmalı"
    if tip not in ("I", "U", "M", "RO", "RU", "L"):
        return None, "Bu kesit türü için kontrol yok"
    if min(k.A, k.Iy, k.Iz, k.h, k.b) <= 0 or tip != "RU" and k.tw <= 0:
        return None, "Kesit ölçüleri Tekla'da eksik"
    r = float(s.get("P_ROUNDING_RADIUS_1") or 0)
    if tip in ("M", "RO"):                                    # katalog degerleri kalinlik oraninda azaltilir
        d = {"type": tip, "HEIGHT": k.h, "WIDTH": k.b, "P_DIAMETER": k.h}
        a, b = (kesit({**d, "P_PLATE_THICKNESS": k.tw * o}) for o in (1.0, ERW))
        v = [getattr(k, n) * getattr(b, n) / getattr(a, n) for n in ("A", "Iy", "Iz", "It", "Wply", "Wplz")]
        k = Kesit(*v, k.h, k.b, k.tw * ERW, k.tw * ERW)
    e = Enkesit(tip, k, r, Wey=k.Iy / (k.h / 2), Wez=k.Iz / (k.b / 2))
    h0 = k.h - k.tf
    if tip == "I":
        e.Cw = k.Iz * h0**2 / 4                               # Denk. 8.13
    elif tip == "U":
        bf = k.b - k.tw / 2
        xc = (2 * k.b * k.tf * k.b / 2 + (k.h - 2 * k.tf) * k.tw * k.tw / 2) / (2 * k.b * k.tf + (k.h - 2 * k.tf) * k.tw)
        m = 3 * bf**2 * k.tf / (6 * bf * k.tf + h0 * k.tw)    # kayma merkezi, govde ekseninden
        e.x0 = xc - k.tw / 2 + m
        e.Cw = k.tf * bf**3 * h0**2 / 12 * (3 * bf * k.tf + 2 * h0 * k.tw) / (6 * bf * k.tf + h0 * k.tw)
        A = 2 * k.b * k.tf + (k.h - 2 * k.tf) * k.tw          # egimli baslik (UPN): paralel baslik formulu gercek atalete oranlanir
        Iz = 2 * k.tf * k.b**3 / 3 + (k.h - 2 * k.tf) * k.tw**3 / 3 - A * xc**2
        e.Cw *= min(k.Iz / Iz, 1.0)
        e.Wez = k.Iz / (k.b - xc)
    elif tip == "L":
        t = k.tw
        P = ((k.b * t, k.b / 2, t / 2), ((k.h - t) * t, t / 2, t + (k.h - t) / 2))
        A = sum(p[0] for p in P)
        yc, zc = (sum(p[0] * p[q] for p in P) / A for q in (1, 2))
        Iyz = sum(p[0] * (p[1] - yc) * (p[2] - zc) for p in P)
        o = (k.Iy + k.Iz) / 2
        e.imin = math.sqrt((o - math.hypot((k.Iy - k.Iz) / 2, Iyz)) / k.A)
        e.Wey, e.Wez = k.Iy / (k.h - zc), k.Iz / (k.b - yc)
    return e, ""


def _fcr(Fe, Fy):                                             # Denk. 8.2, 8.3
    return 0.658 ** (Fy / Fe) * Fy if Fy / Fe <= 2.25 else 0.877 * Fe


def _parcalar(e, Fy):
    """Basinctaki enkesit parcalari: (genislik, kalinlik, adet, lambda_r, c1, c2) - Tablo 5.1A, 8.2."""
    k, q = e.k, math.sqrt(E / Fy)
    if e.tip in ("I", "U"):
        b = k.b / 2 if e.tip == "I" else k.b
        return [(b, k.tf, 4 if e.tip == "I" else 2, 0.56 * q, 0.22, 1.49), (k.h - 2 * k.tf - 2 * e.r, k.tw, 1, 1.49 * q, 0.18, 1.31)]
    if e.tip == "M":
        return [(k.b - 3 * k.tw, k.tw, 2, 1.40 * q, 0.20, 1.38), (k.h - 3 * k.tw, k.tw, 2, 1.40 * q, 0.20, 1.38)]
    if e.tip == "L":
        return [(k.h, k.tw, 1, 0.45 * q, 0.22, 1.49), (k.b, k.tw, 1, 0.45 * q, 0.22, 1.49)]
    return []


def etkin_alan(e, Fy, Fcr):                                   # 8.5
    k = e.k
    if e.tip == "RO":
        x = k.h / k.tw
        return k.A if x <= 0.11 * E / Fy else (0.038 * E / (Fy * x) + 2 / 3) * k.A if x < 0.45 * E / Fy else 0.0
    A = k.A
    for b, t, n, lr, c1, c2 in _parcalar(e, Fy):
        if b / t > lr * math.sqrt(Fy / Fcr):                  # Denk. 8.24, 8.25
            f = math.sqrt((c2 * lr / (b / t)) ** 2 * Fy / Fcr)
            A -= n * t * (b - min(b, b * (1 - c1 * f) * f))
    return max(A, 0.0)


def basinc(e, Fy, Ly, Lz, orgu=False):
    """(tasarim basinc dayanimi, narinlik). Ly: kuvvetli eksen etrafinda, Lz: zayif eksen etrafinda burkulma boyu."""
    k = e.k
    if e.tip == "L":
        lam = max(Ly / e.iy, Lz / e.iz, min(Ly, Lz) / e.imin)
        L = max(Ly, Lz)
        if orgu and max(k.h, k.b) / min(k.h, k.b) <= 1.7:     # 8.3 (1); kisa kol uzerinden baglanma dahil
            x = L / min(e.iy, e.iz)
            y = 72 + 0.75 * x if x <= 80 else 32 + 1.25 * x
            y += 4 * ((max(k.h, k.b) / min(k.h, k.b)) ** 2 - 1)
            y = max(y, 0.95 * L / e.imin)
            lam = y if y <= NARIN_BASINC else max(lam, y)
        Fe = math.pi**2 * E / lam**2
        if max(k.h, k.b) / k.tw > 0.71 * math.sqrt(E / Fy):   # ince kollu: egilmeli-burulmali (kollarin birlesiminde Cw = 0)
            xo2 = 2 * ((k.h + k.b) / 8) ** 2
            io2 = xo2 + (k.Iy + k.Iz) / k.A
            Fe = _fbb(Fe, G * k.It / (k.A * io2), 1 - xo2 / io2)
    else:
        lam = max(Ly / e.iy, Lz / e.iz)
        Fe = math.pi**2 * E / lam**2
        if e.tip == "U":                                      # Denk. 8.6, simetri ekseni kuvvetli eksen
            io2 = e.x0**2 + (k.Iy + k.Iz) / k.A
            Fez = (math.pi**2 * E * e.Cw / Lz**2 + G * k.It) / (k.A * io2)
            Fe = min(Fe, _fbb(math.pi**2 * E / (Ly / e.iy) ** 2, Fez, 1 - e.x0**2 / io2))
    F = _fcr(Fe, Fy)
    return 0.9 * F * etkin_alan(e, Fy, F), lam


def _fbb(a, z, H):
    return (a + z) / (2 * H) * (1 - math.sqrt(max(1 - 4 * a * z * H / (a + z) ** 2, 0)))


def cekme(e, Fy):                                             # Denk. 7.2 (net kesit ayri: birlesim kontrolu)
    return 0.9 * Fy * e.k.A


def _ara(lam, lp, lr, Mp, My):                                # Denk. 9.9, 9.40
    return Mp if lam <= lp else Mp - (Mp - 0.7 * My) * (lam - lp) / (lr - lp)


def egilme_y(e, Fy, Lb):
    """Kuvvetli eksen etrafinda tasarim moment dayanimi, Cb = 1.0. Lb: basinc basligi yanal tutulmayan boy."""
    return min(egilme_parca(e, Fy, Lb))


def egilme_parca(e, Fy, Lb):
    """(yanal burulmali burkulma dayanimi Cb = 1 icin, diger sinir durumlarin en kucugu); dayanim = min(Cb * ilk, ikinci)."""
    k, q = e.k, math.sqrt(E / Fy)
    if e.tip in ("M", "RO", "RU", "L"):                       # moment yayilisi hesaba katilmaz
        M = 0.9 * (_kutu(k.h, k.b, k.tw, k.Iy, k.Wply, e.Wey, Fy) if e.tip == "M" else _korniyer(k.h, k.tw, e.Wey, Fy, Lb) if e.tip == "L" else _boru(e, Fy))
        return M, M
    Mp, We = Fy * k.Wply, e.Wey
    Mp = min(Mp, 1.6 * Fy * We)
    h0 = k.h - k.tf
    c = 1.0 if e.tip == "I" else h0 / 2 * math.sqrt(k.Iz / e.Cw)                             # Denk. 9.7
    its = math.sqrt(math.sqrt(k.Iz * e.Cw) / We)                                             # Denk. 9.8a
    x = k.It * c / (We * h0)
    Lp = 1.76 * e.iz * q                                                                     # Denk. 9.6a
    Lr = 1.95 * its * E / (0.7 * Fy) * math.sqrt(x + math.sqrt(x * x + 6.76 * (0.7 * Fy / E) ** 2))   # Denk. 9.6b
    if Lb <= Lp:
        Ml = Mp
    elif Lb <= Lr:
        Ml = Mp - (Mp - 0.7 * Fy * We) * (Lb - Lp) / (Lr - Lp)                               # Denk. 9.3
    else:
        Ml = math.pi**2 * E / (Lb / its) ** 2 * math.sqrt(1 + 0.078 * x * (Lb / its) ** 2) * We   # Denk. 9.4, 9.5
    Mn = Mp
    lf = (k.b / 2 if e.tip == "I" else k.b) / k.tf
    hw = (k.h - 2 * k.tf - 2 * e.r) / k.tw
    if lf > 1.0 * q:                                                                         # Denk. 9.10
        Mn = min(Mn, 0.9 * E * min(max(4 / math.sqrt(hw), 0.35), 0.76) * We / lf**2)
    else:
        Mn = min(Mn, _ara(lf, 0.38 * q, 1.0 * q, Mp, Fy * We))
    if hw > 3.76 * q:                                        # kompakt olmayan govde: guvenli tarafta elastik sinir
        Mn = min(Mn, Fy * We) if hw <= 5.70 * q else 0.0
    return 0.9 * Ml, 0.9 * Mn


def egilme_z(e, Fy, Lb):
    k, q = e.k, math.sqrt(E / Fy)
    if e.tip == "M":
        return 0.9 * _kutu(k.b, k.h, k.tw, k.Iz, k.Wplz, e.Wez, Fy)
    if e.tip in ("RO", "RU"):
        return 0.9 * _boru(e, Fy)
    if e.tip == "L":
        return 0.9 * _korniyer(k.b, k.tw, e.Wez, Fy, Lb)
    We = e.Wez
    Mp = min(Fy * k.Wplz, 1.6 * Fy * We)                     # Denk. 9.39
    lf = (k.b / 2 if e.tip == "I" else k.b) / k.tf
    return 0.9 * (min(Mp, 0.69 * E / lf**2 * We) if lf > q else _ara(lf, 0.38 * q, q, Mp, Fy * We))


def _kutu(h, b, t, I, Wp, We, Fy):                            # 9.7
    q = math.sqrt(E / Fy)
    Mp = Fy * Wp
    lb, lh = (b - 3 * t) / t, (h - 3 * t) / t
    Mn = Mp
    if lb > 1.40 * q:                                         # Denk. 9.45, 9.46a
        be = min(1.92 * t * q * (1 - 0.38 / lb * q), b - 3 * t)
        d = (b - 3 * t - be) * t                              # basinc basligindan dusen alan
        A = 2 * t * (h + b - 2 * t)
        z = h / 2 - t / 2
        c = d * z / (A - d)
        Mn = Fy * (I - d * z * z - (A - d) * c * c) / (h / 2 + c)
    elif lb > 1.12 * q:                                       # Denk. 9.44
        Mn = min(Mp, Mp - (Mp - Fy * We) * (3.57 * lb / q - 4.0))
    if lh > 5.70 * q:
        return 0.0                                            # narin govde kapsam disi
    if lh > 2.42 * q:                                         # Denk. 9.47
        Mn = min(Mn, Mp - (Mp - Fy * We) * (0.305 * lh / q - 0.738))
    return Mn


def _boru(e, Fy):                                             # 9.8
    k = e.k
    if e.tip == "RU":
        return min(Fy * k.Wply, 1.6 * Fy * e.Wey)             # Denk. 9.74 (dolu enkesit)
    x = k.h / k.tw
    if x > 0.45 * E / Fy:
        return 0.0
    Mp = Fy * k.Wply
    return Mp if x <= 0.07 * E / Fy else min(Mp, (0.021 * E / x + Fy) * e.Wey) if x <= 0.31 * E / Fy else min(Mp, 0.33 * E / x * e.Wey)


def _korniyer(b, t, We, Fy, Lb):                              # 9.10, geometrik eksen, yanal tutulmamis, kol ucu basincta
    W = 0.8 * We
    My = Fy * W
    Mcr = 0.58 * E * b**4 * t / Lb**2 * (math.sqrt(1 + 0.88 * (Lb * t / b**2) ** 2) - 1)     # Denk. 9.69a
    Mn = min((1.92 - 1.17 * math.sqrt(My / Mcr)) * My, 1.5 * My) if My <= Mcr else (0.92 - 0.17 * Mcr / My) * Mcr
    x, q = b / t, math.sqrt(E / Fy)
    if x > 0.91 * q:
        Mn = min(Mn, 0.71 * E / x**2 * W)                     # Denk. 9.72, 9.73
    elif x > 0.54 * q:
        Mn = min(Mn, My * (2.43 - 1.72 * x / q))              # Denk. 9.71
    return Mn


def _cv2(x, kv, Fy):                                          # 10.2.2
    q = math.sqrt(kv * E / Fy)
    return 1.0 if x <= 1.10 * q else 1.10 * q / x if x <= 1.37 * q else 1.51 * kv * E / (x * x * Fy)


def kesme(e, Fy):
    """(kesit yuksekligi yonunde, genislik yonunde) tasarim kesme dayanimi."""
    k = e.k
    if e.tip in ("RO", "RU"):
        F = 0.6 * Fy if e.tip == "RU" else min(0.6 * Fy, 0.78 * E / (k.h / k.tw) ** 1.5)     # Denk. 10.13, 10.14b
        return (0.9 * F * k.A / 2,) * 2
    if e.tip == "M":
        return tuple(0.9 * 0.6 * Fy * 2 * (x - 3 * k.tw) * k.tw * _cv2((x - 3 * k.tw) / k.tw, 5.0, Fy) for x in (k.h, k.b))   # Denk. 10.12
    if e.tip == "L":
        return tuple(0.9 * 0.6 * Fy * x * k.tw * _cv2(x / k.tw, 1.2, Fy) for x in (k.h, k.b))     # Denk. 10.15
    hw = (k.h - 2 * k.tf - 2 * e.r) / k.tw
    if e.tip == "I" and hw <= 2.24 * math.sqrt(E / Fy):
        Vz = 0.6 * Fy * k.h * k.tw                            # 10.2.1(a), katsayi 1.00
    else:
        Vz = 0.9 * 0.6 * Fy * k.h * k.tw * min(1.0, 1.10 * math.sqrt(5.34 * E / Fy) / hw)
    b = k.b / 2 if e.tip == "I" else k.b
    return Vz, 0.9 * 0.6 * Fy * 2 * k.b * k.tf * _cv2(b / k.tf, 1.2, Fy)     # Denk. 10.16
