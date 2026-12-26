"""Moment aktaran alin levhali birlesimler: civata siralari, alin levhasi, kolon basligi ve govdesi, baslik kaynagi. N, mm.

Cekme bolgesi TS EN 1993-1-8 esdeger T parcasi (codes/tparca.py); dayanim katsayilari, kolon govdesi ve kaynak CYTHYE Bolum 13.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .civata import FUB, YUKSEK, _FU
from .codes import celik
from .codes.tparca import Yuz, siralar
from .model.guse import _noktalar
from .tahkik import _uc_moment

E = 200000.0
ANAHTAR = {12: 18, 16: 24, 20: 30, 22: 34, 24: 36, 27: 41, 30: 46, 36: 55}   # alti kose somun, ISO 4014/7411 civata basi genisligi
NEDEN = {1: "eğiliyor", 2: "cıvatayla birlikte eğiliyor", 3: "Cıvata çekmesi", 4: "gövdesi çekmede"}


@dataclass
class Birlesim:
    cubuk: str
    uc: int
    karsi: str                                               # kolon ya da karsi cubuk
    levha: str
    civata: str
    oran: float
    neden: str
    yuk: str
    M: float                                                 # kNm, belirleyen birlesimde
    Md: float                                                # kNm, o yondeki moment dayanimi
    V: float
    N: float
    Mp: float                                                # kirisin olasi plastik momenti kNm
    notlar: list = field(default_factory=list)
    yer: tuple = ()
    kolon: tuple = ()                                        # TBDY 9.3.4.3: (tcf, bbf, tbf, Fyb, Fyc, sureklilik levhasi kalinligi; yoksa 0, tek yandaysa -1)
    ag: dict | None = None                                   # levha agi (ag.py) icin olculer ve belirleyen kuvvet


def _kaynak(h):
    if not hasattr(h, "_kaynakli"):
        h._kaynakli = defaultdict(dict)
        for w in h.welds:
            s = (float(w.get("s1") or 0), float(w.get("s2") or 0))
            for a, b in ((w["a"], w["b"]), (w["b"], w["a"])):
                h._kaynakli[a][b] = max(h._kaynakli[a].get(b, (0.0, 0.0)), s)
    return h._kaynakli


def _uclar(M, h):
    """{(cubuk, uc): [civata grubu]}: moment aktaran uclardaki alin levhasi civatalari."""
    out = defaultdict(list)
    for b in h.bolts:
        if not b["real"] or not b["pos"]:
            continue
        d = np.array(b["dir"], float)
        o = np.mean(np.array(b["pos"], float), 0)
        sahip = {j if j in M.cubuklar else h.parts[j]["main"] for j in b["parts"] if j in h.parts}
        if sum(q in M.cubuklar and M.cubuklar[q].tur in ("kolon", "makas", "kiris") for q in sahip) < 2:
            continue
        for j in b["parts"]:
            r = h.parts.get(j)
            if not r or j in M.cubuklar or r["main"] not in M.cubuklar:
                continue
            c = M.cubuklar[r["main"]]
            if c.tur == "kolon" or c.id in M.bagsiz or abs(d @ c.yon) < 0.7:
                continue
            s = float((o - c.a) @ c.yon)
            k = 0 if s < c.L / 2 else 1
            if c.uc[k] == "rijit" and min(abs(s), abs(c.L - s)) < 400:
                out[c.id, k].append((b, j))
    return out


class _Atla(Exception):
    pass


def _kutu(r, o, n, y, z):
    p = np.array([q for f in r["f"] for l in f for q in l], float)
    if not len(p):
        return None
    p = p - o
    v = np.c_[p @ n, p @ y, p @ z]
    return v.min(0), v.max(0)


def _geometri(M, h, i, k, L):
    c = M.cubuklar[i]
    s = h.secs[c.profil]
    e = celik.enkesit(s)[0]
    if not e or e.tip != "I":
        raise _Atla("I dışı kiriş")
    if len({round(b["d"]) for b, _ in L}) > 1:
        raise _Atla("farklı çapta cıvata")
    n = np.array(L[0][0]["dir"], float)
    n /= np.linalg.norm(n)
    n *= 1 if (n @ c.yon) * (1 if k else -1) > 0 else -1     # kiristen disari
    z = c.yerel - (c.yerel @ n) * n
    z /= np.linalg.norm(z)
    y = np.cross(n, z)
    lev = sorted({j for _, j in L})
    pos = np.unique(np.round([p for b, _ in L for p in b["pos"]], 1), axis=0)
    o = c.a + c.yon * float(((np.mean(pos, 0) - c.a) @ n) / (c.yon @ n))   # kiris ekseninin levhayi deldigi yer
    kt = [_kutu(h.parts[j], o, n, y, z) for j in lev]
    if any(q is None or q[1][0] - q[0][0] > 60 for q in kt):
        raise _Atla("levha okunamadı")
    tp = float(min(q[1][0] - q[0][0] for q in kt))
    P0, P1 = np.min([q[0] for q in kt], 0), np.max([q[1] for q in kt], 0)
    q = (pos - o) @ np.c_[y, z]
    q = q[np.argsort(-q[:, 1])]
    sira = []
    for a in q:
        if sira and abs(sira[-1][0][1] - a[1]) < 8:
            sira[-1].append(a)
        else:
            sira.append([a])
    if any(len(v) != 2 for v in sira) or len(sira) < 2:
        raise _Atla("sırada ikiden farklı sayıda cıvata")
    w = [abs(v[0][0] - v[1][0]) for v in sira]
    zs = [float((v[0][1] + v[1][1]) / 2) for v in sira]
    if max(w) - min(w) > 5 or max(abs(v[0][0] + v[1][0]) for v in sira) > 20:
        raise _Atla("cıvata düzeni simetrik değil")
    return c, e, n, y, z, o, lev, tp, P0, P1, zs, float(np.mean(w))


def _kiris_tarafi(M, h, c, e, k, lev, n, y, z, o, P0, P1):
    """(basliklar [(z orta, t, b, Fy, kaynak ayaklari, parca)], govdeler [(z0, z1, tw)], notlar)."""
    K, cos = _kaynak(h), abs(c.yon @ n)
    ky = lambda i: max((K[j].get(i, (0.0, 0.0)) for j in lev), default=(0.0, 0.0))
    ks, Fy = e.k, celik.akma(c.malzeme, e.k.tf)
    hy = ks.h / 2 / cos
    B = [(q * (hy - ks.tf / 2 / cos), ks.tf / cos, ks.b, Fy, ky(c.id), None) for q in (1, -1)]
    G = [(-hy, hy, ks.tw)]
    aday = {j for j, r in h.parts.items() if r["main"] == c.id and j != c.id} if not hasattr(h, "_ana") else set(h._ana.get(c.id, ()))
    for j in lev:
        aday |= set(K[j])
    for j in sorted(aday - set(lev) - set(M.cubuklar)):
        r = h.parts.get(j)
        q = r and _kutu(r, o, n, y, z)
        if not q or q[1][0] < P0[0] - 15 or q[0][0] > P0[0] + 5:   # levhaya deymeli
            continue
        (x0, y0, z0), (x1, y1, z1) = q
        if y1 - y0 <= 40 and abs(y0 + y1) < 30:              # govde duzleminde levha: guse govdesi ya da uzanti berkitmesi
            p = np.array([a for f in r["f"] for l in f for a in l], float) - o
            p = p[p @ n > P0[0] - 30] @ z
            if len(p) and np.ptp(p) > 30:
                G.append((float(p.min()), float(p.max()), float(y1 - y0)))
        elif y1 - y0 >= 0.4 * ks.b and abs(y0 + y1) < 30:    # guse basligi
            p = np.array([a for f in r["f"] for l in f for a in l], float) - o
            p = p[p @ n > P0[0] - 40] @ z
            if len(p) and 3 < np.ptp(p) < 80 and (p.max() > hy + 30 or p.min() < -hy - 30):
                t = min(float(np.ptp(p)), 60.0)
                B.append((float(p.min() + p.max()) / 2, t, float(y1 - y0), celik.akma(r["m"], t) or Fy, ky(j), j))
    B.sort(key=lambda q: -q[0])
    return B, G


def _ciftle(engel):
    """Govdenin iki yanina ayri ayri konmus karsilikli berkitmeler tek berkitme sayilir."""
    out, kalan = [v for v in engel if min(v[2], v[3]) > 0], [v for v in engel if min(v[2], v[3]) <= 0 < max(v[2], v[3])]
    while kalan:
        a = kalan.pop()
        es = [b for b in kalan if abs(a[0] - b[0]) < 15 and (a[2] > 0) != (b[2] > 0)]
        if es:
            b = min(es, key=lambda b: abs(a[0] - b[0]))
            kalan.remove(b)
            a = ((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]), min(a[4], b[4]))
        out.append(a)
    return sorted(out, key=lambda v: -v[0])


def _kolon_tarafi(M, h, i2, n, y, o, z, zs, w):
    """Kolonun T parcasi verileri; basliga baglanmiyorsa _Atla."""
    c = M.cubuklar[i2]
    e = celik.enkesit(h.secs[c.profil])[0]
    if not e or e.tip != "I" or abs(n @ c.yerel) < 0.95:
        raise _Atla("kolon gövdesine ya da kutu kolona bağlanıyor")
    ks = e.k
    yon = c.yon if c.yon @ z > 0 else -c.yon
    cos = abs(yon @ z)
    zk = lambda p: float((np.asarray(p, float) - o) @ yon) / cos
    engel, As = [], []
    adaylar = set(h._ana.get(i2, ())) | set(_kaynak(h)[i2])
    for j in sorted(adaylar - set(M.cubuklar)):
        r = h.parts.get(j)
        if not r or not r.get("f"):
            continue
        p = _noktalar(c, r)
        a, b = p.min(0), p.max(0)
        if b[0] - a[0] > 40 or b[2] - a[2] < 0.6 * (ks.h - 2 * ks.tf) or b[2] > ks.h / 2 + 60 or a[2] < -ks.h / 2 - 60:
            continue
        s = float(a[0] + b[0]) / 2
        q = zk(c.a + s * c.yon)
        if abs(q) < 1500:
            gen = min(b[1], ks.b / 2) - ks.tw / 2 if b[1] > ks.tw else 0.0
            sol = min(-a[1], ks.b / 2) - ks.tw / 2 if -a[1] > ks.tw else 0.0
            engel.append((q, float(b[0] - a[0]), gen, sol, celik.akma(r["m"], float(b[0] - a[0])) or 235.0))
    uc = sorted((zk(c.a), zk(c.b)))
    return c, e, _ciftle(engel), uc


def _destek(h, L, i2, lev, n, y, w, d):
    """Kolon basliginin arkasindaki levhalarin t^2 fy'si; iki yanda da varsa."""
    en = []
    for b, _ in L:
        t = [(float(np.ptp(np.array([q for f in h.parts[j]["f"] for l in f for q in l], float) @ n)), celik.akma(h.parts[j]["m"], 10) or 0.0)
             for j in b["parts"] if j in h.parts and j not in lev and j != i2 and h.parts[j]["main"] == i2 and h.parts[j]["f"]]
        t = [t_ * t_ * f for t_, f in t if t_ < 45]
        en.append(max(t, default=0.0))
    return min(en, default=0.0)


