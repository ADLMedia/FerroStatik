"""Dusey sehim kontrolu, CYTHYE 15.1 ve 15.2. Sehim, mesnetleri birlestiren dogruya gore olculur."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .analiz import sekil
from .tahkik import KISA, SIRA, Boylar

# (ad, yuk durumlari, sinir): hareketli 1/360 kat, 1/240 cati; toplam 1/300; konsol 1/150
KONTROL = (("Q", {"Q": 1.0}, 360), ("S", {"S": 1.0}, 240), ("Qr", {"Qr": 1.0}, 240), ("G + Q", {"G": 1.0, "Q": 1.0}, 300), ("G + 0.5S", {"G": 1.0, "S": 0.5}, 300), ("G + Qr", {"G": 1.0, "Qr": 1.0}, 300))
KONSOL = 150
YATAY = ("kiris", "makas", "asik")


@dataclass
class Sehim:
    oran: float
    birlesim: str
    mm: float
    L: float
    sinir: int
    konsol: bool = False


def _tutulu(M, B, c, n, zincir):
    g = B.bul(n)
    if g in B.mesnet:
        return True
    z, uc = M.dugumler[n][2], n in (c.dugum[0][1], c.dugum[-1][1])
    for i, m in B.uye[g]:
        d = M.cubuklar[i]
        if i in zincir or len(d.dugum) < 2:
            continue
        if abs(d.yon[2]) > 0.5:                              # kolon ya da payanda: yalniz asagi iniyorsa tasir
            if min(d.a[2], d.b[2]) < z - 300 and d.L > KISA:
                return True
        elif abs(_plan(d) @ _plan(c)) < 0.98:
            a, b = SIRA.get(d.tur, 0), SIRA.get(c.tur, 0)
            if a > b or a == b and uc and m not in (d.dugum[0][1], d.dugum[-1][1]):
                return True
    return False


def _plan(c):
    v = np.array([c.yon[0], c.yon[1], 0.0])
    return v / max(np.linalg.norm(v), 1e-9)


def _zincir(M, B, c0):
    """Mesnetsiz bir noktada uc uca eklenen ayni dogrultudaki cubuklar (mahyada birlesen iki makas dahil)."""
    L, yon = {c0.id}, _plan(c0)
    for bas in (0, -1):
        c, k = c0, bas
        while True:
            n = c.dugum[k][1]
            if _tutulu(M, B, c, n, L):
                break
            isaret = (M.dugumler[n] - M.dugumler[c.dugum[-1 if k == 0 else 0][1]]) @ yon
            s = None
            for i, m in B.uye[B.bul(n)]:
                d = M.cubuklar[i]
                if i in L or d.tur not in YATAY or len(d.dugum) < 2 or abs(_plan(d) @ yon) < 0.98 or m not in (d.dugum[0][1], d.dugum[-1][1]):
                    continue
                u = -1 if m == d.dugum[0][1] else 0
                if ((M.dugumler[d.dugum[u][1]] - M.dugumler[m]) @ yon) * isaret > 0:
                    s = (d, u)
                    break
            if not s:
                break
            c, k = s
            L.add(c.id)
    return L


def sehimler(M, h, s):
    """{cubuk: Sehim} - her cubuk icin en elverissiz aciklik."""
    B, C = Boylar(M, h), s.C
    dz = {a: sekil(s, u, s.Y.W.get(a))[:, :, 2] for a, u in s.durum_u.items() if a in ("G", "Q", "S", "Qr")}
    if not dz:
        return {}
    x = np.linspace(0, 1, next(iter(dz.values())).shape[1])
    el = {}
    for q, (i, _, _) in enumerate(C.meta):
        el.setdefault(i, []).append(q)
    komp = getattr(s, "kompozit", {})
    out, bakilan = {}, set()
    for c in M.cubuklar.values():
        if c.id in bakilan or c.id not in el or c.tur not in YATAY or abs(c.yon[2]) > 0.7 or c.L < KISA:
            continue
        Z = _zincir(M, B, c)
        bakilan |= Z
        o, e = M.dugumler[c.dugum[0][1]], _plan(c)
        tut = sorted({round(float((M.dugumler[n] - o) @ e), 1) for i in Z for _, n in M.cubuklar[i].dugum if _tutulu(M, B, M.cubuklar[i], n, Z)})
        if not tut:
            continue
        P, D, kim = [], {a: [] for a in dz}, []
        for i in Z:
            for q in el.get(i, ()):
                p0, p1 = (float((C.X[C.el[q][u]] - o) @ e) for u in (0, 1))
                P.append(p0 + (p1 - p0) * x)
                kim += [i] * len(x)
                for a in dz:
                    D[a].append(dz[a][q])
        P = np.concatenate(P)
        D = {a: np.concatenate(v) for a, v in D.items()}
        sira = np.argsort(P, kind="stable")
        P, kim = P[sira], np.array(kim)[sira]
        D = {a: v[sira] for a, v in D.items()}
        yer = [P[0], *tut, P[-1]]
        for t, (p, q) in enumerate(zip(yer, yer[1:])):
            konsol = t in (0, len(yer) - 2)
            if q - p < KISA:
                continue
            m = (P >= p - 0.5) & (P <= q + 0.5)
            if m.sum() < 3:
                continue
            uye = set(kim[m])
            k = komp.get(next(iter(uye))) if len(uye) == 1 else None
            carp = dict.fromkeys(D, 1.0)
            if k and k.aktif:                                # iki ucu mafsalli kiris: sehim ataletle ters orantili
                i = next(iter(uye))
                Is = C.ks[M.cubuklar[i].profil].Iy
                carp["Q"] = Is / k.I
                w = -sum(s.Y.W["G"][j, 2] * C.L[j] for j in el[i]) / sum(C.L[j] for j in el[i])
                yas = 0.0 if k.dikme else min((k.yas * k.pay * 1e-3 + C.ks[M.cubuklar[i].profil].A * 7.7e-5) / max(w, 1e-9), 1.0)
                carp["G"] = yas + (1 - yas) * Is / k.I2
            for ad, kat, sinir in KONTROL:
                if any(a not in D for a in kat):
                    continue
                v = sum(b * carp[a] * D[a][m] for a, b in kat.items())
                pm = P[m]
                if konsol:
                    v = v - (v[-1] if t == 0 else v[0])
                    sinir = KONSOL
                else:
                    v = v - np.interp(pm, (p, q), (v[0], v[-1]))
                j = int(np.abs(v).argmax())
                et = [a for a in kat if a == "G" or np.ptp(D[a][m]) > 0.02 * np.ptp(D["G"][m] if "G" in D else D[a][m])]
                r = Sehim(float(abs(v[j]) / (q - p) * sinir), ad if len(et) == len(kat) else " + ".join(et), float(-v[j]), float(q - p), sinir, konsol)
                for i in uye:
                    if i not in out or out[i].oran < r.oran:
                        out[i] = r
    return out
