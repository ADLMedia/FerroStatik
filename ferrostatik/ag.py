"""Secilen birlesimin levhalarini sonlu elemanla cozer: alin levhasi (ve kolon basligi), taban plakasi, guse. N, mm.

Olculer ve belirleyen kuvvet formul kontrollerinden gelir (Birlesim.ag, Taban.ag, Baglanti.ag); sonuc formul oraninin yaninda verilir.
Sinir: levhada %5 plastik uzama (TS EN 1993-1-5 Ek C) ya da civatanin dayanimina erisip %2 uzamasi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import coo_matrix, lil_matrix

from .birlesim import ANAHTAR
from .solver import levha as lv

UZAMA = 0.02                                                 # civatanin dayanimdan sonraki uzama siniri (serbest boya gore)
KUCULT = 0.7                                                 # ikinci agin goz boyu orani


@dataclass
class Parca:
    ad: str
    X: np.ndarray
    tri: np.ndarray
    s: np.ndarray                                            # eleman basina von Mises / tasarim akmasi
    ep: np.ndarray                                           # eleman basina en buyuk plastik uzama
    w: np.ndarray | None                                     # dugum hareketi (levhaya dik), mm
    nokta: list = field(default_factory=list)                # civata/ankraj: (x, y, cap)


@dataclass
class AgSonuc:
    oran: float
    neden: str
    formul: float
    yuk: str
    parcalar: list
    dugum: int
    kaba: float = 0.0                                        # seyrek agdaki oran
    notlar: list = field(default_factory=list)


def _donusum(n, bagli, serbest):
    """T: bagli {serbestlik: [(ana sutun, katsayi)]}, serbest olanlar kendi sutununda; digerleri sabit. ana sutunlar en basta."""
    ana = 1 + max((a for L in bagli.values() for a, _ in L), default=-1)
    sat, sut, v = [], [], []
    for d, L in bagli.items():
        for a, k in L:
            sat.append(d), sut.append(a), v.append(k)
    f = np.array(sorted(set(serbest) - set(bagli)), int)
    return coo_matrix((np.r_[v, np.ones(len(f))], (np.r_[sat, f].astype(int), np.r_[sut, ana + np.arange(len(f))].astype(int))), (n, ana + len(f))).tocsr()


def _alanlar(X, tri):
    p = X[tri]
    A = np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])) / 2
    return np.bincount(tri.ravel(), np.repeat(A / 3, 3), len(X))


def _mises(s):
    return np.sqrt(np.maximum(s[..., 0] ** 2 - s[..., 0] * s[..., 1] + s[..., 1] ** 2 + 3 * s[..., 2] ** 2, 0))


def _ortalama(X, kul, p, r, n, kay=0):
    """p cevresinde r yaricapli dairedeki dugumlerin ortalama w'si: satir vektoru."""
    d = np.hypot(*(X - p).T)
    k = np.flatnonzero((d <= r + 1e-6) & kul)
    if not len(k):
        k = np.array([np.where(kul, d, np.inf).argmin()])
    S = lil_matrix((1, n))
    S[0, 3 * k + kay] = 1 / len(k)
    return S


def _birlestir(L):
    from scipy.sparse import vstack
    return vstack(L).tocsr()


def _bitir(m, lam, ad, u1, formul, yuk, L, dugum, notlar):
    """L: [(ad, X, tri, dugum kaymasi, nokta)] parca sirasiyla."""
    durum = u1[1] if u1 else [(p["s"], p["ap"]) for p in m.parca]
    u = u1[0] if u1 else None
    out = [Parca(a, X, tri[:, :3], (_mises(s) / p["fy"]).max(1), lv.uzama(p, ap), None if kay is None or u is None else u[kay:kay + 3 * len(X):3], nk) for (a, X, tri, kay, nk), p, (s, ap) in zip(L, m.parca, durum)]
    return AgSonuc(1 / max(lam, 1e-6), ad or "Sınıra ulaşmadı", formul, yuk, out, dugum, notlar=notlar)


