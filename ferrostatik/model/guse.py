"""Kiris uclarindaki guseler (haunch): cubuga kaynakli govde levhasi + alt baslik levhasi. Rijitlige ve egilme dayanimina katilir."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

ENKISA = 200.0                                               # daha kisa levha guse degil berkitmedir


@dataclass
class Guse:
    x: np.ndarray        # cubuk boyunca konumlar
    d: np.ndarray        # profil basligindan guse basliginin dis yuzune derinlik
    yon: int             # -1: alt (yerel z eksi) tarafta, +1: ust
    tw: float
    b: float
    t: float
    malzeme: str

    def derinlik(self, s):
        return float(np.interp(s, self.x, self.d, left=0.0, right=0.0))


def _noktalar(c, r):
    y = np.cross(c.yerel, c.yon)
    p = np.array([q for f in r["f"] for h in f for q in h], float) - c.a
    return np.c_[p @ c.yon, p @ y, p @ c.yerel]


def _kabuk(p):
    """Duzlem noktalarinin disbukey kabugu, saat yonunun tersine."""
    p = sorted(set(map(tuple, np.round(p, 2))))
    if len(p) < 3:
        return np.array(p)
    out = []
    for dizi in (p, p[::-1]):
        k = []
        for q in dizi:
            while len(k) > 1 and (k[-1][0] - k[-2][0]) * (q[1] - k[-2][1]) - (k[-1][1] - k[-2][1]) * (q[0] - k[-2][0]) <= 0:
                k.pop()
            k.append(q)
        out += k[:-1]
    return np.array(out)


def _dilim(K, x):
    """Kabugun x'teki en alt ve en ust noktasi."""
    z = []
    for p, q in zip(K, np.roll(K, -1, 0)):
        if min(p[0], q[0]) - 1e-6 <= x <= max(p[0], q[0]) + 1e-6:
            z += [p[1], q[1]] if abs(p[0] - q[0]) < 1e-6 else [p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0])]
    return (min(z), max(z)) if z else (0.0, 0.0)


def guseler(M, h):
    """{cubuk: [Guse]}. Yalniz I profilli kiris ve makaslar."""
    aday = {i: set() for i, c in M.cubuklar.items() if c.tur in ("makas", "kiris") and h.secs[c.profil]["type"] == "I"}
    for i, r in h.parts.items():
        if r.get("main") in aday and i not in M.cubuklar:
            aday[r["main"]].add(i)
    for w in h.welds:
        for a, b in ((w["a"], w["b"]), (w["b"], w["a"])):
            if a in aday and b in h.parts and b not in M.cubuklar:
                aday[a].add(b)
    out = {}
    for i, L in aday.items():
        c, s = M.cubuklar[i], h.secs[M.cubuklar[i].profil]
        yh, b = s["HEIGHT"] / 2, s["WIDTH"]
        govde, baslik = [], []
        for j in sorted(L):
            if not h.parts[j].get("f"):
                continue
            p = _noktalar(c, h.parts[j])
            mn, mx = p.min(0), p.max(0)
            if mx[0] - mn[0] < ENKISA:
                continue
            K = _kabuk(p[:, [0, 2]])
            if len(K) < 3:
                continue
            if mx[1] - mn[1] <= 40 and abs(mx[1] + mn[1]) / 2 < 15:
                govde.append((mn, mx, K, mx[1] - mn[1], h.parts[j]["m"]))
            elif mx[1] - mn[1] >= 0.4 * b and abs(mx[1] + mn[1]) / 2 < 15:
                al = abs(sum(p_[0] * q_[1] - q_[0] * p_[1] for p_, q_ in zip(K, np.roll(K, -1, 0)))) / 2
                baslik.append((mn, mx, K, al / max(math.dist(p_, q_) for p_ in K for q_ in K), mx[1] - mn[1], h.parts[j]["m"]))
        for mn, mx, K, tw, mal in govde:
            for yon in (-1, 1):
                ic, dis = (mx[2], mn[2]) if yon < 0 else (mn[2], mx[2])
                if abs(ic * yon - yh) > 25 or dis * yon < yh + 40:   # profil basligina oturmali
                    continue
                for bn, bx, BK, t, gen, bmal in baslik:
                    ort = min(mx[0], bx[0]) - max(mn[0], bn[0])
                    if ort < 0.7 * (mx[0] - mn[0]) or t > 60:
                        continue
                    x = np.linspace(max(mn[0], bn[0]) + 1, min(mx[0], bx[0]) - 1, 13)
                    d = np.array([(_dilim(BK, q)[1] if yon > 0 else -_dilim(BK, q)[0]) - yh for q in x])
                    gv = np.array([(_dilim(K, q)[1] if yon > 0 else -_dilim(K, q)[0]) - yh for q in x])
                    if np.median(np.abs(d - t - gv)) > 15:   # baslik levhasi govdenin ucunda olmali
                        continue
                    d = np.maximum(d, 0)                     # cubuk ucuyla guse arasinda yalniz alin levhasi var: derinlik uca kadar surer
                    if x[0] < 60:
                        x, d = np.r_[-1e4, x], np.r_[d[0], d]
                    if c.L - x[-1] < 60:
                        x, d = np.r_[x, c.L + 1e4], np.r_[d, d[-1]]
                    out.setdefault(i, []).append(Guse(x, d, yon, float(tw), float(gen), float(t), min(mal, bmal)))
                    break
    return out


