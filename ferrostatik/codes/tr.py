"""Turkiye yonetmelik verileri. Her deger kaynak maddesiyle. Son denetim: 24.12.2026.

TBDY 2018 (RG 18.03.2018/30364), CYTHYE (RG 04.02.2016/29614, deg. 15.02.2018/30333M), TS EN 1991-1-4 (Aralik 2007).
"""
from __future__ import annotations

import math

import numpy as np

G0 = 9.81
ZEMIN = ("ZA", "ZB", "ZC", "ZD", "ZE")
# TBDY Tablo 2.1
_SS = (0.25, 0.50, 0.75, 1.00, 1.25, 1.50)
_FS = {"ZA": (0.8,) * 6, "ZB": (0.9,) * 6, "ZC": (1.3, 1.3, 1.2, 1.2, 1.2, 1.2), "ZD": (1.6, 1.4, 1.2, 1.1, 1.0, 1.0), "ZE": (2.4, 1.7, 1.3, 1.1, 0.9, 0.8)}
# TBDY Tablo 2.2
_S1 = (0.10, 0.20, 0.30, 0.40, 0.50, 0.60)
_F1 = {"ZA": (0.8,) * 6, "ZB": (0.8,) * 6, "ZC": (1.5, 1.5, 1.5, 1.5, 1.5, 1.4), "ZD": (2.4, 2.2, 2.0, 1.9, 1.8, 1.7), "ZE": (4.2, 3.3, 2.8, 2.4, 2.2, 2.0)}
TL = 6.0                                                      # TBDY 2.3.4.1
KUTLE_N = {"Depo, antrepo": 0.80, "Okul, mağaza, lokanta, spor": 0.60, "Konut, işyeri, otel, otopark": 0.30}   # Tablo 4.3
KAR_KUTLE = 0.30                                              # 4.5.9.2
CT_CELIK = 0.08                                               # 4.7.3.4(a)
KUTLE_KATILIM = 0.95                                          # EK 4B
GAMMA_E = 0.90                                                # 4.8.4.1(a) (guvenli taraf; duzensizlik denetimi yapilmadigi icin)


class Spektrum:
    def __init__(self, ss, s1, zemin):
        self.Fs, self.F1 = float(np.interp(ss, _SS, _FS[zemin])), float(np.interp(s1, _S1, _F1[zemin]))
        self.SDS, self.SD1 = ss * self.Fs, s1 * self.F1       # Denk. 2.1
        self.TB = self.SD1 / self.SDS                         # Denk. 2.3
        self.TA = 0.2 * self.TB

    def Sae(self, T):                                         # Denk. 2.2
        if T < self.TA:
            return (0.4 + 0.6 * T / self.TA) * self.SDS
        return self.SDS if T <= self.TB else self.SD1 / T if T <= TL else self.SD1 * TL / T**2

    def Ra(self, T, R, D, I):                                 # Denk. 4.1
        return R / I if T > self.TB else D + (R / I - D) * T / self.TB

    def SaR(self, T, R, D, I):                                # Denk. 4.8
        return self.Sae(T) / self.Ra(T, R, D, I)


# TS EN 1991-1-4 Cizelge 4.1: (z0, zmin) m
ARAZI = {"0 – Açık deniz kıyısı": (0.003, 1), "I – Göl, düz açık alan": (0.01, 1), "II – Tarla, seyrek engel": (0.05, 2),
         "III – Köy, kasaba, orman": (0.3, 5), "IV – Yoğun şehir": (1.0, 10)}
VB_ENAZ = 28.0                                                # CYTHYE 5.2: temel hiz en az 28 m/s
W_ENAZ = 0.5                                                  # CYTHYE 5.2: ruzgar yuku en az 0.5 kN/m2


def qp(vb, arazi, z):
    """Tepe hiz basinci kN/m2 (Denk. 4.3-4.8; co = cdir = cseason = kl = 1, ro = 1.25)."""
    z0, zmin = ARAZI[arazi]
    kr = 0.19 * (z0 / 0.05) ** 0.07
    ln = math.log(max(z, zmin) / z0)
    vm = kr * ln * vb
    return (1 + 7 / ln) * 0.5 * 1.25 * vm * vm / 1000