def alin(a, h):
    """Yarim model (kiris govdesine gore simetrik); z yukari, cekme tarafi arti."""
    y = a["yon"]
    cev = lambda p, q: (p, q) if y > 0 else (-q, -p)
    z0, z1 = cev(a["lv"][1], a["lv"][3])
    yp, w2, d = min(a["lv"][2], -a["lv"][0]), a["w"] / 2, a["d"]
    zs = [y * z for z in a["zs"]]
    dw = ANAHTAR.get(round(d), 1.5 * d) / 2
    R = [(b / 2, y * z - t / 2 - s, y * z + t / 2 + s) for z, t, b, s in a["bas"]] + [(tw / 2 + a["sw"], *cev(g0, g1)) for g0, g1, tw in a["gov"]]
    K, notlar = a["kolon"], []
    ys, zz = [w2, w2 - 0.7 * dw, w2 + 0.7 * dw, yp, *(r[0] for r in R)], [z0, z1, *zs, *(z + i * 0.7 * dw for z in zs for i in (1, -1)), *(r[i] for r in R for i in (1, 2))]
    alt, ust, yk = z0, z1, yp
    if K:
        u0, u1 = cev(*K["uc"])
        alt, ust, yk = max(z0 - 1.5 * K["b"], u0), min(z1 + 1.5 * K["b"], u1), max(yp, K["b"] / 2)
        yg = K["tw"] / 2 + 0.8 * K["r"]
        eng = [(y * v[0], v[1]) for v in K["eng"] if min(v[2], v[3]) > 0]
        ys += [yg, K["b"] / 2]
        zz += [z + i * t / 2 for z, t in eng for i in (1, -1)]
    X, tri = lv.izgara(lv.eksen(ys, h, 0.0, yk), lv.eksen(zz, h, min(alt, z0), max(ust, z1)))
    n, g = len(X), X[tri].mean(1)
    ta = tri[(g[:, 0] < yp) & (g[:, 1] > z0) & (g[:, 1] < z1)]
    m = lv.Model(6 * n if K else 3 * n)
    m.egilme(X, ta, a["tp"], 0.9 * a["fyp"])
    ka = np.zeros(n, bool)
    ka[ta] = True
    serbest = {3 * q + i for q in np.flatnonzero(ka) for i in range(3) if i != 1 or X[q, 0] > 1e-6}   # simetri: y = 0'da w,y yok
    bagli = {}
    for q in np.flatnonzero(ka):
        yy, z = X[q]
        if any(yy <= r0 + 1e-6 and r1 - 1e-6 <= z <= r2 + 1e-6 for r0, r1, r2 in R):   # kiris kesiti rijit: w = w0 + fi z
            bagli[3 * q] = [(0, 1.0), (1, z)]
            bagli[3 * q + 1] = []
            bagli[3 * q + 2] = [(1, 1.0)]
    parca = [("Alın levhası", X, ta, 0, [(w2, z, d) for z in zs])]
    A = _alanlar(X, ta)
    Lb = a["tp"] + (K["tf"] if K else a["tp"]) + 1.6 * d      # basi ve somunun yarisi dahil
    kb = lv.E * 0.78 * math.pi * d * d / 4 / Lb
    S1 = _birlestir([_ortalama(X, ka, (w2, z), dw, m.n) for z in zs])
    if K:
        tb = tri[(g[:, 0] < K["b"] / 2) & (g[:, 1] > alt) & (g[:, 1] < ust)]
        m.egilme(X, tb, K["tf"], 0.9 * K["fy"], 3 * n)
        kk = np.zeros(n, bool)
        kk[tb] = True
        tut = (X[:, 0] <= yg + 1e-6) | np.any([np.abs(X[:, 1] - z) <= t / 2 + 1e-6 for z, t in eng] or [np.zeros(n, bool)], 0)
        serbest |= {3 * n + 3 * q + i for q in np.flatnonzero(kk) for i in range(3) if not (tut[q] and i == 0) and (i != 1 or X[q, 0] > 1e-6)}
        parca.append(("Kolon başlığı", X, tb, 3 * n, [(w2, z, d) for z in zs]))
        S1 = S1 - _birlestir([_ortalama(X, kk, (w2, z), dw, m.n, 3 * n) for z in zs])
        ort = np.flatnonzero(ka & kk)
        S2 = coo_matrix((np.r_[np.ones(len(ort)), -np.ones(len(ort))], (np.tile(np.arange(len(ort)), 2), np.r_[3 * ort, 3 * n + 3 * ort])), (len(ort), m.n)).tocsr()
    else:                                                    # kiris eki: karsida ayni levha, temas duzlemi simetri duzlemidir
        kb *= 2
        ort = np.flatnonzero(ka)
        S2 = coo_matrix((np.ones(len(ort)), (np.arange(len(ort)), 3 * ort)), (len(ort), m.n)).tocsr()
        notlar.append("Kiriş ekinde karşı levha aynı kalınlıkta sayıldı.")
    Fs = a["Ft"]
    m.yay = [lv.Yay(S1, kb, Fs, 0.0, "civata"), lv.Yay(S2, lv.E * A[ort] / (a["tp"] + (K["tf"] if K else a["tp"])), 0.0, 1e12, "temas")]
    T = _donusum(m.n, bagli, serbest)
    m.bagla(T)
    P = np.zeros(T.shape[1])
    P[:2] = a["N"] / 2, a["M"] / 2
    usm = UZAMA * Lb / (2 if not K else 1)

    def sinir(u, m):
        L = [(float(lv.uzama(p).max()) / lv.EPS_SINIR, q[0] + " akıyor") for p, q in zip(m.parca, parca)]
        L.append((float(((S1 @ u) - Fs / kb).max()) / usm, "Cıvata çekmesi"))
        return max(L)
    lam, ad, u1, _ = m.ilerlet(P, sinir)
    r = _bitir(m, lam, ad, u1, a["formul"], a["yuk"], parca, int(ka.sum() + (kk.sum() if K else 0)), notlar)
    for p in r.parcalar:                                     # gosterim icin oteki yari ve gercek yukseklik yonu
        X_, k = p.X * [1, y], len(p.X)
        p.X, p.tri = np.r_[X_, X_ * [-1, 1]], np.r_[p.tri, p.tri + k]
        p.s, p.ep = np.r_[p.s, p.s], np.r_[p.ep, p.ep]
        p.w = None if p.w is None else np.r_[p.w, p.w]
        p.nokta = [(i * a_, y * b, c) for a_, b, c in p.nokta for i in (1, -1)]
    return r