def kesit(k, g: Guse, s):
    """Profil + guse, s konumunda: (Iy, kucuk elastik mukavemet). Guse yoksa profilin kendisi."""
    d = g.derinlik(s)
    if d <= g.t:
        return k.Iy, k.Iy / (k.h / 2)
    hw = d - g.t
    A = np.array([k.A, hw * g.tw, g.b * g.t])                # z: profil merkezinden guse tarafina
    z = np.array([0.0, k.h / 2 + hw / 2, k.h / 2 + hw + g.t / 2])
    o = (A @ z) / A.sum()
    I = k.Iy + g.tw * hw**3 / 12 + g.b * g.t**3 / 12 + A @ (z - o) ** 2
    return float(I), float(I / max(k.h / 2 + d - o, k.h / 2 + o))


def plastik(k, g: Guse, s):
    """Profil + guse plastik mukavemeti (parcalar: profil basliklari, profil govdesi, guse govdesi, guse basligi)."""
    hw = g.derinlik(s) - g.t
    gv = max((k.A - 2 * k.b * k.tf) / (k.h - 2 * k.tf), 0.0)  # kose dolgulari govdeye yayilir
    P = [(-k.h / 2, -k.h / 2 + k.tf, k.b), (-k.h / 2 + k.tf, k.h / 2 - k.tf, gv), (k.h / 2 - k.tf, k.h / 2, k.b),
         (k.h / 2, k.h / 2 + hw, g.tw), (k.h / 2 + hw, k.h / 2 + hw + g.t, g.b)]
    yari, z0 = sum((b - a) * w for a, b, w in P) / 2, P[0][0]
    for a, b, w in P:
        if (b - a) * w >= yari:
            z0 = a + yari / w
            break
        yari -= (b - a) * w
    alan = lambda a, b, w: w * (b - a) * abs((a + b) / 2 - z0)
    return sum(alan(a, b, w) if z0 <= a or z0 >= b else alan(a, z0, w) + alan(z0, b, w) for a, b, w in P)


def eleman_ataleti(k, G, s, t):
    """[s, t] araligindaki elemanin esdeger ataleti: esneklikler toplanir (1/I ortalamasi)."""
    x = np.linspace(s, t, 21)
    x = (x[:-1] + x[1:]) / 2
    return 1 / float(np.mean([1 / max([k.Iy] + [kesit(k, g, q)[0] for g in G]) for q in x]))


def katsayi(e, G, s, Fy, akma):
    """s konumunda egilme dayaniminin yalin profile orani (>= 1). Kompakt guse (Tablo 5.1B) plastik, digeri elastik; narin levhali sayilmaz."""
    en = 1.0
    for g in G:
        d, f = g.derinlik(s), akma(g.malzeme, max(g.tw, g.t))
        if d <= g.t or not f or (d - g.t) / g.tw > 5.7 * math.sqrt(200000.0 / f) or g.b / 2 / g.t > 0.56 * math.sqrt(200000.0 / f):
            continue
        kok = math.sqrt(200000.0 / f)
        kompakt = g.b / 2 / g.t <= 0.38 * kok and (d - g.t) / g.tw <= 2.42 * kok   # govde tamamen basincta olsa da kompakt kalacak sinir
        en = max(en, (plastik(e.k, g, s) if kompakt else kesit(e.k, g, s)[1]) * min(f, Fy) / (e.k.Wply * Fy))
    return en