def cpe_duvar(h, d):
    """(on yuz D, arka yuz E, yan yuz B) - Cizelge 7.1."""
    x = h / d
    return float(np.interp(x, (0.25, 1), (0.7, 0.8))), float(np.interp(x, (0.25, 1, 5), (-0.3, -0.5, -0.7))), -0.8


def cpe_cati(egim):
    """(ruzgar alan yamac H, arka yamac I), emme - Cizelge 7.4a, teta=0. Ozet icin; yukler cpe_cati_bolge ile kurulur."""
    if egim < 5:                                              # duz cati, Cizelge 7.2: H butun catida (guvenli taraf)
        return -0.7, -0.7
    return float(np.interp(egim, (5, 15, 30), (-0.6, -0.3, -0.2))), float(np.interp(egim, (5, 15), (-0.6, -0.4)))


def cpe_cati_bastirma(egim):
    """(ruzgar alan yamac, arka yamac, mahyaya paralel ruzgarda cati): catiyi asagi bastiran durum. Cizelge 7.2 (I bolgesi), 7.4a (H, I), 7.4b."""
    if egim < 5:
        return 0.2, 0.2, 0.2
    return float(np.interp(egim, (5, 15, 30, 45, 60), (0.0, 0.2, 0.4, 0.6, 0.7))), float(np.interp(egim, (5, 15), (0.2, 0.0))), 0.0


def alana_gore(c10, c1, A):
    """7.2.1 Sekil 7.2: yuklenen alan A (m2) 1 ile 10 arasindaysa logaritmik ara deger."""
    return c1 - (c1 - c10) * np.log10(np.clip(A, 1, 10))


def cpe_duvar_bolge(bolge, h_d, A):
    """Cizelge 7.1."""
    t = {"A": ((-1.2,) * 3, (-1.4,) * 3), "B": ((-0.8,) * 3, (-1.1,) * 3), "D": ((0.7, 0.8, 0.8), (1.0,) * 3), "E": ((-0.3, -0.5, -0.7),) * 2}[bolge]
    return alana_gore(*(float(np.interp(h_d, (0.25, 1, 5), v)) for v in t), A)


_A3, _A4, _A5 = (5, 15, 30), (5, 15, 30, 45), (5, 15, 30, 45, 60)
# (yuzey, bolge): (acilar, cpe,10, cpe,1), yalniz emme. on/arka: ruzgar alan ve arka yamac (Cizelge 7.4a), yan: mahyaya paralel ruzgar (7.4b), tek180/tek90: tek egimli (7.3a, b)
_CATI = {
    ("on", "F"): (_A3, (-1.7, -0.9, -0.5), (-2.5, -2.0, -1.5)), ("on", "G"): (_A3, (-1.2, -0.8, -0.5), (-2.0, -1.5, -1.5)), ("on", "H"): (_A3, (-0.6, -0.3, -0.2), (-1.2, -0.3, -0.2)),
    ("arka", "I"): (_A3, (-0.6, -0.4, -0.4), (-0.6, -0.4, -0.4)), ("arka", "J"): (_A3, (-0.6, -1.0, -0.5), (-0.6, -1.5, -0.5)),
    ("yan", "F"): (_A5, (-1.6, -1.3, -1.1, -1.1, -1.1), (-2.2, -2.0, -1.5, -1.5, -1.5)), ("yan", "G"): (_A5, (-1.3, -1.3, -1.4, -1.4, -1.2), (-2.0,) * 5),
    ("yan", "H"): (_A5, (-0.7, -0.6, -0.8, -0.9, -0.8), (-1.2, -1.2, -1.2, -1.2, -1.0)), ("yan", "I"): (_A5, (-0.6, -0.5, -0.5, -0.5, -0.5), (-0.6, -0.5, -0.5, -0.5, -0.5)),
    ("tek180", "F"): (_A4, (-2.3, -2.5, -1.1, -0.6), (-2.5, -2.8, -2.3, -1.3)), ("tek180", "G"): (_A4, (-1.3, -1.3, -0.8, -0.5), (-2.0, -2.0, -1.5, -0.5)), ("tek180", "H"): (_A4, (-0.8, -0.9, -0.8, -0.7), (-1.2, -1.2, -0.8, -0.7)),
    ("tek90", "F"): (_A5, (-2.1, -2.4, -2.1, -1.5, -1.2), (-2.6, -2.9, -2.9, -2.4, -2.0)), ("tek90", "G"): (_A5, (-1.8, -1.9, -1.5, -1.4, -1.2), (-2.0, -2.5, -2.0, -2.0, -2.0)),   # F: ust kose (buyuk olan)
    ("tek90", "H"): (_A5, (-0.6, -0.8, -1.0, -1.0, -1.0), (-1.2, -1.2, -1.3, -1.3, -1.3)), ("tek90", "I"): (_A5, (-0.5, -0.7, -0.8, -0.9, -0.7), (-0.5, -1.2, -1.2, -1.2, -1.2)),
    ("duz", "F"): ((0,), (-1.8,), (-2.5,)), ("duz", "G"): ((0,), (-1.2,), (-2.0,)), ("duz", "H"): ((0,), (-0.7,), (-1.2,)),   # Cizelge 7.2 keskin kenarli; I yerine H (guvenli taraf)
}