def taban(a, h):
    x0, y0, x1, y1 = a["lv"]
    D, d, Ank = a["D"], a["d"], a["Ank"]
    dw = ANAHTAR.get(round(d), 1.5 * d) / 2
    R = [(p - s, q - s, r + s, t + s) for p, q, r, t, s in D]
    X, tri = lv.izgara(lv.eksen([*(r[i] for r in R for i in (0, 2)), *Ank[:, 0]], h, x0, x1), lv.eksen([*(r[i] for r in R for i in (1, 3)), *Ank[:, 1]], h, y0, y1))
    n = len(X)
    m = lv.Model(3 * n)
    m.egilme(X, tri, a["t"], 0.9 * a["fy"])
    bagli = {}
    for q, (x, y) in enumerate(X):
        if any(r[0] - 1e-6 <= x <= r[2] + 1e-6 and r[1] - 1e-6 <= y <= r[3] + 1e-6 for r in R):
            bagli[3 * q] = [(0, 1.0), (1, x), (2, y)]
            bagli[3 * q + 1], bagli[3 * q + 2] = [(1, 1.0)], [(2, 1.0)]
    A = _alanlar(X, tri)
    Ec = 22000 * ((a["fck"] + 8) / 10) ** 0.3
    kc = 1.5 * Ec / math.sqrt((x1 - x0) * (y1 - y0))         # yari sonsuz ortamda rijit levha, N/mm3
    kul = np.ones(n, bool)
    S1 = _birlestir([_ortalama(X, kul, p, dw, m.n) for p in Ank])
    S2 = coo_matrix((np.ones(n), (np.arange(n), 3 * np.arange(n))), (n, m.n)).tocsr()
    ka = lv.E * 0.78 * math.pi * d * d / 4 / a["hef"]
    m.yay = [lv.Yay(S1, ka, a["Ft"], 0.0, "ankraj"), lv.Yay(S2, kc * A, 0.0, a["fcd"] * A, "beton")]
    T = _donusum(m.n, bagli, range(3 * n))
    m.bagla(T)
    P = np.zeros(T.shape[1])
    P[:3] = -a["N"], a["My"], -a["Mx"]                       # beton tepkisi: N = top p, Mx = top y p, My = -top x p
    uz = UZAMA * 8 * d

    def sinir(u, m):
        return max((float(lv.uzama(m.parca[0]).max()) / lv.EPS_SINIR, "Taban plakası akıyor"), (float(((S1 @ u) - a["Ft"] / ka).max()) / uz, "Ankraj çekmesi"), (-float(u[0::3].min()) / 3.0, "Beton ezilmesi"))
    lam, ad, u1, _ = m.ilerlet(P, sinir)
    return _bitir(m, lam, ad, u1, a["formul"], a["yuk"], [("Taban plakası", X, tri, 0, [(*p, d) for p in Ank])], n, [])


def _tasiyan(X, v, h):
    """Yuk ya da mesnet yerlerindeki dugumler. v: (konumlar, cap) civata; ([(x0, x1, y)], 0) kaynak cizgisi; [(x, y)] kenar noktalari."""
    if isinstance(v, tuple):
        P, d = v
        if d:
            k = np.hypot(X[:, None, 0] - np.asarray(P)[None, :, 0], X[:, None, 1] - np.asarray(P)[None, :, 1])
            en = np.zeros(len(X), bool)
            en[k.argmin(0)] = True
            return en | (k.min(1) <= d / 2 + 1e-6)
        en = np.zeros(len(X), bool)
        for a, b, y in P:
            en |= (X[:, 0] >= a - 1e-6) & (X[:, 0] <= b + 1e-6) & (np.abs(X[:, 1] - y) < 0.35 * h)
        return en
    P = np.asarray(v, float)
    en = np.zeros(len(X), bool)
    for i in range(0, len(X), 2000):
        en[i:i + 2000] = np.hypot(X[i:i + 2000, None, 0] - P[None, :, 0], X[i:i + 2000, None, 1] - P[None, :, 1]).min(1) < max(0.35 * h, 4.0)
    return en