def birlesimler(M, h, s, sinif, dis_disarida=False):
    """([Birlesim], {neden: bakilmayan uc sayisi})."""
    say = defaultdict(int)
    if sinif not in FUB:
        return [], dict(say)
    h._ana = defaultdict(list)
    for j, r in h.parts.items():
        if j != r["main"]:
            h._ana[r["main"]].append(j)
    U = _uclar(M, h)
    for i, c in M.cubuklar.items():
        for k in (0, 1):
            if c.uc[k] == "rijit" and (i, k) not in U and c.tur in ("kiris", "makas") and i not in M.bagsiz:
                say["cıvatalı alın levhası yok"] += 1
    son = {}
    for q, (i, _, _) in enumerate(s.C.meta):
        son.setdefault(i, [q, q])[1] = q
    Ed = np.stack([s.deprem_f(e) if e else np.zeros(s.f.shape[:2]) for _, _, e in s.birlesim], -1)
    w_ = np.stack([np.einsum("eij,ej->ei", s.C.R3, sum((v * s.Y.W[a] for a, v in k.items() if a in s.Y.W), np.zeros((len(s.C.el), 3)))) for _, k, _ in s.birlesim], -1)
    out, panel = [], defaultdict(list)
    for (i, k), L in U.items():
        if i not in son:
            continue
        try:
            x, pn = _bir(M, h, s, i, k, L, son[i][k], Ed, w_, FUB[sinif], sinif, dis_disarida)
        except _Atla as a:
            say[str(a)] += 1
            continue
        out.append(x)
        if pn:
            panel[pn[0]].append((x, *pn[1:]))
    _panel(M, h, s, panel)
    out.sort(key=lambda x: -x.oran)
    return out, dict(say)


