"""Bir asma kat en cok ne tasir: hareketli yuk adim adim artirilir, her cubugun siniri ilk astigi yuk bulunur."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np

from . import analiz as an
from .tahkik import tahkik

ADIM = (0, 250, 500, 750, 1000)                              # kg/m2


@dataclass
class Kapasite:
    q: int | None                                            # kg/m2; None: sinir bulunamadi
    ust: bool = False                                        # denenen en buyuk yukte de asan yok
    satir: list = field(default_factory=list)                # [(parca, profil, sifir yukte oran, sinir kg/m2 ya da None, sifir yukte asan adedi)]
    bastan: set = field(default_factory=set)                 # yuk sifirken de asan cubuklar


def sinirlar(X, Y):
    """X: yukler; Y: [{cubuk: oran}]. {cubuk: oranin 1'i ilk gectigi yuk}; hic gecmeyenler yok."""
    out = {}
    for i in Y[0]:
        v = [y[i] for y in Y]
        for (x0, a), (x1, b) in zip(zip(X, v), zip(X[1:], v[1:])):
            if a <= 1 < b:
                out[i] = x0 + (x1 - x0) * (1 - a) / (b - a)
                break
    return out


def bul(M, h, y, B, kat, boylar=None, hesap=None):
    """kat: doseme bolgesinin adi. Diger yukler oldugu gibi kalir. hesap(q): {cubuk: oran}, testte degistirilir."""
    def oranlar(q):
        z = copy.deepcopy(y)
        z["kat"][kat]["q"] = q * an.KG
        s = an.analiz(M, h, z, B=B)
        return {i: x.oran for i, x in tahkik(M, h, s, boylar).items() if x.oran is not None}
    hesap = hesap or oranlar
    X, Y = [], []
    for q in ADIM:
        X.append(q)
        Y.append(hesap(q))
        if q and max((v for i, v in Y[-1].items() if Y[0][i] <= 1), default=0) > 1.6:
            break                                            # sinir cok geride kaldi, devami gereksiz
    r = Kapasite(None, bastan={i for i, v in Y[0].items() if v > 1})
    S = sinirlar(X, Y)
    g = {}
    for i in Y[0]:
        c = M.cubuklar[i]
        g.setdefault((c.ad or "Adsız", c.profil), []).append(i)
    for (ad, p), L in g.items():
        s = min((S[i] for i in L if i in S), default=None)
        r.satir.append((ad, p, max(Y[0][i] for i in L), None if s is None else int(s // 10 * 10), sum(i in r.bastan for i in L)))
    r.satir.sort(key=lambda t: (t[3] is None, t[3] or 0, -t[2]))
    if not S:
        r.q, r.ust = X[-1], True
        return r
    q = int(min(S.values()) // 10 * 10)
    for _ in range(4):                                       # ara deger tahmindir; bulunan yukte yeniden analiz edilir
        v = hesap(q)
        en = max((o for i, o in v.items() if i not in r.bastan), default=0.0)
        if en <= 1:
            r.q = q
            return r
        q = max(int(min(q - 10, q / en) // 10 * 10), 0)
    return r