def cpe_cati_bolge(yuzey, bolge, egim):
    """(cpe,10, cpe,1)"""
    a, c10, c1 = _CATI[yuzey, bolge]
    return float(np.interp(egim, a, c10)), float(np.interp(egim, a, c1))


def cpe_bastirma_bolge(yuzey, bolge, egim):
    """Catiyi asagi bastiran durum; on yamacin F ve G seritlerinde 15 dereceden sonra H'den buyuktur (Cizelge 7.4a)."""
    on, arka, yan = cpe_cati_bastirma(egim)
    if yuzey == "on":
        return float(np.interp(egim, (5, 15, 30), (0.0, 0.2, 0.7))) if bolge in "FG" else on
    return on if yuzey == "duz" else arka if yuzey == "arka" else 0.0


CPI = (0.2, -0.3)                                             # 7.2.9(6) Not 2


def birlesimler(var, SDS=0.0):
    """YDKT birlesimleri (CYTHYE 5.3.1; depremliler TBDY 4.4.4 ile). var: sifir olmayan yuk durumlari.

    Donus: [(ad, {durum: katsayi}, deprem)]; deprem: 0 yok, 1: Ex + 0.3Ey, 2: 0.3Ex + Ey (TBDY Denk. 4.9, iki ayri birlesim)
    """
    cati = [c for c in ("S", "Qr") if c in var] or [None]
    rz = [w for w in ("W+X", "W-X", "W+Y", "W-Y", "W+Xb", "W-Xb", "W+Yb", "W-Yb") if w in var]
    out = []

    def ekle(ad, k, e=0):
        k = {a: b for a, b in k.items() if a in var and b}
        if k and not any(k == q[1] and e == q[2] for q in out):
            out.append((ad, k, e))

    def ruzgarli(ad, k, c):
        for w in rz:
            if w[-1] == "b" and k["G"] < 1:                   # catiyi bastiran ruzgar kaldirma birlesiminde elverissiz degil
                continue
            for i in (0,) if "Wi" not in var else CPI[1:] if w[-1] == "b" else CPI:   # bastirmayla yalniz ic emme elverissiz
                ekle(f"{ad} + {c}{w}" + (f" (iç {i:+})" if i else ""), {**k, w: c, "Wi": c * i})
    ekle("1.4G", {"G": 1.4})
    for c in cati:
        s = f" + 0.5{c}" if c else ""
        ekle("1.2G + 1.6Q" + s, {"G": 1.2, "Q": 1.6, c: 0.5})
        if c:
            ekle(f"1.2G + 1.6{c} + Q", {"G": 1.2, c: 1.6, "Q": 1.0})
            ruzgarli(f"1.2G + 1.6{c}", {"G": 1.2, c: 1.6}, 0.8)
        ruzgarli("1.2G + Q" + s, {"G": 1.2, "Q": 1.0, c: 0.5}, 1.6)
    ruzgarli("0.9G", {"G": 0.9}, 1.6)
    if SDS:
        z = 0.3 * 2 / 3 * SDS                                 # 0.3 Ed(Z), Ed(Z) = (2/3) SDS G (TBDY 4.4.3)
        for e, ad in ((1, "Ex + 0.3Ey"), (2, "0.3Ex + Ey")):
            ekle("1.2G + Q + 0.2S + " + ad, {"G": 1.2 + z, "Q": 1.0, "S": 0.2}, e)
            ekle("0.9G + " + ad, {"G": 0.9 - z}, e)
    return out