def _bir(M, h, s, i, k, L, q, Ed, w_, Fub, sinif, dis_disarida):
    c, e, n, y, z, o, lev, tp, P0, P1, zs, w = _geometri(M, h, i, k, L)
    d = float(L[0][0]["d"])
    Ab, Fnt = math.pi * d * d / 4, 0.75 * Fub
    Fnv = (0.563 if dis_disarida and sinif in YUKSEK else 0.45) * Fub
    Ft2, ew = 2 * 0.75 * Fnt * Ab, ANAHTAR.get(round(d), 1.5 * d) * 1.1547 / 4
    mal = h.parts[lev[0]]["m"]
    Fyp = min((celik.akma(h.parts[j]["m"], tp) or 0.0) for j in lev)
    if not Fyp:
        raise _Atla("levha malzemesi tanınmadı")
    karsi = {j if j in M.cubuklar else h.parts[j]["main"] for b, _ in L for j in b["parts"] if j in h.parts} - {i}
    karsi = [j for j in karsi if j in M.cubuklar]
    if len(karsi) != 1:
        raise _Atla("karşı parça belirsiz")
    i2, notlar = karsi[0], []
    B, G = _kiris_tarafi(M, h, c, e, k, lev, n, y, z, o, P0, P1)
    kol = _kolon_tarafi(M, h, i2, n, y, o, z, zs, w) if M.cubuklar[i2].tur == "kolon" else None
    destek = _destek(h, L, i2, lev, n, y, w, d) if kol else 0.0
    ep = min(P1[1] - w / 2, -P0[1] - w / 2)
    if ep <= 0:
        raise _Atla("cıvata levha kenarında")
    # --- ic kuvvetler: + moment yerel z ustunu basinca calistirir
    a, b = s.C.meta[q][1:]
    sp = min(max(float((o - c.a) @ c.yon), a), b) - a
    f, W = s.f[q:q + 1], w_[q:q + 1, 2]
    x_ = np.array([sp])
    My = _uc_moment(f, W, x_, x_, 2, 4, 1)[0][0]
    t_ = sp / max(s.C.L[q], 1e-9)
    eM = Ed[q, 4] * (1 - t_) + Ed[q, 10] * t_
    u = 6 * k
    Nt = (-1 if k == 0 else 1) * s.f[q, u]                   # + cekme
    eN, V = Ed[q, u], np.hypot(np.abs(s.f[q, u + 1]) + Ed[q, u + 1], np.abs(s.f[q, u + 2]) + Ed[q, u + 2])
    nb = 2 * len(zs)
    tb = min(tp, kol[1].k.tf if kol else tp)
    Fu = _FU.get(celik.akma(mal, 10), 360.0)
    ez = 0.75 * min(2.4 * d * tb * Fu, 1.2 * max(ep - (d + 2) / 2, 1) * tb * Fu)
    frv = V / (nb * Ab)
    azal = np.clip(1.3 - frv / (0.75 * Fnv), 0.3, 1.0)       # Denk. 13.13: kesmeyle birlikte cekme
    en = [(float((V / nb / ez).max()), "Alın levhasında ezilme", int((V / nb / ez).argmax()), 0.0, 0.0), (float((frv / (0.75 * Fnv)).max()), "Cıvata kesmesi", int(frv.argmax()), 0.0, 0.0)]
    pn, ag = None, None
    for yon in (1, -1):                                      # +1: cekme ustte (negatif moment)
        Mt = np.maximum(-yon * My + eM, 0.0)
        zz = [yon * v for v in (zs if yon > 0 else zs[::-1])]
        bas = sorted(((yon * v[0], *v[1:]) for v in B), key=lambda v: -v[0])
        zc, tc, bc, Fc_, _, guse_b = bas[-1]
        kolu = [v - zc for v in zz]
        ic = [r for r, v in enumerate(kolu) if v > 0.25 * (bas[0][0] - zc)]   # basinc basligina yakin siralar cekmeye sayilmaz
        if not ic:
            raise _Atla("çekme tarafında cıvata yok")
        zz, kolu = [zz[r] for r in ic], [kolu[r] for r in ic]
        gv = [(min(yon * g[0], yon * g[1]), max(yon * g[0], yon * g[1]), g[2]) for g in G]
        kp = lambda v: 0.8 * max(v)                          # kaynak ayagi: m ve m2'den dusulur
        sw = kp(bas[0][4])
        ust = max(v[1] for v in gv)
        govsuz = [r for r, v in enumerate(zz) if v > bas[0][0] and v > ust]
        lu = float(P1[2] if yon > 0 else -P0[2])
        tw = min((g[2] for g in gv if any(g[0] - 5 <= v <= g[1] + 5 for v in zz)), default=e.k.tw)
        m = w / 2 - tw / 2 - sw
        Y = [Yuz(zz, m, ep, tp, Fyp, w, [(v[0], v[1] / 2 + kp(v[4])) for v in bas], tw, celik.akma(c.malzeme, tw) or Fyp, uc=None if govsuz else lu if zz[0] > bas[0][0] else None,
                 dis=(max(zz[0] - bas[0][0] - bas[0][1] / 2 - kp(bas[0][4]), 1.0), max(lu - zz[0], 1.0), float(P1[1] - P0[1])) if govsuz else None, dis_n=len(govsuz))]
        if len(govsuz) > 1:
            raise _Atla("berkitmesiz uzantıda birden çok sıra")
        if kol:
            c2, e2, eng, (u0, u1) = kol
            k2, Fy2 = e2.k, celik.akma(c2.malzeme, e2.k.tf)
            if not Fy2:
                raise _Atla("kolon malzemesi tanınmadı")
            m2, ec = w / 2 - k2.tw / 2 - 0.8 * e2.r, (k2.b - w) / 2
            if ec <= 0:
                raise _Atla("cıvata kolon başlığı dışında")
            ucz = u1 if yon > 0 else -u0
            Y.append(Yuz(zz, m2, ec, k2.tf, Fy2, w, [(yon * v[0], v[1] / 2) for v in eng if min(v[2], v[3]) > 0 and v[2] + v[3] + k2.tw >= min(1.33 * w, 0.75 * k2.b)], k2.tw, Fy2,
                         uc=ucz if 0 < ucz - zz[0] < 8 * m2 else None, destek=destek, e_min=min(ec, ep)))
            Y[0].e_min = min(ec, ep)
        if min(v.m for v in Y) <= 0:
            raise _Atla("cıvata gövdeye çok yakın")
        ince = any(v.t <= d / 1.9 * math.sqrt(Fub / v.fy) for v in Y)
        S = siralar(Y, Ft2, ew, 0.9, 0.9, kolu, ince)
        F = [v[0] for v in S]
        MR, T = float(np.dot(F, kolu)), sum(F)
        if MR <= 0:
            raise _Atla("dayanım bulunamadı")
        Mc = Mt + np.maximum(Nt + eN, 0) * abs(zc) - np.maximum(-Nt - eN, 0) * abs(zc)   # basinc merkezine gore
        Mc = np.maximum(Mc, 0)
        r = Mc / MR / azal
        # hangi parca: en cok pay alan siranin nedeni
        g = max(range(len(S)), key=lambda v: S[v][0] * kolu[v])
        yer, mod = ("Alın levhası", "Kolon başlığı")[S[g][1]], S[g][2]
        ad = "Cıvata çekmesi" if mod == 3 else ("Kiriş gövdesi çekmede" if S[g][1] == 0 else "Kolon gövdesi çekmede") if mod == 4 else f"{yer} {NEDEN[mod]}"
        b_ = int(r.argmax())
        if ag is None or r[b_] > ag["formul"]:
            ag = {"tur": "alin", "formul": float(r[b_]), "yuk": s.birlesim[b_][0], "yon": yon, "tp": tp, "fyp": Fyp, "lv": (float(P0[1]), float(P0[2]), float(P1[1]), float(P1[2])), "zs": list(zs), "w": w, "d": d,
                  "Ft": 0.75 * Fnt * Ab * float(azal[b_]), "bas": [(v[0], v[1], v[2], kp(v[4])) for v in B], "gov": list(G), "sw": sw, "M": float(Mt[b_]), "N": float(Nt[b_] + eN[b_]),
                  "kolon": kol and {"tf": k2.tf, "b": k2.b, "tw": k2.tw, "r": e2.r, "fy": Fy2, "eng": kol[2], "uc": kol[3]}}
        en.append((float(r[b_]), ad, b_, float(Mt[b_]), MR))
        zort = MR / T
        Fc = np.maximum(Mc / zort - (Nt + eN), 0)            # basinc basligindaki kuvvet
        Fk = 0.9 * _plastik(bas, gv, e, Fc_) / (bas[0][0] - zc)   # EN 1993-1-8 Denk. 6.21; guseli uc butun kesitiyle, aradaki baslik sayilmadan
        en.append((float((Fc / Fk).max()), "Kiriş basınç başlığı", int(Fc.argmax()), float(Mt[int(Fc.argmax())]), Fk * zort))
        if kol:
            ab = max(bas[-1][4])
            lb = tc + 2 * ab + 2 * tp
            kk = k2.tf + e2.r
            uz = (u1 if yon < 0 else -u0) + zc               # basinc noktasinin kolon ucuna uzakligi
            Rw = min(Fy2 * k2.tw * ((5 if uz > k2.h else 2.5) * kk + lb),
                     0.75 * (0.8 if uz >= k2.h / 2 else 0.4) * k2.tw**2 * (1 + 3 * lb / k2.h * (k2.tw / k2.tf) ** 1.5) * math.sqrt(E * Fy2 * k2.tf / k2.tw))
            ber = [v for v in eng if abs(yon * v[0] - zc) < tc / 2 + v[1] / 2 + 25]
            if ber:
                Rw += max(0.9 * v[4] * v[1] * (v[2] + v[3]) for v in ber)
            en.append((float((Fc / Rw).max()), "Kolon gövdesi basınçta" + ("" if ber else " (berkitme yok)"), int(Fc.argmax()), float(Mt[int(Fc.argmax())]), Rw * zort))
            pn = pn or (i2, 1 if n @ M.cubuklar[i2].yerel > 0 else -1, float(o[2]), {}, Nt, eN)
            pn[3][yon] = (np.maximum(-yon * My, 0) / zort, eM / zort)
        # cekme basliginin kaynagi (kaynak olcusu dikis ayagi sayildi)
        zt, tt, bt, Ft_, ka, _ = bas[0]
        if max(ka) > 0:
            Fg = np.minimum(Mt / (zt - zc) + np.maximum(Nt + eN, 0) / 2, 0.9 * bt * tt * Ft_)
            lk = ka[0] * max(bt - 2 * ka[0], 0) + ka[1] * max(bt - e.k.tw - 2 * ka[1], 0) if min(ka) > 0 else max(ka) * max(bt - 2 * max(ka), 0)
            Rk = 0.75 * 0.6 * _FU.get(celik.akma(c.malzeme, 10), 360.0) * 1.5 * 0.7071 * lk
            en.append((float((Fg / Rk).max()), "Kiriş başlığı kaynağı", int(Fg.argmax()), float(Mt[int(Fg.argmax())]), Rk * (zt - zc)))
        else:
            notlar.append("Kiriş başlığı ile levha arasındaki kaynağın ölçüsü modelde yazmıyor; kaynağa bakılmadı.")
    if destek:
        notlar.append("Kolon başlığının arkasındaki levha hesaba katıldı.")
    oran, neden, b_, M_, Md = max(en)
    kp_ = h.parts[lev[0]]["p"]
    if Md == 0:
        M_ = float(np.abs(My[b_]) + eM[b_])
        Md = min(v[4] for v in en if v[4] > 0)
    Fy = celik.akma(c.malzeme, e.k.tf) or 235.0              # TBDY Denk. 9B.1 ve Tablo 9.2
    Mp = min((Fy + _FU.get(celik.akma(c.malzeme, 10), 360.0)) / (2 * Fy), 1.2) * (1.4 if Fy <= 235 else 1.3 if Fy <= 275 else 1.25) * Fy * e.k.Wply
    sur = ()
    if kol:
        dis = [max(B, key=lambda v: v[0]), min(B, key=lambda v: v[0])]
        yakin = [[v for v in kol[2] if abs(v[0] - q[0]) < q[1] / 2 + v[1] / 2 + 25] for q in dis]
        ber = [max((v[1] for v in L_ if min(v[2], v[3]) > 0), default=-1.0 if L_ else 0.0) for L_ in yakin]
        sur = (kol[1].k.tf, max(q[2] for q in dis), max(q[1] for q in dis), Fy, celik.akma(kol[0].malzeme, kol[1].k.tf) or 235.0, min(ber))
    return Birlesim(i, k, i2, f"{kp_.split('*')[0]}", f"{nb}M{d:.0f}", oran, neden, s.birlesim[b_][0], M_ / 1e6, Md / 1e6, float(V[b_]) / 1e3, float(Nt[b_]) / 1e3, Mp / 1e6, list(dict.fromkeys(notlar)), tuple(o), sur, ag), pn


