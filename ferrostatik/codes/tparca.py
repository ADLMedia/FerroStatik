"""Alin levhali civatali birlesimin cekme bolgesi: esdeger T parcasi yontemi (TS EN 1993-1-8, 6.2.4 - 6.2.7; tablolar SCI P398'den). N, mm.

Dayanim katsayilari disaridan verilir: burada yalniz karakteristik kural vardir.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


def alfa(m, m2, e):
    """Sekil 6.11'deki alfa (P398 Ek G'deki kapali ifadelerin ters cozumu)."""
    a1, a2 = m / (m + e), max(m2, 0.0) / (m + e)

    def l1(a):
        s = 1.25 / (a - 2.75)
        k = a * s / 2
        return s if a2 >= k else s + (1 - s) * ((k - a2) / k) ** (0.185 * a**1.785)
    lo, hi = 4.0 + 1e-9, 8.0                                  # l1, alfa ile azalir
    if l1(hi) >= a1:
        return hi
    for _ in range(50):
        o = (lo + hi) / 2
        lo, hi = (o, hi) if l1(o) >= a1 else (lo, o)
    return lo


def t_parca(l1, l2, m, n, t, fy, Ft, ew=0.0, fi=1.0, destek=0.0):
    """(dayanim, mod). Ft: civatalarin toplam dayanimi; destek: arkadaki levhanin t^2 fy degeri (P398 adim 6E, yalniz mod 1)."""
    M1, M2 = 0.25 * l1 * t * t * fy * fi, 0.25 * l2 * t * t * fy * fi
    F = (((8 * n - 2 * ew) * M1 + 4 * n * 0.25 * l1 * destek * fi) / (2 * m * n - ew * (m + n)), (2 * M2 + n * Ft) / (m + n), Ft)
    k = min(range(3), key=lambda q: F[q])
    return F[k], k + 1


@dataclass
class Yuz:
    """Birlesimin bir yuzu (alin levhasi ya da kolon basligi). z: sira konumlari, buyukten kucuge (cekme ucundan baslar)."""
    z: list
    m: float
    e: float
    t: float
    fy: float
    w: float                                                 # civata araligi
    engel: list = field(default_factory=list)                # [(z, yari kalinlik + kaynak payi)]: basliklar, berkitmeler
    govde: float = 0.0                                       # govde kalinligi
    fyg: float = 0.0
    uc: float | None = None                                  # serbest kenarin z'si (cekme tarafinda)
    dis: tuple | None = None                                 # govdesiz uzanti: (mx, ex, levha genisligi); yalniz en dis engelin otesindeki siralar
    dis_n: int = 0                                           # kac sira govdesiz uzantida
    destek: float = 0.0
    e_min: float | None = None                               # karsi yuzle birlikte en kucuk kenar uzakligi

    def _komsu(self, r):
        """Siranin ustundeki ve altindaki engele net uzaklik; arada baska sira varsa None."""
        z, ust, alt = self.z[r], None, None
        for b, pay in self.engel:
            if b > z and (r == 0 or self.z[r - 1] >= b):
                ust = min(ust if ust is not None else 1e9, b - z - pay)
            if b < z and (r == len(self.z) - 1 or self.z[r + 1] <= b):
                alt = min(alt if alt is not None else 1e9, z - b - pay)
        return ust, alt

    def _n(self):
        return min(self.e if self.e_min is None else self.e_min, 1.25 * self.m)

    def tek(self, r, Ft, ew, fi, fig):
        """r. sira tek basina: (dayanim, neden)."""
        if r < self.dis_n:
            mx, ex, b = self.dis
            cp = min(2 * math.pi * mx, math.pi * mx + self.w, math.pi * mx + 2 * self.e)
            nc = min(4 * mx + 1.25 * ex, self.e + 2 * mx + 0.625 * ex, b / 2, self.w / 2 + 2 * mx + 0.625 * ex)
            F, k = t_parca(min(cp, nc), nc, mx, min(ex, 1.25 * mx), self.t, self.fy, Ft, ew, fi)
            return F, k
        m, e = self.m, self.e
        cp, nc = 2 * math.pi * m, 4 * m + 1.25 * e
        k_ = [q for q in self._komsu(r) if q is not None]
        if k_:
            nc = alfa(m, min(k_), e) * m
        if r == self.dis_n and self.uc is not None:          # serbest kenara yakin ilk sira
            ex = self.uc - self.z[r]
            cp = min(cp, math.pi * m + 2 * ex)
            nc = min(nc, nc - (2 * m + 0.625 * e) + ex, 2 * m + 0.625 * e + ex)
        F, k = t_parca(min(cp, nc), nc, m, self._n(), self.t, self.fy, Ft, ew, fi, self.destek)
        G = min(cp, nc) * self.govde * self.fyg * fig if not k_ or min(k_) > 0.87 * self.w else math.inf   # yaninda berkitme varsa govde cekmesi belirlemez
        return (G, 4) if G < F else (F, k)

    def grup(self, a, b, Ft, ew, fi, fig):
        """a..b siralari birlikte; aralarinda engel varsa None. Ft: gruptaki butun civatalar."""
        if a < self.dis_n or any(self.z[b] < q < self.z[a] for q, _ in self.engel):
            return None
        m, e, cp, nc = self.m, self.e, 0.0, 0.0
        for r in range(a, b + 1):
            if a < r < b:
                p = (self.z[r - 1] - self.z[r + 1]) / 2
                cp, nc = cp + 2 * p, nc + p
                continue
            p = self.z[a] - self.z[a + 1] if r == a else self.z[b - 1] - self.z[b]
            c_, n_ = math.pi * m + p, 2 * m + 0.625 * e + p / 2
            d = self._komsu(r)[0 if r == a else 1]
            if d is not None:
                n_ = alfa(m, d, e) * m - (2 * m + 0.625 * e) + p / 2
            if r == a == self.dis_n and self.uc is not None:
                ex = self.uc - self.z[r]
                c_, n_ = min(c_, 2 * ex + p), min(n_, ex + p / 2)
            cp, nc = cp + c_, nc + n_
        F, k = t_parca(min(cp, nc), nc, m, self._n(), self.t, self.fy, Ft, ew, fi, self.destek)
        G = min(cp, nc) * self.govde * self.fyg * fig if self.govde else math.inf
        return (G, 4) if G < F else (F, k)


def siralar(yuzler, Ft2, ew=0.0, fi=1.0, fig=1.0, kol=None, sunek=True):
    """Civata siralarinin dayanimi, cekme ucundan baslayarak: [(F, yuz no, mod)]. Ft2: bir siradaki civatalarin toplami.
    kol: basinc merkezine uzakliklar; sunek degilse siralar uzaklikla orantili sinirlanir (P398 adim 1C)."""
    out = []
    for r in range(len(yuzler[0].z)):
        en = min((*y.tek(r, Ft2, ew, fi, fig)[::1], q) for q, y in enumerate(yuzler))
        F, mod, q_ = en
        for q, y in enumerate(yuzler):
            for a in range(r):
                g = y.grup(a, r, Ft2 * (r - a + 1), ew, fi, fig)
                if g:
                    k = max(g[0] - sum(v[0] for v in out[a:r]), 0.0)
                    if k < F:
                        F, mod, q_ = k, g[1], q
        if kol and not sunek:
            for j, v in enumerate(out):
                if v[0] > 1.9 * Ft2 / 2:
                    F = min(F, v[0] * max(kol[r], 0.0) / kol[j])
        out.append((F, q_, mod))
    return out
