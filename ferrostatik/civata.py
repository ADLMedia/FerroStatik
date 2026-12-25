"""Mafsalli cubuk uclarindaki civatalar: kesme, delik ezilmesi ve cekme (CYTHYE 13.3); delikli cubukta net kesit (7.2.2). N, mm.

Moment aktaran alin levhalari, levhalarin kendisi, kaynaklar ve kaldirma (prying) etkisi kapsam disidir.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .codes import celik
from .tahkik import SIRA, Boylar

FUB = {"4.6": 400.0, "4.8": 400.0, "5.6": 500.0, "5.8": 500.0, "6.8": 600.0, "8.8": 800.0, "10.9": 1000.0}   # Tablo 2.4
YUKSEK = ("8.8", "10.9")
_FU = {235.0: 360.0, 215.0: 360.0, 275.0: 430.0, 255.0: 410.0, 355.0: 510.0, 335.0: 470.0}                    # Tablo 2.1A
UCTA = 700.0                                                 # civata grubu cubuk ucuna en cok bu kadar uzak
RY = 1.4                                                     # TBDY Tablo 9.2'deki en buyuk deger (ust sinirda guvenli taraf)


@dataclass
class Civata:
    cubuk: str
    uc: int
    adet: int
    cap: float
    oran: float
    neden: str
    birlesim: str
    N: float                     # kN, cekme +
    V: float                     # kN
    dayanim: float               # bir civatanin tasarim kesme/ezilme dayanimi kN
    yer: tuple


def _parca(h, i, c, d, pos, v):
    """Civatanin gectigi parca: (kalinlik, Fu, kenara net uzaklik ya da None, d boyunca yeri). v: kuvvet dogrultusu."""
    r = h.parts[i]
    Fy = celik.akma(r["m"], 10)
    Fu = _FU.get(Fy, 360.0) if Fy else None
    if c is not None:                                        # profil: govdesinden ya da basligindan
        e = celik.enkesit(h.secs[c.profil])[0]
        if not e:
            return None
        t = e.k.tf if abs(d @ c.yerel) > 0.7 else e.k.tw
        s = [(p - c.a) @ c.yon for p in pos]
        l = min(min(s), c.L - max(s)) if abs(v @ c.yon) > 0.7 else None
        return t, Fu, l if l is not None and l > 0 else None, float((c.a - pos[0]) @ d)
    K = np.array([q for f in r["f"] for l in f for q in l], float)
    if not len(K):
        return None
    z = K @ d
    t = float(np.ptp(z))
    y = np.cross(d, v)
    P = np.c_[K @ v, K @ y]
    l = []
    from .model.guse import _dilim, _kabuk
    H = _kabuk(P[:, ::-1])                                   # (y, v): y'deki en alt ve en ust v
    if len(H) > 2:
        for p in pos:
            a, b = _dilim(H, float(p @ y))
            if b > a:
                l.append(min(float(p @ v) - a, b - float(p @ v)))
    l = min(l) if l else None
    return t, Fu, l if l and l > 0 else None, float((z.min() + z.max()) / 2 - pos[0] @ d)


def net_kesit(e, Fu, d0, pos, eksen, d, basliktan):
    """Delikli cubuk ucunun tasarim kopma dayanimi, Denk. 7.3: 0.75 Fu U An. pos: delikler, eksen: cubuk, d: civata dogrultusu."""
    k, y = e.k, np.cross(eksen, d)
    s, g = np.array([[p @ eksen, p @ y] for p in pos]).T
    sira = max(int((np.abs(s - v) < 1.5 * d0).sum()) for v in s)   # kirilma cizgisindeki delikler; sasirtmali olanlar da ayni cizgide sayilir
    t = k.tf if basliktan else k.tw
    An = k.A - sira * (d0 + 2) * t                            # Denk. 5.3, de = dh + 2
    boy, kuvvet = float(np.ptp(s)), max(int((np.abs(g - v) < 5).sum()) for v in g)   # kuvvet dogrultusunda bir siradaki civata
    if e.tip == "L":
        kol, x = (k.b, k.h - k.Iy / e.Wey) if basliktan else (k.h, k.b - k.Iz / e.Wez)
        U = max(kol * t / k.A, 0.8 if kuvvet >= 4 else 0.6 if kuvvet >= 2 else 0.0)   # Tablo 7.1, 8
    elif basliktan:                                           # tek basliktan bagli: yalniz o basligin alani
        x, U = k.h / 2, k.b * k.tf / k.A
    else:
        x = k.b / 4 if e.tip == "I" else k.b - k.Iz / e.Wez
        U = max((k.h - 2 * k.tf) * k.tw / k.A, 0.7 if e.tip == "I" and kuvvet >= 4 else 0.0)   # Tablo 7.1, 7
    if boy > 0:
        U = max(U, 1 - x / boy)                               # Tablo 7.1, 2
    return 0.75 * Fu * min(U, 1.0) * max(An, 0.0)


def _gruplar(M, h):
    """{(cubuk, uc): [(civata, diger cubuk)]} - tasinan cubugun ucundaki gruplar; (sayilan, moment aktaran)."""
    def sahip(i):
        if i in M.cubuklar:
            return i
        m = h.parts[i]["main"] if i in h.parts else None
        return m if m in M.cubuklar else None
    out, rijit = defaultdict(list), set()
    for b in h.bolts:
        if not b["real"] or not b["pos"]:
            continue
        S = {sahip(i) for i in b["parts"]} - {None}
        if len(S) != 2 or S & M.bagsiz:
            continue
        o = np.mean(np.array(b["pos"], float), 0)
        aday = []
        for i in S:
            c = M.cubuklar[i]
            s = float((o - c.a) @ c.yon)
            k = 0 if s < UCTA and s < c.L / 2 else 1 if s > c.L - UCTA else None
            if k is not None and np.linalg.norm(o - c.a - s * c.yon) < 400:
                aday.append((SIRA.get(c.tur, 0), i, k))
        if not aday:
            continue
        _, i, k = min(aday)
        c = M.cubuklar[i]
        if c.uc[k] == "rijit":
            rijit.add((i, k))
        elif c.uc[k] == "mafsal":
            out[i, k].append((b, next(iter(S - {i}))))
    return out, rijit


def civatalar(M, h, s, sinif, dis_disarida=False):
    """([Civata], {"rijit": n, "ince": n}). sinif: butun civatalar icin '8.8' gibi; bos ise kontrol yok."""
    G, rijit = _gruplar(M, h)
    say = {"rijit": len(rijit), "bakilmayan": 0}
    if sinif not in FUB:
        return [], say
    Fub = FUB[sinif]
    Fnt, Fnv = 0.75 * Fub, (0.563 if dis_disarida and sinif in YUKSEK else 0.45) * Fub   # Denk. 13.7, 13.8; normal civatada dis hep kesme duzleminde sayilir
    C, capraz = s.C, Boylar(M, h).capraz
    son = {}
    for q, (i, a, b) in enumerate(C.meta):
        v = son.setdefault(i, [q, q])
        v[1] = q
    dep = np.array([bool(e) for _, _, e in s.birlesim])
    E = np.stack([s.deprem_f(e, True) if e else np.zeros(s.f.shape[:2]) for _, _, e in s.birlesim], -1)
    out = []
    for (i, k), L in G.items():
        c = M.cubuklar[i]
        e = celik.enkesit(h.secs[c.profil])[0]
        if not e or i not in son or len({round(b["d"]) for b, _ in L}) > 1:
            say["bakilmayan"] += 1
            continue
        d = np.array(L[0][0]["dir"], float)
        d /= np.linalg.norm(d)
        if any(abs(np.array(b["dir"], float) @ d) < 0.95 for b, _ in L):
            say["bakilmayan"] += 1
            continue
        pos = [np.array(p, float) for b, _ in L for p in b["pos"]]
        n, cap = len(pos), float(L[0][0]["d"])
        q, u = son[i][k], 6 * k
        sg = 1 if k == 0 else -1
        f, en = s.f[q, u:u + 3], E[q, u:u + 3]
        Nt = -sg * f[0]                                      # + cekme
        N = np.abs(f[0]) + en[0]
        if i in capraz:                                      # 9.7.5: caprazin olasi kapasitesinden buyuk olmasi gerekmez
            N = np.minimum(N, np.maximum(RY * celik.akma(c.malzeme, e.k.tw) * e.k.A if celik.akma(c.malzeme, e.k.tw) else np.inf, np.abs(f[0])))
        Vy, Vz = np.abs(f[1]) + en[1], np.abs(f[2]) + en[2]
        alin = abs(d @ c.yon) > 0.9
        o = np.mean(pos, 0)
        if alin:                                             # kisa alin levhasi: kesme V, cekme N
            Rb, T, v, nsp = np.hypot(Vy, Vz) / n, np.maximum(Nt + en[0], 0) / n, c.yerel, 1
        else:
            z_ = abs(d @ c.yerel) < 0.7                      # civata duzleminde kalan kesme: Vz (govde) ya da Vy (baslik)
            V, Vd = (Vz, Vy) if z_ else (Vy, Vz)
            y = np.cross(d, c.yon)
            r = np.array([[(p - o) @ c.yon, (p - o) @ y] for p in pos])
            J = max(float((r**2).sum()), 1e-9)
            w = h.parts[L[0][1]]                             # tasiyan cubugun yuzune uzaklik: dismerkezlik
            ex = float(np.linalg.norm(np.maximum(np.maximum(np.array(w["min"]) - o, o - np.array(w["max"])), 0)))
            Mo = V * ex if n > 1 and J > 1 else 0 * V
            Rb = np.max([np.hypot(N / n + Mo * abs(b) / J, V / n + Mo * abs(a) / J) for a, b in r], 0)
            T, v = Vd / n, c.yon - (c.yon @ d) * d
            v = v / np.linalg.norm(v)
            nsp = None
        P = defaultdict(list)                                # taraf -> parcalar
        dizi = []
        for j in dict.fromkeys(L[0][0]["parts"]):
            if j not in h.parts:
                continue
            m = j if j in M.cubuklar else h.parts[j]["main"]
            w = _parca(h, j, M.cubuklar.get(j), d, [np.array(p, float) for p in L[0][0]["pos"]], v)
            if w and w[1]:
                P[m].append(w)
                dizi.append((w[3], m))
        if len(P) < 2:
            say["bakilmayan"] += 1
            continue
        if nsp is None:
            t_ = [m for _, m in sorted(dizi)]
            nsp = 2 if len(t_) == 3 and t_[0] == t_[2] != t_[1] else 1
        d0 = cap + (2 if cap <= 22 else 3)
        ara = [abs((a - b) @ v) for x, a in enumerate(pos) for b in pos[:x] if np.linalg.norm((a - b) - ((a - b) @ v) * v) < 5]
        ez = np.inf
        for W in P.values():                                 # her iki tarafta ezilme, Denk. 13.14
            r_ = 0.0
            for t, Fu, l, _ in W:
                lc = [x for x in ((l - d0 / 2) if l else None, (min(ara) - d0) if ara else None) if x is not None]
                r_ += min(2.4 * cap * t * Fu, 1.2 * max(min(lc), 0.0) * t * Fu if lc else np.inf)
            ez = min(ez, r_)
        Ab = math.pi * cap**2 / 4
        kal = sum(w[0] for W in P.values() for w in W)
        az = 1 - 0.01 * max(kal - 5 * cap, 0) / 2 if sinif not in YUKSEK else 1.0   # Tablo 13.7 c
        ks, cz = 0.75 * Fnv * az * nsp * Ab, 0.75 * max(ez, 1e-3)
        frv = Rb / (nsp * Ab)
        Ft = np.clip(1.3 * Fnt - Fnt / (0.75 * Fnv) * frv, 0.3 * Fnt, Fnt)   # 13.3.10; kesme sinirinda 0.3 Fnt
        net, Fu = np.inf, _FU.get(celik.akma(c.malzeme, 10))
        if not alin and e.tip in ("I", "U", "L") and Fu and i in L[0][0]["parts"]:
            net = max(net_kesit(e, Fu, d0, pos, c.yon, d, abs(d @ c.yerel) > 0.7), 1e-3)
        Nk = np.maximum(Nt + en[0], 0)
        if i in capraz:
            Nk = np.minimum(Nk, N)
        R = np.stack([Rb / ks, Rb / cz, T / (0.75 * Ft * Ab), Nk / net])
        R[2] = np.where(T < 100, 0, R[2])
        t, b = np.unravel_index(int(R.argmax()), R.shape)
        out.append(Civata(i, k, n, cap, float(R[t, b]), ("Cıvata kesmesi", "Delik ezilmesi", "Cıvata çekmesi", "Delikli kesitte kopma")[t], s.birlesim[b][0] + (" (E×D)" if dep[b] and s.deprem else ""),
                          float(np.sign(Nt[b]) or 1) * float(N[b]) / 1e3, float(np.hypot(Vy[b], Vz[b])) / 1e3, (net / n if t == 3 else min(ks, cz)) / 1e3, tuple(o)))
    out.sort(key=lambda x: -x.oran)
    return out, say