def _plastik(bas, gv, e, Fy):
    """Uctaki kesitin plastik momenti: en dis iki baslik ve aralarindaki govde. Gusesizse profilin kendisi."""
    (z1, t1, b1, F1, *_, p1), (z2, t2, b2, F2, *_, p2) = bas[0], bas[-1]
    if p1 is None and p2 is None:
        return Fy * e.k.Wply
    a1, a2 = b1 * t1 * F1, b2 * t2 * F2
    u, v = z2 + t2 / 2, z1 - t1 / 2
    tw = min(g[2] for g in gv if g[1] > u and g[0] < v)
    F = min(F1, F2)
    x = min(max((v + u) / 2 + (a1 - a2) / (2 * tw * F), u), v)   # tarafsiz eksen
    return a1 * abs(z1 - x) + a2 * abs(x - z2) + tw * F * ((v - x) ** 2 + (x - u) ** 2) / 2


def _panel(M, h, s, panel):
    """Kolon govdesinin kayma bolgesi, Denk. 13.29a/b; kolon kesme kuvveti ancak kolonun ust ucunda dusulur. Iki yandan gelen momentler: dusey yukte farklari, depremde toplamlari."""
    for i2, L in panel.items():
        c = M.cubuklar[i2]
        k, Fy = celik.enkesit(h.secs[c.profil])[0].k, celik.akma(c.malzeme, 10)
        El = [q for q, m in enumerate(s.C.meta) if m[0] == i2]
        P = np.max([np.abs(s.f[q, 0]) + (0 if s.deprem is None else np.stack([s.deprem_f(e_)[q, 0] if e_ else 0.0 for _, _, e_ in s.birlesim])) for q in El], 0)
        Rn = 0.9 * 0.6 * Fy * k.h * k.tw * np.clip(1.4 - P / (Fy * k.A), 0.1, 1.0)
        for x, _, kot, *_ in L:
            top = np.zeros(len(s.birlesim))
            dep = np.zeros(len(s.birlesim))
            for _, y2, k2, Y2, Nt, eN in L:
                if abs(k2 - kot) > 300:
                    continue
                # yuz * isaret: ayni yonde donduren momentler toplanir. Kolon burada bitiyorsa ust baslik kuvveti: M/z + N/2 (denge)
                st = sum((q * v[0] for q, v in Y2.items()), np.zeros(len(top)))
                ucta = max(c.a[2], c.b[2]) - kot < 600
                top += y2 * (st + (Nt / 2 if ucta else 0))
                dep += max((v[1] for v in Y2.values()), key=lambda v: v.max()) + (eN / 2 if ucta else 0)
            V = np.abs(top) + dep
            b = int((V / Rn).argmax())
            if V[b] / Rn[b] > x.oran:
                x.oran, x.neden, x.yuk = float(V[b] / Rn[b]), "Kolon gövdesi kaymada", s.birlesim[b][0]
