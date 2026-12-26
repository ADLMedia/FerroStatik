"""Kolon ayaklari: taban plakasi, ankraj, beton ve gereken temel boyutu. N, mm.

Kuvvetler: ayakta D ile buyutulmus deprem (TBDY 9.12.1, 9.2.6), temelde 0.6 D (4.10.3.1b). Dayanimlar CYTHYE 13.7, 13.8, 13.3.9;
levhanin cekmede egilmesi akma cizgileriyle, etkin basinc alani TS EN 1993-1-8 6.2.5; beton TS EN 1992-4.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import product

import numpy as np

from .analiz import dogrultu
from .birlesim import _kaynak
from .civata import FUB, _FU
from .codes import ankraj as ak
from .codes import celik

HARC = 30.0                                                  # harc kalinligi yazilmadiysa
SURT = 0.2                                                   # TS EN 1993-1-8 6.2.2 (6)
FCTD = lambda fck: 0.35 * math.sqrt(fck) / 1.5               # TS 500 3.3.2


@dataclass
class Taban:
    cubuk: str
    levha: str
    ankraj: str
    oran: float
    neden: str
    yuk: str
    N: float                                                 # kN, basinc +
    M: float
    V: float
    T: float                                                 # kN, ankrajlardaki en buyuk toplam cekme
    koni: float | None                                       # donatisiz beton orani
    As: float                                                # mm2, koniyi donatiyla karsilamak icin
    beton: str = ""                                          # donatisiz betonda belirleyen
    olagan: float = 0.0                                      # deprem D ile buyutulmeden oran
    temel: float | None = None                               # m, gereken kare temel
    zimba: float | None = None
    notlar: list = field(default_factory=list)
    ag: dict | None = None                                   # levha agi (ag.py) icin olculer ve belirleyen kuvvet


def bos():
    return {"fck": None, "celik": None, "ayak_x": None, "ayak_y": None, "harc": None, "qt": None, "t": None, "derin": None}


def _kutu(r, o=0.0):
    p = np.array([q for f in r["f"] for l in f for q in l], float)
    return (p.min(0) - o, p.max(0) - o) if len(p) else None


def _ayaklar(M, h):
    """[(kolon, dugum, levha id, ankraj konumlari, cap)] ve {neden: sayi}."""
    say, out = defaultdict(int), []
    ana = defaultdict(list)
    for j, r in h.parts.items():
        if j != r["main"]:
            ana[r["main"]].append(j)
    G = defaultdict(list)
    for b in h.bolts:
        if not b["real"] and b["pos"] and abs(b["dir"][2]) > 0.9:
            for j in b["parts"]:
                G[j].append(b)
    for n in M.mesnetler:
        C = [c for c in M.cubuklar.values() if any(q == n for _, q in c.dugum) and c.id not in M.bagsiz]
        c = next((c for c in C if c.tur == "kolon"), C[0] if C else None)
        if not c:
            continue
        alt = min(c.a[2], c.b[2])
        L = []
        for j in ana[c.id]:
            r = h.parts[j]
            q = r.get("f") and _kutu(r)
            if q and q[1][2] - q[0][2] <= 80 and abs(q[1][2] - alt) < 120 and min(q[1][0] - q[0][0], q[1][1] - q[0][1]) > 100:
                L.append((-(q[1][0] - q[0][0]) * (q[1][1] - q[0][1]), j, q))
        if not L:
            say["taban plakası bulunamadı"] += 1
            continue
        _, j, q = min(L)
        P = [p for b in G[j] for p in b["pos"]]
        if not P:
            say["ankraj bulunamadı"] += 1
            continue
        P = np.unique(np.round(np.array(P, float)[:, :2], 0), axis=0)
        out.append((c, n, j, q, P, ana))
    return out, dict(say)


def _yakin(h):
    """Ankraj cubuklari, uc plakalari ve beton parcalar (yalniz bir kez taranir)."""
    A, B = [], []
    for j, r in h.parts.items():
        t = h.secs.get(r["p"], {}).get("type")
        ad = (r["n"] or "").upper()
        if t == "RU" and ("ANCHOR" in ad or "ANKRAJ" in ad or 200 < r["len"] < 1500 and abs(r["ax"][2]) > 0.9):
            A.append(j)
        elif min(r["max"][k] - r["min"][k] for k in (0, 1)) > 250 and r["max"][2] - r["min"][2] > 200 and ("BETON" in (r["m"] + ad).upper() or "CONCRETE" in r["m"].upper() or r["m"].upper().startswith(("C2", "C3", "C4", "ZERO"))):
            B.append(j)
    return A, B


def _govde(c, h, q, ana, o):
    """Levhanin ustune basan dikey parcalar: [(x0, y0, x1, y1, kaynak ayagi)], levha merkezine gore ve kolon eksenlerinde."""
    s = h.secs[c.asil if hasattr(c, "asil") else c.profil]
    e = celik.enkesit(s)[0]
    if not e or e.tip not in ("I", "M"):
        return None
    k = e.k
    H, B = k.h / 2, k.b / 2
    K = _kaynak(h)
    a = lambda i, j: max(K[i].get(j, (0.0, 0.0)))
    return e, H, B, a


def _hazirla(c, j, q, P, h, ana, A, B, y):
    o = (q[0] + q[1]) / 2
    t = float(q[1][2] - q[0][2])
    X = np.array([c.yerel[0], c.yerel[1]], float)
    X /= np.linalg.norm(X)
    Y = np.array([-X[1], X[0]])
    R = np.c_[X, Y]                                          # kolonun kesit yuksekligi x'
    don = lambda p: (np.asarray(p, float)[..., :2] - o[:2]) @ R
    kol = don(c.a if c.a[2] < c.b[2] else c.b)
    g = _govde(c, h, q, ana, o)
    if not g:
        return None, "kolon kesiti I ya da kutu değil"
    e, H, W, kay = g
    k, sk = e.k, 0.8 * kay(j, c.id)
    D = [(-H, -W, -H + k.tf, W, sk), (H - k.tf, -W, H, W, sk)]
    D += [(-H, -k.tw / 2, H, k.tw / 2, sk)] if e.tip == "I" else [(-H, -W, H, -W + k.tw, sk), (-H, W - k.tw, H, W, sk)]
    D = [(a + kol[0], b + kol[1], c_ + kol[0], d + kol[1], s) for a, b, c_, d, s in D]
    nb = 0
    for i in ana[c.id]:
        r = h.parts[i]
        z = r.get("f") and i != j and _kutu(r)
        if not z or abs(z[0][2] - q[1][2]) > 8 or z[1][2] - z[0][2] < 60:
            continue
        p = don([v for f in r["f"] for l in f for v in l if v[2] < q[1][2] + 12])
        if len(p) and min(np.ptp(p, axis=0)) <= 40:          # ayak berkitmesi
            D.append((*p.min(0), *p.max(0), 0.8 * kay(j, i)))
            nb += 1
    kos = np.array([v for f in h.parts[j]["f"] for l in f for v in l], float)
    lv = don(kos)
    Ank = don(P)
    # ankraj cubugu, uc plakasi, beton
    cap, hef, Ah, mal = None, None, None, None
    for i in A:
        r = h.parts[i]
        m = (np.array(r["min"], float) + r["max"]) / 2
        if np.abs(P - m[:2]).sum(1).min() < 25 and r["min"][2] < q[0][2] < r["max"][2] + 60:
            cap = float(h.secs[r["p"]].get("HEIGHT") or r["max"][0] - r["min"][0])
            mal = r["m"]
            uc = [z for z in ((h.parts[v]["min"], h.parts[v]["max"]) for v in {r["main"], *ana[r["main"]]}) if z[1][2] < q[0][2] - 100 and abs(z[0][0] + z[1][0] - 2 * m[0]) + abs(z[0][1] + z[1][1] - 2 * m[1]) < 60]
            uc = [z for z in uc if z[1][2] - z[0][2] <= 40 and z[1][0] - z[0][0] > 1.5 * cap]
            if uc:
                z = max(uc, key=lambda z: (z[1][0] - z[0][0], z[1][2]))
                hef = float(q[0][2] - z[1][2])
                Ah = float((z[1][0] - z[0][0]) * (z[1][1] - z[0][1]) - math.pi * cap**2 / 4)
            else:
                hef = float(q[0][2] - r["min"][2])
            break
    bet = None
    for i in B:
        r = h.parts[i]
        if r["min"][0] <= o[0] <= r["max"][0] and r["min"][1] <= o[1] <= r["max"][1] and abs(r["max"][2] - q[0][2]) < 100:
            bet = np.array([[r["min"][0], r["min"][1]], [r["max"][0], r["max"][1]]], float)
            derin = r["max"][2] - r["min"][2]
    if y.get("ayak_x") and y.get("ayak_y"):
        m = P.mean(0)
        bet = np.array([m - [y["ayak_x"] / 2, y["ayak_y"] / 2], m + [y["ayak_x"] / 2, y["ayak_y"] / 2]])
        derin = 1e4
    if bet is not None:
        v = don(np.array([[bet[a][0], bet[b][1]] for a, b in product((0, 1), (0, 1))]))
        bet = (*v.min(0), *v.max(0), float(derin))
    return dict(o=o, R=R, t=t, D=D, lv=(*lv.min(0), *lv.max(0)), Ank=Ank, cap=cap, hef=hef, Ah=Ah, mal=mal, bet=bet, nb=nb, e=e, kol=kol, kaynak=kay(j, c.id)), None


def levha_cekme(Ank, D, lv, t, fy, cap):
    """Her ankrajin levhayi egerek aktarabildigi cekme (kaldirma etkisi olmadan), N: akma cizgisi kaliplarinin en kucugu.

    Yerel kaliplar SCI P398 Tablo 5.3 (2 pi m, 4m + 1.25e). Ek olarak kolon ve berkitmelerin dis zarfina degen her dogru boyunca
    levha kirilir; dogrunun otesindeki ankrajlar esit cekilir (tablodaki bp/2 kalibi ve baslik ucu disinda kalan koseler).
    """
    mp = 0.9 * fy * t * t / 4
    F = np.full(len(Ank), np.inf)
    s = min(d[4] for d in D)
    for k, p in enumerate(Ank):
        m = min(math.hypot(max(x0 - p[0], p[0] - x1, 0), max(y0 - p[1], p[1] - y1, 0)) - w for x0, y0, x1, y1, w in D)
        m = max(m, 0.5 * cap)
        e = min(p[0] - lv[0], p[1] - lv[1], lv[2] - p[0], lv[3] - p[1])
        F[k] = mp * min(2 * math.pi, (4 * m + 1.25 * max(e, 0)) / m)
    kose = np.array([(x, y) for x0, y0, x1, y1, _ in D for x in (x0, x1) for y in (y0, y1)])
    lk = np.array([(lv[0], lv[1]), (lv[2], lv[1]), (lv[2], lv[3]), (lv[0], lv[3])])
    for g in np.radians(np.arange(0, 360, 3)):
        n = np.array([math.cos(g), math.sin(g)])
        c = float((kose @ n).max()) + s
        u = Ank @ n - c
        ot = u > 1
        if not ot.any():
            continue
        q = lk @ n - c                                       # dogrunun levha icindeki boyu
        K = [lk[i] + (lk[i - 3] - lk[i]) * q[i] / (q[i] - q[i - 3]) for i in range(4) if q[i] * q[i - 3] < 0]
        if len(K) == 2:
            F[ot] = np.minimum(F[ot], mp * float(np.linalg.norm(K[0] - K[1])) / float(np.maximum(u[ot], 0.5 * cap).sum()))
    return F


def tabanlar(M, h, s, y):
    """([Taban], {neden: sayi}). y: yukler['taban']; beton sinifi yoksa bos."""
    y = {**bos(), **(y or {})}
    if not y["fck"]:
        return [], {}
    L, say = _ayaklar(M, h)
    say = defaultdict(int, say)
    A, B = _yakin(h)
    out, onbellek = [], {}
    for c, n, j, q, P, ana in L:
        g, neden = _hazirla(c, j, q, P, h, ana, A, B, y)
        if not g:
            say[neden] += 1
            continue
        out.append(_bir(M, h, s, y, c, n, j, q, g, onbellek))
    out.sort(key=lambda x: -x.oran)
    return out, dict(say)


def _kuvvet(s, n, dz, o, R, X):
    """Mesnet tepkisi levha altinda, kolon eksenlerinde: (F (3, m), M (2, m)) duragan ve deprem (isaretsiz) paylari."""
    r = s.R[n]
    E = np.zeros_like(r)
    D = np.zeros_like(r)
    if s.deprem:
        d = s.deprem
        for k, (_, _, e) in enumerate(s.birlesim):
            if e:
                E[:, k] = dogrultu(*d["R"][n], e)
                D[:, k] = dogrultu(d["R"][n][0] * d["D"][0], d["R"][n][1] * d["D"][1], e)

    v = X - o                                                # dugumden levha merkezine kol
    def tasi(r, mut=False):
        a = np.abs if mut else (lambda z: z)
        sg = 1 if mut else -1
        Mx = r[3] + a(v[1]) * r[2] + sg * a(v[2]) * r[1]
        My = r[4] + a(v[2]) * r[0] + sg * a(v[0]) * r[2]
        Q = np.abs(R) if mut else R
        F2, M2 = Q.T @ r[:2], Q.T @ np.stack([Mx, My])
        return r[2], F2, M2
    return tasi(r), tasi(E, True), tasi(D, True)


def _bir(M, h, s, y, c, n, j, q, g, onbellek):
    notlar = []
    fck, Fyp = float(y["fck"]), celik.akma(h.parts[j]["m"], g["t"]) or 235.0
    d = g["cap"] or 20.0
    if y["celik"] in FUB:
        Fub = FUB[y["celik"]]
    else:
        Fub = _FU.get(celik.akma(g["mal"] or "S235JR", 10), 360.0)
    lv, Ank, t = g["lv"], g["Ank"], g["t"]
    # --- beton: CYTHYE 13.7
    A1 = (lv[2] - lv[0]) * (lv[3] - lv[1])
    if g["bet"]:
        b = g["bet"]
        m = max(min(b[2] / lv[2] if lv[2] > 0 else 1, b[0] / lv[0] if lv[0] < 0 else 1, b[3] / lv[3] if lv[3] > 0 else 1, b[1] / lv[1] if lv[1] < 0 else 1), 1.0)
    else:
        m = 1.0
        notlar.append("Beton ayak ölçüsü girilmedi: kenar etkisi hesapta yok, beton dayanımı yayılma payı olmadan alındı.")
    fcd = 0.65 * 0.85 * fck * min(m, 2.0)
    cc = t * math.sqrt(0.9 * Fyp / (3 * fcd))
    nx, ny = (max(int((lv[2 + e] - lv[e]) / 10), 8) for e in (0, 1))
    gx, gy = (lv[e] + (np.arange(k) + 0.5) * (lv[2 + e] - lv[e]) / k for e, k in ((0, nx), (1, ny)))
    GX, GY = (v.ravel() for v in np.meshgrid(gx, gy, indexing="ij"))
    ic = np.zeros(len(GX), bool)
    for x0, y0, x1, y1, _ in g["D"]:
        ic |= (GX > x0 - cc) & (GX < x1 + cc) & (GY > y0 - cc) & (GY < y1 + cc)
    goz = np.c_[GX, GY][ic]
    alan = np.full(len(goz), A1 / len(GX))
    # --- ankraj: 13.3.9, disli govde
    Ab = math.pi * d * d / 4
    Tc, Vc = 0.75 * 0.75 * Fub * Ab, 0.75 * 0.45 * Fub * Ab
    Tl = levha_cekme(Ank, g["D"], lv, t, Fyp, d)
    if g["Ah"]:
        Ts = ak.siyrilma(g["Ah"], fck)
    else:
        Ts = math.inf
        notlar.append("Ankrajın ucunda plaka bulunamadı; betondan sıyrılmaya bakılmadı.")
    Td = np.minimum(np.minimum(Tl, Tc), Ts)
    k = (np.round(np.r_[lv, Ank.ravel(), t, fcd, Td], 0).tobytes(), len(goz))
    S = onbellek.get(k) or onbellek.setdefault(k, ak.Ayak(goz, alan, fcd, Ank, Td))
    X = M.dugumler[n]
    o = np.array([g["o"][0], g["o"][1], q[0][2]])
    (N, F, Mm), (Ne, Fe, Me), (Nd, Fd, Md) = _kuvvet(s, n, 0, o, g["R"], np.asarray(X, float))
    dep = np.array([bool(e) for *_, e in s.birlesim])
    V = np.hypot(np.abs(F[0]) + Fd[0], np.abs(F[1]) + Fd[1])
    en = (0.0, "", 0, 0.0, 0.0)
    olagan, ag = 0.0, None
    if s.deprem:                                             # TBDY 9.12.4 (b)(1): kolonun akma momentinden buyugu gerekmez
        k_, Fy = g["e"].k, celik.akma(c.malzeme, g["e"].k.tf) or 235.0
        Ry = 1.4 if Fy <= 235 else 1.3 if Fy <= 275 else 1.25
        for u, Wp in ((1, k_.Wply), (0, k_.Wplz)):
            Md[u] = np.minimum(Md[u], np.maximum(1.1 * Ry * Fy * Wp - np.abs(Mm[u]), Me[u]))
    Tt = np.zeros(len(N))
    ky = np.zeros(len(N), int)
    for a, b, e in product((1, -1), repeat=3):
        n_, mx, my = N + a * Nd, Mm[0] + b * Md[0], Mm[1] + e * Md[1]
        # surtunme depremde sayilmaz (TS EN 1992-4 C.5)
        v = np.maximum(V - np.where(dep, 0.0, SURT * np.maximum(n_, 0)), 0) / (len(Ank) * Vc)
        az = np.clip(1.3 - v, 0.3, 1.0)
        kat = np.ceil(az * 10 - 1e-9) / 10
        for w in np.unique(kat):
            k = np.flatnonzero(kat == w)
            u = max(w - 0.1, 0.3) if w < 1 else 1.0
            r, pay = S.oran(n_[k], mx[k], my[k], u)
            olagan = max(olagan, float(S.oran(N[k] + a * Ne[k], Mm[0][k] + b * Me[0][k], Mm[1][k] + e * Me[1][k], u)[0].max()))
            i = int(r.argmax())
            if np.isfinite(r[i]) and (ag is None or r[i] > ag["formul"]):
                ag = {"tur": "taban", "formul": float(r[i]), "yuk": s.birlesim[int(k[i])][0], "t": t, "fy": Fyp, "lv": tuple(map(float, lv)), "D": g["D"], "Ank": Ank, "d": d, "Ft": min(Tc, Ts) * u, "fcd": fcd, "fck": fck,
                      "hef": g["hef"] or 15 * d, "N": float(n_[k[i]]), "Mx": float(mx[k[i]]), "My": float(my[k[i]])}
            if r[i] > en[0]:
                ad = "Beton ve levha basınçta" if pay[i] < 0.5 else ("Ankraj çubuğu çekmede" if Tc <= min(Tl.min(), Ts) else "Taban plakası ankrajda eğiliyor" if Tl.min() <= Ts else "Ankraj betondan sıyrılıyor")
                en = (float(r[i]), ad, int(k[i]), float(np.hypot(mx[k[i]], my[k[i]])), float(n_[k[i]]))
        i = int(v.argmax())
        if v[i] > en[0]:
            en = (float(v[i]), "Ankraj kesmesi", i, float(np.hypot(mx[i], my[i])), float(n_[i]))
        T, k = S.cekme(n_, mx, my)
        ky = np.where(T > Tt, k, ky)
        Tt = np.maximum(T, Tt)
    # --- kaynak: baslik cekmesi (ayaktaki berkitmeler sayilmaz)
    kk, a_ = g["e"].k, g["kaynak"]
    if a_ > 0 and g["e"].tip == "I" and not g["nb"]:
        Fg = np.maximum((np.abs(Mm[1]) + Md[1]) / (kk.h - kk.tf) - (N - Nd) * kk.b * kk.tf / kk.A, 0)
        Rk = 0.75 * 0.6 * 360 * 1.5 * 0.7071 * a_ * (2 * kk.b - kk.tw - 4 * a_)
        i = int(Fg.argmax())
        if Fg[i] / Rk > en[0]:
            en = (float(Fg[i] / Rk), "Kolon-levha kaynağı", i, float(np.abs(Mm[1][i]) + Md[1][i]), float(N[i]))
    # --- donatisiz beton
    koni, As, bn, i = None, 0.0, "", int(Tt.argmax())
    harc = HARC if y["harc"] is None else float(y["harc"])
    he = g["hef"] and g["hef"] - harc
    ken = g["bet"] and g["bet"][:4]
    if he and he > 0:
        koni = 0.0
        if Tt[i] > 1:
            grup = S.calisan(int(ky[i]))
            koni = float(Tt[i] / max(ak.koni(Ank[grup], he, fck, ken), 1.0))
            As, bn = float(Tt[i] / (420 / 1.15)), "koni"
        if ken:
            for e, i_ in product((0, 1), (1, -1)):
                v = np.maximum(np.maximum(i_ * F[e], 0) + Fd[e] - np.where(dep, 0, SURT * np.maximum(N, 0)), 0)
                if v.max() > 1:
                    k = float(v.max() / max(ak.kenar_kesme(Ank, d, he, fck, ken, g["bet"][4], (e, i_)), 1.0))
                    if k > koni:
                        koni, bn = k, "kenar"
        if y["harc"] is None:
            notlar.append(f"Harç kalınlığı girilmedi, {HARC:.0f} mm alındı.")
        T_ = Tt.max() > 1
        if T_ and (d < 22 or he < 15 * d) or not T_ and (d < 20 or he < 300):
            notlar.append(f"ÇYTHYE 13.8: {'çekme alan ankrajda çap en az 22 mm, gömme 15d' if T_ else 'ankraj çapı en az 20 mm, gömme 300 mm'} ister; burada M{d:.0f}, gömme {he:.0f} mm.")
    if len(Ank) < 4:
        notlar.append("ÇYTHYE 13.8 en az 4 ankraj ister.")
    if ken:
        k = min((Ank[:, 0] - ken[0]).min(), (Ank[:, 1] - ken[1]).min(), (ken[2] - Ank[:, 0]).min(), (ken[3] - Ank[:, 1]).min())
        if k < 6 * d - 1:
            notlar.append(f"ÇYTHYE 13.8: ankraj beton kenarından en az 6d = {6 * d:.0f} mm uzak olmalı; burada {k:.0f} mm.")
    T_ = Taban(c.id, f"PL{t:.0f}*{lv[2] - lv[0]:.0f}*{lv[3] - lv[1]:.0f}", f"{len(Ank)}M{d:.0f}", en[0], en[1], s.birlesim[en[2]][0], en[4] / 1e3, en[3] / 1e6, float(V[en[2]]) / 1e3, float(Tt.max()) / 1e3, koni, As, bn, max(olagan, 0.0) if en[1] != "Ankraj kesmesi" else 0.0, notlar=notlar, ag=ag)
    if y["qt"] and y["t"] and y["derin"]:
        T_.temel, T_.zimba = _temel(s, y, g, N, F, Mm, Ne, Fe, Me, fck)
    return T_


def _temel(s, y, g, N, F, Mm, Ne, Fe, Me, fck):
    """(gereken kare temel m, zimbalama orani). qt: zemin tasarim dayanimi kN/m2; t: temel kalinligi, derin: alt kot derinligi (mm)."""
    k = 0.6 * max(s.deprem["D"]) if s.deprem else 1.0         # TBDY 4.10.3.1 (b)
    k = max(k, 1.0)
    H = float(y["derin"])
    mx, my = np.abs(Mm[0]) + k * Me[0] + (np.abs(F[1]) + k * Fe[1]) * H, np.abs(Mm[1]) + k * Me[1] + (np.abs(F[0]) + k * Fe[0]) * H
    G = (25e-6 * float(y["t"]) + 18e-6 * max(H - float(y["t"]), 0))   # N/mm2
    B = np.arange(500.0, 8001.0, 50.0)[:, None]
    ok = np.ones((len(B), len(N)), bool)
    for a in (1, -1):
        W = N + a * k * Ne + G * 0.9 * B**2 if a < 0 else N + k * Ne + G * 1.4 * B**2
        ex, ey = mx / np.maximum(W, 1), my / np.maximum(W, 1)
        A = np.maximum(B - 2 * ex, 0) * np.maximum(B - 2 * ey, 0)
        ok &= (W > 0) & (np.maximum(ex, ey) <= B / 3) & (W <= float(y["qt"]) * 1e-3 * A)
    i = np.flatnonzero(ok.all(1))
    if not len(i):
        return math.inf, None
    b, d = float(B[i[0], 0]), float(y["t"]) - 70              # paspayi 50 mm + donati
    if d <= 50:
        return b / 1e3, None
    lv = g["bet"][:4] if g["bet"] else g["lv"]
    u, v = lv[2] - lv[0] + d, lv[3] - lv[1] + d
    P = float((N + k * Ne).max())
    P *= max(1 - u * v / b**2, 0)
    return b / 1e3, P / (FCTD(fck) * 2 * (u + v) * d)
