"""Soguk sekillendirilmis dudakli C ve Z kesit, TS EN 1993-1-3:2006. Denklem ve madde numaralari standarttakilerdir. N, mm.

Kesit orta cizgisiyle ve keskin koseli alinir (5.1(3)). Dayanimlar, yuk birlesimleri YDKT oldugu icin gM yerine 0.90 ile kullanilir.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from .celik import E as E_CELIK
from .celik import G

FI = 0.90
NU = 0.3


@dataclass
class Ince:
    h: float                      # dis olculer
    b: float
    c: float
    t: float
    fy: float
    E: float = E_CELIK
    A: float = 0.0
    Iy: float = 0.0
    Iz: float = 0.0
    It: float = 0.0
    Iw: float = 0.0
    es: float = 0.0               # kayma merkezinin govdeye uzakligi (arkada)
    yo: float = 0.0               # kayma merkezi - agirlik merkezi
    Wy: float = 0.0
    Wz: float = 0.0               # kucuk olani (dudak tarafi)
    Aeff: float = 0.0
    eN: float = 0.0               # eksenel basincta etkin kesit merkezinin kaymasi (6.1.3(3))
    Weff: float = 0.0
    z: bool = False               # Z kesit: ust ve alt baslik ters yonde
    ara: dict = field(default_factory=dict)

    @property
    def hp(self):
        return self.h - self.t

    @property
    def bp(self):
        return self.b - self.t

    @property
    def cp(self):
        return self.c - self.t / 2


def dudak(h, b, t, A):
    """Dudak boyu katalogda yok; alandan bulunur (sac acinimi = alan / kalinlik)."""
    return (A / t - (h - t) - 2 * (b - t)) / 2 + t / 2


def acik_kesit(P, t):
    """Orta cizgisi P noktalari olan sabit kalinlikli acik kesit: A, agirlik merkezi, Iy, Iz, It, kayma merkezi, Iw. P: (y, z)."""
    P = np.asarray(P, float)
    a, b = P[:-1], P[1:]
    L = np.linalg.norm(b - a, axis=1)
    A = t * L.sum()
    o = (t * L) @ ((a + b) / 2) / A
    P = P - o
    a, b = P[:-1], P[1:]
    ic = lambda u, v: float(t * (L * (2 * u[:-1] * v[:-1] + 2 * u[1:] * v[1:] + u[:-1] * v[1:] + u[1:] * v[:-1])).sum() / 6)
    y, z = P.T
    Iy, Iz, Iyz = ic(z, z), ic(y, y), ic(y, z)
    w = np.r_[0, np.cumsum(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])]   # agirlik merkezine gore sektoryel koordinat
    Iyw, Izw = ic(y, w), ic(z, w)
    D = Iy * Iz - Iyz**2
    ys, zs = (Izw * Iz - Iyw * Iyz) / D, -(Iyw * Iy - Izw * Iyz) / D
    w = w - ys * (z - z[0]) + zs * (y - y[0])
    w = w - ic(w, np.ones(len(w))) / A
    return A, o, Iy, Iz, t**3 * L.sum() / 3, np.array([ys, zs]) + o, ic(w, w)


def _ro(lam, psi):                                            # EN 1993-1-5 Denk. 4.2 (iki kenari tutulu)
    return 1.0 if lam <= 0.5 + math.sqrt(max(0.085 - 0.055 * psi, 0)) else min((lam - 0.055 * (3 + psi)) / lam**2, 1.0)


def _ro_uc(lam):                                              # EN 1993-1-5 Denk. 4.3 (bir kenari serbest)
    return 1.0 if lam <= 0.748 else (lam - 0.188) / lam**2


def _baslik(k: Ince, kf):
    """Basinctaki baslik ve dudagi: (be1, be2, ceff, xd). 5.5.3.2; kf: 0 egilme, 1 eksenel basinc."""
    ep = math.sqrt(235 / k.fy * k.E / 210000)
    lb = k.bp / k.t / (28.4 * ep * 2)
    x = k.cp / k.bp
    ks = 0.5 if x <= 0.35 else 0.5 + 0.83 * (x - 0.35) ** (2 / 3)      # Denk. 5.13b, c
    lc = k.cp / k.t / (28.4 * ep * math.sqrt(ks))
    be1 = _ro(lb, 1) * k.bp / 2
    if k.c / k.b < 0.2:                                       # 5.2(2): dudak yok sayilir, baslik serbest kenarli
        lo = k.bp / k.t / (28.4 * ep * math.sqrt(0.43))
        return _ro_uc(lo) * k.bp, 0.0, 0.0, 1.0
    xd = 1.0
    for _ in range(20):
        be2, ce = _ro(lb * math.sqrt(xd), 1) * k.bp / 2, _ro_uc(lc * math.sqrt(xd)) * k.cp
        As = k.t * (be2 + ce)
        e = ce * k.t * ce / 2 / As                            # merkezin baslik cizgisine uzakligi
        Is = be2 * k.t**3 / 12 + be2 * k.t * e**2 + k.t * ce**3 / 12 + ce * k.t * (ce / 2 - e) ** 2
        b1 = k.bp - be2 * k.t * be2 / 2 / As
        K = k.E * k.t**3 / (4 * (1 - NU**2)) / (b1**2 * k.hp + b1**3 + 0.5 * b1 * b1 * k.hp * kf)   # Denk. 5.10b
        ld = math.sqrt(k.fy / (2 * math.sqrt(K * k.E * Is) / As))      # Denk. 5.12d, 5.15
        y = 1.0 if ld <= 0.65 else 1.47 - 0.723 * ld if ld < 1.38 else 0.66 / ld      # Denk. 5.12
        if abs(y - xd) < 1e-4:
            break
        xd = min(y, xd)
    return be1, be2, ce, xd


def _ozellik(P):
    """Yatay/dusey parcalar [(alan, z merkezi, kendi ataleti)] -> alan, merkez, atalet."""
    A = sum(p[0] for p in P)
    o = sum(p[0] * p[1] for p in P) / A
    return A, o, sum(p[2] + p[0] * (p[1] - o) ** 2 for p in P)


def kesit(h, b, c, t, fy, E=E_CELIK, z=False):
    """Brut ve etkin kesit degerleri. z: Z kesit; Iy, Iz govdeye dik ve paralel eksenlerdedir, kaplamanin tuttugu asik govde dogrultusunda egilir. Kapsam disi oranda (None, neden)."""
    if min(h, b, t) <= 0 or c < 0:
        return None, "Kesit ölçüleri eksik"
    if b / t > 60 or c / t > 50 or h / t > 500:
        return None, "Kesit oranları TS EN 1993-1-3 sınırlarının dışında (Tablo 5.1)"
    if c / b > 0.6:
        return None, "Dudak boyu TS EN 1993-1-3 sınırının dışında (5.2)"
    k = Ince(h, b, c, t, fy, E, z=z)
    H, B, D = k.hp, k.bp, max(k.cp, 0.0)
    a = -B if z else B
    P = [(B, D), (B, 0), (0, 0), (0, H), (a, H), (a, H - D)]
    k.A, o, k.Iy, k.Iz, k.It, s, k.Iw = acik_kesit(P if D > 0 else P[1:5], t)
    k.es, k.yo = -float(s[0]), float(o[0] - s[0])
    k.Wy, k.Wz = k.Iy / (H / 2), k.Iz / max(B - o[0], o[0])
    ep = math.sqrt(235 / fy * E / 210000)
    # egilme: ustteki baslik basincta (z asagi olculur)
    be1, be2, ce, xd = _baslik(k, 0)
    tr = t * xd
    ust = [(be1 * t, 0, be1 * t**3 / 12), (be2 * tr, 0, be2 * tr**3 / 12), (ce * tr, ce / 2, tr * ce**3 / 12)]
    alt = [(B * t, H, B * t**3 / 12), (D * t, H - D / 2, t * D**3 / 12)]
    _, zc, _ = _ozellik(ust + alt + [(H * t, H / 2, t * H**3 / 12)])
    psi = -(H - zc) / zc
    ks = 7.81 - 6.29 * psi + 9.78 * psi**2 if psi > -1 else 5.98 * (1 - psi) ** 2     # EN 1993-1-5 Cizelge 4.1
    ro = _ro(H / t / (28.4 * ep * math.sqrt(ks)), psi)
    h1, h2 = (0.4 * ro * zc, H - zc + 0.6 * ro * zc) if ro < 1 else (H, 0.0)
    govde = [(h1 * t, h1 / 2, t * h1**3 / 12)] + ([(h2 * t, H - h2 / 2, t * h2**3 / 12)] if h2 else [])
    Ae, ze, Ie = _ozellik(ust + alt + govde)
    k.Weff = min(Ie / max(ze, H - ze), k.Wy)
    k.ara = {"be1": be1, "be2": be2, "ce": ce, "xd": xd, "zc": zc, "ro_govde": ro, "ze": ze, "Ie": Ie, "Ae_egilme": Ae}
    # eksenel basinc: iki baslik ve govde basincta
    b1, b2, c1, x = _baslik(k, 1)
    rw = _ro(H / t / (28.4 * ep * 2), 1)
    Ax = 2 * (b1 * t + (b2 + c1) * t * x) + rw * H * t
    k.eN = 0.0 if z else abs(2 * (b1 * t * b1 / 2 + b2 * t * x * (B - b2 / 2) + c1 * t * x * B) / Ax - float(o[0]))
    k.Aeff = min(Ax, k.A)
    return k, ""


def _khi(lam, a, duz=0.2, beta=1.0):                          # EN 1993-1-1 Denk. 6.49, 6.56
    if lam <= duz:
        return 1.0
    f = 0.5 * (1 + a * (lam - duz) + beta * lam**2)
    return min(1 / (f + math.sqrt(f * f - beta * lam**2)), 1.0, 1 / lam**2)


def basinc(k: Ince, Ly, Lz, LT):
    """Tasarim burkulma dayanimi: egilme (y: a, z: b egrisi, Tablo 6.3) ve egilmeli-burulma (Denk. 6.33-6.35, b egrisi)."""
    n = lambda I, L: math.pi**2 * k.E * I / L**2
    Ny, Nz = n(k.Iy, Ly), n(k.Iz, Lz)
    io2 = (k.Iy + k.Iz) / k.A + k.yo**2
    NT = (G * k.It + n(k.Iw, LT)) / io2
    be = 1 - k.yo**2 / io2
    r = NT / Ny
    NTF = Ny / (2 * be) * (1 + r - math.sqrt((1 - r) ** 2 + 4 * k.yo**2 / io2 * r))
    Np = k.Aeff * k.fy
    return FI * Np * min(_khi(math.sqrt(Np / Ny), 0.21), _khi(math.sqrt(Np / Nz), 0.34), _khi(math.sqrt(Np / min(NT, NTF)), 0.34))


def eksen_y(k: Ince, Ly):
    """Yalniz kuvvetli eksende burkulma (a egrisi)."""
    return FI * k.Aeff * k.fy * _khi(math.sqrt(k.Aeff * k.fy * Ly**2 / (math.pi**2 * k.E * k.Iy)), 0.21)


def egilme_serbest(k: Ince, Lb, ustten):
    """Kaplamayla tutulmayan kirisin yanal burulmali burkulma dayanimi (6.2.4, EN 1993-1-1 6.3.2.2, b egrisi).
    Mcr: duzgun moment (C1 = 1); ustten: yuk basinctaki basliga oturuyor (C2 = 0.45, h/2 yukarida)."""
    N = math.pi**2 * k.E * k.Iz / Lb**2
    z = 0.45 * k.h / 2 if ustten else 0.0
    Mcr = N * (math.sqrt(k.Iw / k.Iz + G * k.It / N + z * z) - z)
    return FI * k.fy * k.Weff * _khi(math.sqrt(k.Weff * k.fy / Mcr), 0.34)


def kesme(k: Ince):
    """6.1.5; mesnette govde bagliysa da kucuk (berkitmesiz) deger alinir."""
    lw = 0.346 * k.hp / k.t * math.sqrt(k.fy / k.E)
    f = 0.58 * k.fy if lw <= 0.83 else 0.48 * k.fy / lw if lw < 1.40 else 0.67 * k.fy / lw**2
    return FI * k.hp * k.t * f


@dataclass
class SerbestBaslik:
    """Kaplamanin tutmadigi baslik + govdenin 1/5'i (10.1.4)."""
    W: float
    i: float
    I: float
    K: float                      # yanal yay N/mm2
    kh: float                     # esdeger yatay yuk katsayisi: kaldirmada (vida baslik ortasinda)
    kh0: float                    # asagi yukte (govde ustunde)