def _ek_nokta(v, h):
    if isinstance(v, tuple):
        P, d = v
        if d:
            return [(p[0] + r * d / 2 * math.cos(g), p[1] + r * d / 2 * math.sin(g)) for p in P for r, g in [(0, 0), *((1, k * math.pi / 3) for k in range(6))]]
        return [(x, y) for a, b, y in P for x in np.linspace(a, b, max(int((b - a) / h), 2) + 1)]
    return [tuple(p) for p in v]


def guse(a, h):
    """Her levha kendi duzleminde; bindirme yoksa elastik burkulma da. Burkulma dayanimi CYTHYE 8.2 egrisiyle."""
    N = max(a["Nt"], a["Nc"])
    en, parca, dugum = (0.0, ""), [], 0
    notlar = []
    for q in a["levha"]:
        ek = np.array([*_ek_nokta(q["yuk"], h), *_ek_nokta(q["mesnet"], h)], float)
        X, tri = lv.cokgen(q["p"], h, ek[lv.icinde(ek, q["p"])])
        X6, t6 = lv.orta_dugum(X, tri)
        yk, ms = _tasiyan(X6, q["yuk"], h), _tasiyan(X6, q["mesnet"], h)
        yk &= ~ms
        if not yk.any() or not ms.any():
            raise ValueError("Levhada yük ya da mesnet yeri bulunamadı; ağ kurulamadı.")
        m = lv.Model(2 * len(X6))
        m.duzlem(X6, t6, q["t"], 0.9 * q["fy"])
        # kaynakli cubuk rijit: levhayi egmeden kendi ekseninde oteler; civatalar yuku esit paylasir
        bag = {} if q["yuk"][1] else {2 * k + i: [(i, 1.0)] for k in np.flatnonzero(yk) for i in (0, 1)}
        T = _donusum(m.n, bag, [2 * k + i for k in np.flatnonzero(~ms) for i in (0, 1)])
        m.bagla(T)
        F = np.zeros(m.n)
        F[2 * np.flatnonzero(yk)] = N / yk.sum()
        P = T.T @ F
        _, el = m.adim(np.zeros(T.shape[1]), 1e-3 * P)
        s0 = el[0][3].mean(1) * 1e3                          # elastik, N icin
        lam, ad, u1, _ = m.ilerlet(P, lambda u, m: (float(lv.uzama(m.parca[0]).max()) / lv.EPS_SINIR, "akıyor"))
        r = (1 / max(lam, 1e-6) * (1.0 if N else 0.0), q["ad"] + " " + (ad or "sınıra ulaşmadı"))
        if not a["bindirme"] and a["Nc"] > 0:
            y3, m3 = yk[:len(X)], ms[:len(X)]
            bag = {3 * k + i: ([(0, 1.0)] if i == 0 else []) for k in np.flatnonzero(y3) for i in range(3)}
            tut = {3 * k + i for k in np.flatnonzero(m3) for i in range(3)}
            acr = lv.burkulma(X, tri, q["t"], -s0 * a["Nc"] / N, _donusum(3 * len(X), bag, set(range(3 * len(X))) - tut))
            lp = lam * N / a["Nc"]
            if np.isfinite(acr):
                l2 = lp / acr
                Pn = lp * (0.658**l2 if l2 <= 2.25 else 0.877 / l2)
                r = max(r, (1 / Pn, q["ad"] + " burkuluyor"))
                notlar.append(f"{q['ad']}: elastik burkulma yükü, gelen basıncın {acr:.1f} katı.".replace(".", ",", 1) if acr < 100 else f"{q['ad']}: burkulma belirleyici değil.")
        b = _bitir(m, lam, ad, u1, 0, "", [(q["ad"], X6, t6, None, [(*p, q["yuk"][1]) for p in q["yuk"][0]] if q["yuk"][1] else [])], 0, [])
        parca += b.parcalar
        dugum += len(X6)
        en = max(en, r)
    if a["bindirme"]:
        notlar.append("Üst üste binen levhaların kaçıklıkla burkulması ağda yok; formül sonucuna bakın.")
    return AgSonuc(en[0], en[1], a["formul"], a["yuk"], parca, dugum, notlar=notlar)


def coz(a, h=None):
    """Iki agda cozer; ince agin sonucu ve seyrek agin orani."""
    f = {"alin": alin, "taban": taban, "guse": guse}[a["tur"]]
    if h is None:
        h = 14.0 if a["tur"] == "alin" else 20.0 if a["tur"] == "taban" else 12.0
    k = f(a, h)
    s = f(a, KUCULT * h)
    s.kaba = k.oran
    return s