def serbest_baslik(k: Ince, CD):
    """CD: kaplamanin donme rijitligi N (= Nm/m/rad); 0 ise yay yok. Vida baslik ortasinda sayilir;
    Z kesitte kh iki terimin farki oldugu icin vidanin yeri belirleyicidir: basligin orta yarisindaki en elverissiz yer alinir."""
    g = k.h / 5
    A, o, I = _ozellik([(g * k.t, 0, g * k.t**3 / 12), (k.bp * k.t, k.bp / 2, k.t * k.bp**3 / 12), (max(k.cp, 0) * k.t, k.bp, max(k.cp, 0) * k.t**3 / 12)])
    a = k.b / 2
    kz = k.h * k.t * (k.b**2 + 2 * k.c * k.b - 2 * k.c**2 * k.b / k.h) / (4 * k.Iy) if k.z else 0.0     # Sekil 10.3a, basit simetrik Z
    K = 1 / (4 * (1 - NU**2) * k.h**2 * (k.h + 2 * a + k.b) / (k.E * k.t**3) + k.h**2 / CD) if CD else 0.0   # Denk. 10.13, bmod buyugu
    return SerbestBaslik(I / max(o, k.bp - o), math.sqrt(I / A), I, K, max(abs(kz - k.b / 4 / k.h), abs(kz - 0.75 * k.b / k.h)) if k.z else (k.es + a) / k.h, kz if k.z else k.es / k.h)   # Sekil 10.3b, c; C kesitte Iyz = 0


def kaldirma(k: Ince, s: SerbestBaslik, La, asagi=False):
    """(serbest basligin burkulma katsayisi x_LT, kR). La: alt baslik tutulan noktalar arasi. Tablo 10.1, 10.2, Denk. 10.6-10.9.
    asagi: asagi yukte yalniz ic mesnet yakini basinctadir (Tablo 10.2a, kenar aciklik; Tablo 10.1 mesnet satiri)."""
    R = s.K * La**4 / (math.pi**4 * k.E * s.I)
    r, (a, b) = min(R, 40.0), (0.0314, 0.396) if asagi else (-0.0225, 1.013)
    kr = (1 + a * r) / (1 + b * r)
    n = (0.414, 1.72, 1.11, -0.178) if asagi else (0.694, 5.45, 1.27, -0.168)
    l = n[0] * La * (1 + n[1] * min(R, 200.0) ** n[2]) ** n[3]
    lam = l / s.i / (math.pi * math.sqrt(k.E / k.fy))
    return _khi(lam, 0.34, 0.4, 0.75), kr


def tamamla(h):
    """Tekla ince C ve Z profilin ataletini vermez; kesitten hesaplanir. Tekla taninmayan her profile (somun, panel) "Z" der:
    olculeri ve alani tutan gercek Z asik "ZZ" turune cevrilir, digerleri "Z" kalir."""
    kat = None
    for p, s in h.secs.items():
        tip = s.get("type")
        if tip not in ("C", "Z", "ZZ"):
            continue
        H, W, A = (float(s.get(k) or 0) for k in ("HEIGHT", "WIDTH", "P_CROSS_SECTION_AREA"))
        t = float(s.get("P_PLATE_THICKNESS") or s.get("P_WEB_THICKNESS") or 0)
        b = W
        if tip != "C":
            s["type"] = "Z"
            m = re.fullmatch(r"\s*Z[A-Z]{0,2}[ _-]?(\d.*)", p.upper())
            v = [float(q.replace(",", ".")) for q in re.findall(r"\d+(?:[.,]\d+)?", m[1])] if m else []
            if not v or H <= 0 or A <= 0:
                continue
            if len(v) in (3, 4) and abs(v[0] - H) < 1:       # ZZ200-2-20-70 (yukseklik-kalinlik-dudak-genislik), Z200-5-70
                t, b = min(v[1:]), max(v[1:])
            elif t > 0:                                      # katalog adi: genislik kati modelden (iki baslik ters yonde: toplam 2b - t)
                if kat is None:
                    kat = {}
                    for r in h.parts.values():
                        kat.setdefault(r["p"], r)
                b = (_genislik(kat.get(p), H) + t) / 2
            if min(t, b) <= 0 or min(t, b) * 3 > max(t, b):
                continue
        if min(H, b, t, A) <= 0:
            continue
        c = max(dudak(H, b, t, A), 0.0)
        k = kesit(H, b, c, t, 235.0, z=tip != "C")[0]
        if not k or abs(k.A / A - 1) > 0.03 or tip != "C" and len(v) == 4 and abs(sorted(v[1:])[1] - c) > 1.5:
            continue
        if tip != "C":
            s.update(type="ZZ", WIDTH=b, P_PLATE_THICKNESS=t)
        for a, d in (("P_MOMENT_OF_INERTIA_X", k.Iy), ("P_MOMENT_OF_INERTIA_Y", k.Iz), ("P_TORSIONAL_CONSTANT", k.It), ("P_PLASTIC_MODULUS_X", k.Wy), ("P_PLASTIC_MODULUS_Y", k.Wz)):
            if not s.get(a):
                s[a] = float(d)


def _genislik(r, H):
    """Z parcanin kati modelden toplam genisligi: iki en kesit olcusunden yukseklik olmayani."""
    if not r or not r.get("f") or len(r["cl"]) < 2:
        return 0.0
    x = np.subtract(r["cl"][-1], r["cl"][0])
    x = x / np.linalg.norm(x)
    y = np.asarray(r["ay"], float)
    y = y - (y @ x) * x
    y /= max(np.linalg.norm(y), 1e-9)
    V = np.array([q for f in r["f"] for l in f for q in l], float)
    return max((float(np.ptp(V @ y)), float(np.ptp(V @ np.cross(x, y)))), key=lambda g: abs(g - H))
