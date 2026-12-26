"""Capraz ve boru uclarindaki levhalar (guse, bayrak): levha, kaynak ve cubuk ucu. CYTHYE 7.1.3, 13.2 ve 13.4. N, mm.

Yerel eksenler: x cubuk boyunca iceri dogru, y levha duzleminde ona dik. Kuvvet cubuk eksenindedir. Civatanin kendisi civata.py'de.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import product

import numpy as np

from .birlesim import _kaynak
from .civata import _FU, FUB, RY
from .codes import celik
from .model.kur import _levha_normal
from .tahkik import Boylar

T30 = math.tan(math.radians(30))
OLCUSUZ = "Kaynak ölçüsü modelde yazmıyor; bu uçlarda kaynağa bakılmadı."
TEK = "Tekla'da tek tarafa girilmiş kaynak tek taraflı sayıldı; imalatta iki taraflı ise kaynak oranı yarıya iner."
SINIFSIZ = "Cıvata sınıfı seçilmediği için boru uç levhasında yalnız levhanın akması ve kaynak kontrol edildi."
KARSI = "Boru uç levhasının cıvatalandığı karşı levha ve onun kaynağı hesaplanmadı."
K = 1.2                                                      # tek kenari tutulu, yana gidebilen levha
E = 200000.0


@dataclass
class Baglanti:
    cubuk: str
    uc: int
    levha: str
    tip: str
    oran: float
    neden: str
    yuk: str
    N: float                                                 # kN, cekme +
    dayanim: float                                           # kN
    notlar: list = field(default_factory=list)
    yer: tuple = ()
    ag: dict | None = None                                   # levha agi (ag.py) icin olculer ve kuvvet
    kenar: tuple = ()                                        # kaynaksiz degen kenar: (parca, simdiki kaynak orani, kaynaklanirsa)


YOK = "eksen doğrultusunda levha yok"


class _Atla(Exception):
    pass


def _icinde(P, L):
    """Noktalar cokgenin icinde mi?"""
    r = np.zeros(len(P), bool)
    for a, b in zip(L, np.roll(L, -1, 0)):
        k = (a[1] > P[:, 1]) != (b[1] > P[:, 1])
        if k.any():
            r[k] ^= P[k, 0] < a[0] + (P[k, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
    return r


def _yuzler(h, j):
    """Parcanin duz yuzleri: [(noktalar, normal, u, v, duzlemde noktalar)]."""
    if not hasattr(h, "_yuz"):
        h._yuz = {}
    if j not in h._yuz:
        L = h._yuz[j] = []
        for f in h.parts[j]["f"]:
            k = np.array(f[0], float)
            if len(k) < 3:
                continue
            q = k - k[0]
            m = np.cross(q, np.roll(q, -1, 0)).sum(0)
            b = float(np.linalg.norm(m))
            if b < 1:
                continue
            m /= b
            u = np.cross(m, (0, 0, 1.0) if abs(m[2]) < 0.9 else (1.0, 0, 0))
            u /= np.linalg.norm(u)
            v = np.cross(m, u)
            L.append((k, m, u, v, np.c_[k @ u, k @ v]))
    return h._yuz[j]


class Levha:
    def __init__(self, h, j, o, d, ref=None):
        r = h.parts[j]
        n = _levha_normal(r)
        if n is None or abs(n @ d) > 0.2:
            raise _Atla("levha çubuğa dik")
        if ref is not None and n @ ref < 0:                  # iki levhanin eksenleri ayni yone baksin
            n = -n
        self.id, self.r, self.n = j, r, n
        self.d, self.y, self.o = d, np.cross(n, d), o
        Z = np.array([q for f in r["f"] for l in f for q in l], float) @ n
        self.t, self.orta = float(np.ptp(Z)), float((Z.min() + Z.max()) / 2)
        F = []
        for f in r["f"]:
            q = np.array(f[0], float)
            if len(q) > 2 and np.ptp(q @ n) < 0.5:
                p = self.iki(q)
                F.append((abs(float((p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1)).sum())) / 2, p))
        if not F:
            raise _Atla("levha biçimi okunamadı")
        self.p = max(F, key=lambda q: q[0])[1]
        self.Fy = celik.akma(r["m"], self.t)
        if not self.Fy:
            raise _Atla("levha malzemesi tanınmıyor")
        self.Fu = _FU.get(celik.akma(r["m"], 10), 360.0)

    def iki(self, q):
        q = np.atleast_2d(q) - self.o
        return np.c_[q @ self.d, q @ self.y]

    def dilim(self, eksen, v, nokta):
        """Levhanin eksen (0: x, 1: y) = v dogrusunda, noktayi iceren araligi; nokta None ise butun araliklar."""
        z = []
        for a, b in zip(self.p, np.roll(self.p, -1, 0)):
            if (a[eksen] > v) != (b[eksen] > v):
                z.append(a[1 - eksen] + (b[1 - eksen] - a[1 - eksen]) * (v - a[eksen]) / (b[eksen] - a[eksen]))
        z.sort()
        if nokta is None:
            return list(zip(z[::2], z[1::2]))
        for a, b in zip(z[::2], z[1::2]):
            if a - 1 <= nokta <= b + 1:
                return a, b
        return None

    def temas(self, h, S, W=None, bosluk=4.0):
        """Mesnet parcalarina degen kenar noktalari: [(x, y, boy payi, (kaynak ayaklari))]."""
        kenar = W is not None
        out, W = [], _kaynak(h)[self.id] if W is None else W
        for a, b in zip(self.p, np.roll(self.p, -1, 0)):
            boy = float(np.linalg.norm(b - a))
            n = max(int(boy // 5), 1)
            q = a + (b - a) * ((np.arange(n) + 0.5) / n)[:, None]
            G = self.o + q[:, :1] * self.d + q[:, 1:] * self.y + (self.orta - self.o @ self.n) * self.n
            yon = (b - a) @ np.array([self.d, self.y]) / max(boy, 1e-9)
            for j in S:
                t = np.zeros(n, bool)
                for k, m, u, v, duz in _yuzler(h, j):
                    if abs(yon @ m) > 0.1:                   # yuze dik kenarin yalniz kosesi deger
                        continue
                    y = np.abs((G - k[0]) @ m) < bosluk
                    if y.any():
                        t |= y & _icinde(np.c_[G @ u, G @ v], duz)
                out += [(*z, boy / n, W[j]) for z in q[t]]
        return out if kenar else out or self._bindirme(h, S, W)

    def kaynaksiz(self, h, T, disi):
        """Baska parcaya degen (2 mm'den yakin) ama modelde kaynagi olmayan kenarlar: ([nokta], {parca adi})."""
        K = np.array([q for f in self.r["f"] for l in f for q in l], float)
        a, b = K.min(0) - 2, K.max(0) + 2
        W, out, ad = _kaynak(h)[self.id], [], set()
        c = np.array([q[:2] for q in T])
        for i in np.flatnonzero(((h._kutu[1] < b) & (h._kutu[2] > a)).all(1)):
            j = h._kutu[0][i]
            if j == self.id or j in W or j in disi:
                continue
            q = [z for z in self.temas(h, {j}, {j: T[0][3]}, 2.0) if np.linalg.norm(c - z[:2], axis=1).min() > 4]
            if sum(z[2] for z in q) >= 25:
                out += q
                ad.add(h.parts[j]["p"].split("*")[0] if h.parts[j]["p"].startswith("PL") else h.parts[j]["p"])
                c = np.r_[c, np.array([z[:2] for z in q])]
        return out, ad

    def _bindirme(self, h, S, W):
        """Levha mesnet cubugunun yuzune yatiyorsa kaynak, birinin otekinin yuzunde kalan kenarlaridir."""
        out = []
        for j in S:
            for k, *_ in _yuzler(h, j):
                z = k @ self.n
                if np.ptp(z) > 1 or abs(abs(z.mean() - self.orta) - self.t / 2) > 3:
                    continue
                q = self.iki(k)
                for A, B in ((q, self.p), (self.p, q)):
                    for a, b in zip(A, np.roll(A, -1, 0)):
                        boy = float(np.linalg.norm(b - a))
                        n = max(int(boy // 5), 1)
                        r = a + (b - a) * ((np.arange(n) + 0.5) / n)[:, None]
                        out += [(*v, boy / n, W[j]) for v in r[_icinde(r, B)]]
        return out


def _satirlar(P, dh):
    """(x en az, x en cok, y en az, y en cok, x satirlari, y sutunlari)."""
    grup = lambda v: [float(np.mean(g)) for g in np.split(np.sort(v), np.flatnonzero(np.diff(np.sort(v)) > dh / 2) + 1)]
    X, Y = grup(P[:, 0]), grup(P[:, 1])
    return X, Y


def blok(t, Fy, Fu, dh, X, Y, uc, kenar):
    """Blok kirilma, Denk. 13.19 (Ubs = 1). uc: delik dizisinin en gerisinden cekilen yondeki kenara uzaklik; kenar: iki yan kenara uzakliklar (None: yan yok)."""
    n, s = len(X), len(Y)
    g = max(Y) - min(Y)
    Agv, Anv = uc * t, max(uc - (n - 0.5) * dh, 0) * t
    R = []

    def ekle(k, ant):
        c = Fu * max(ant, 0) * t
        R.append(0.75 * min(0.6 * Fu * k * Anv + c, 0.6 * Fy * k * Agv + c))
    if s > 1:
        ekle(2, g - (s - 1) * dh)
    for e in kenar:
        if e is not None:
            ekle(1, g + e - (s - 0.5) * dh)
    return min(R) if R else np.inf


def egilme_burkulma(N, t, b, Fy, L, e):
    """Basinctaki levhanin orani. e: levhanin payina dusen dismerkezlik (moment = N e). Denk. 11.1, 13.4.4."""
    lam = K * L * math.sqrt(12) / t
    Pn = 0.9 * b * t * (Fy if lam <= 25 else celik._fcr(math.pi**2 * E / lam**2, Fy))
    p, m = N / Pn, N * e / (0.9 * Fy * b * t**2 / 4)
    return np.where(p >= 0.2, p + 8 / 9 * m, p / 2 + m), lam


def kaynak_grubu(T, F, Fu):
    """Mesnet kaynaginin elastik orani. F: [(yon (2,), gecis noktasi (2,), kuvvet (birlesim,), isaretsiz deprem kuvveti (birlesim,))], T ile ayni eksenlerde."""
    P = np.array([t[:2] for t in T])
    a = np.array([0.7071 * (t[3][0] + t[3][1]) for t in T])
    if (a <= 0).any():
        return None
    A = a * np.array([t[2] for t in T])
    c = (P * A[:, None]).sum(0) / A.sum()
    r = P - c
    J = float((A * (r**2).sum(1)).sum())
    top, ek = 0.0, []
    for v, o, N, eN in F:
        M = (o[0] - c[0]) * v[1] - (o[1] - c[1]) * v[0]
        f = np.c_[v[0] / A.sum() - M * r[:, 1] / J, v[1] / A.sum() + M * r[:, 0] / J]
        top = top + f[:, :, None] * N
        ek.append(f[:, :, None] * eN)
    kume = []                                                # ayni dogrultuda karsilikli iki parca (X ortasi) ayni anda ceker ya da basar
    for q, (v, o, *_) in enumerate(F):
        for g in kume:
            v0, o0 = F[g[0]][:2]
            if v @ v0 < -0.98 and abs((o - o0)[0] * v0[1] - (o - o0)[1] * v0[0]) < 15:
                g.append(q)
                break
        else:
            kume.append([q])
    ek = [sum(ek[q] for q in g) for g in kume]
    if len(ek) > 5:
        en = np.linalg.norm(np.abs(top) + sum(np.abs(q) for q in ek), axis=1).max(0)
    else:                                                    # depremin isareti belli degil: butun isaret takimlari
        en = np.max([np.linalg.norm(top + sum(i * q for i, q in zip(I, ek)), axis=1).max(0) for I in product((1, -1), repeat=len(ek))], 0)
    return en / (0.75 * 0.6 * Fu)


def kenar_kesiti(T, y0, t, Fy):
    """Levhanin mesnet kenarindaki kesiti, birim kuvvette (normal, kesme, moment) oranlari. Birden cok kenarda None."""
    P = np.array([q[:2] for q in T])
    c = P.mean(0)
    _, s, v = np.linalg.svd(P - c)
    if s[-1] > 0.05 * s[0]:
        return None
    L = sum(q[2] for q in T)
    u = v[0]
    N, V = abs(u[1]), abs(u[0])
    # kuvvetin etki cizgisinin kaynak dogrusunu kestigi yer
    M = abs(y0 - c[1])                                       # kuvvet kolu: eksene dik uzaklik
    return N / (0.9 * Fy * L * t), V / (0.6 * Fy * L * t), M / (0.9 * Fy * t * L**2 / 4)


def _cubuk_ucu(e, tip, l, Fu, kes, aw):
    """Kaynakli cubuk ucunun kopma dayanimi, Tablo 7.1."""
    k = e.k
    if tip == "catal":                                       # iki yan yuzune kaynakli, Tablo 7.1 durum 6
        return 0.75 * Fu * max(1 - k.b**2 / (4 * (k.b + k.h)) / l, 0.0) * k.A
    if tip == "yarik":                                       # ortadan gecen levha
        x = (k.b**2 + 2 * k.b * k.h) / (4 * (k.b + k.h)) if e.tip == "M" else k.h / math.pi
        return 0.75 * Fu * max(1 - x / l, 0.0) * (k.A - 2 * k.tw * kes)
    if e.tip in ("M", "RO"):
        return 0.75 * Fu * max(1 - k.h / 2 / l, k.b * k.tw / k.A if e.tip == "M" else 0.25) * k.A
    if e.tip == "L":
        w, x = k.h, max(k.b - k.Iz / e.Wez, k.h - k.Iy / e.Wey)
    else:
        w, x = k.h, k.b - k.Iz / e.Wez
    return 0.75 * Fu * max(3 * l**2 / (3 * l**2 + w**2) * (1 - x / l), w * k.tw / k.A) * k.A


def _uc(M, h, c, k, B):
    """Uctaki yuk yolu: cubuk -> levha -> (civata) -> levha -> mesnet."""
    d = c.yon if k == 0 else -c.yon
    o = c.a if k == 0 else c.b
    W = _kaynak(h)

    def levhalar(L, disi, ref=None):
        out = {}
        for j in L:
            if j in M.cubuklar or j in disi or j not in h.parts:
                continue
            r = h.parts[j]
            if (np.maximum(np.maximum(np.array(r["min"]) - o, o - np.array(r["max"])), 0) > 500).any():
                continue
            try:
                out[j] = Levha(h, j, o, d, ref)
            except _Atla as x:
                if "malzeme" in str(x):
                    raise
        return out
    yakin = lambda b: abs((np.mean(np.array(b["pos"], float), 0) - o) @ d) < 700
    bc = [b for b in B[c.id] if yakin(b)]
    A = levhalar(W.get(c.id, {}), ())
    kayn = set(A)
    A.update(levhalar({j for b in bc for j in b["parts"]}, A))
    if not A:
        raise _Atla(YOK)
    if len(A) > 1:
        raise _Atla("birden çok levhayla bağlı")
    p1 = next(iter(A.values()))
    b0 = [] if p1.id in kayn else [b for b in bc if p1.id in b["parts"]]

    def mesnet(p, disi):
        """Gusenin kaynakli oldugu tasiyici: surekli gecen cubuk, yoksa capraz ve dikme olmayan cubuk, yoksa baska parca."""
        S = {j for j in W.get(p.id, {}) if j not in disi and j in h.parts and h.parts[j]["f"]}
        C = [M.cubuklar[j] for j in S if j in M.cubuklar]
        return ({q.id for q in C if 150 < (o - q.a) @ q.yon < q.L - 150} or {q.id for q in C if q.tur not in ("capraz", "dikme")} or (set() if C else S))
    S = mesnet(p1, {c.id})
    if S:
        T = p1.temas(h, S)
        if T:
            return p1, b0, None, [], T, d, o
    b1 = [b for b in B[p1.id] if c.id not in b["parts"]]
    A = levhalar({j for b in b1 for j in b["parts"]}, {p1.id}, p1.n)
    if len(A) != 1:
        raise _Atla("levhanın mesneti bulunamadı" if not A else "birden çok levhayla bağlı")
    p2 = next(iter(A.values()))
    b1 = [b for b in b1 if p2.id in b["parts"]]
    T = p2.temas(h, mesnet(p2, {c.id, p1.id}))
    if not T:
        raise _Atla("guse kaynağının yeri bulunamadı")
    return p1, b0, p2, b1, T, d, o


def _delik(L):
    d = max(float(b["d"]) for b in L)
    return d + (2 if d <= 22 else 3) + 2                     # Denk. 5.3: de = dh + 2


def _whitmore(p, x0, x1, w0, y0, delik=0.0, sira=1):
    """Kuvvet x0'da w0 genisliginde girer, x1'e dogru 30 derece yayilir: (genislik, net genislik, araliklar).

    Civatalarda her delik, iki yaninda en az 1.5 delik capi levhayi calistirir (tek enine sirada yayilma boyu yoktur)."""
    q = p.dilim(0, x1, y0)
    if q is None:
        raise _Atla("levha biçimi okunamadı")
    w = w0 / 2 + max(abs(x1 - x0) * T30, 1.5 * delik / sira)
    a, b = max(y0 - w, q[0]), min(y0 + w, q[1])
    return b - a, b - a - delik, (a, b)


def _boy(p, x, a, b, T):
    """Guse kesitinden mesnede ortalama boy (uc cizgi)."""
    C, out = np.array([t[:2] for t in T]), []
    for y in (a + 1, (a + b) / 2, b - 1):
        q = p.dilim(1, y, x)
        uc = np.array([q[0], y]) if q else np.array([x, y])
        if np.linalg.norm(C - uc, axis=1).min() < 12:
            out.append(x - uc[0])
        else:
            out.append(float(np.linalg.norm(C - [x, y], axis=1).min()))
    return max(float(np.mean(out)), 0.0)


def baglantilar(M, h, s, T=None, sinif=None):
    """([Baglanti], {neden: bakilmayan uc sayisi}). sinif: civata sinifi (yalniz boru uc levhasi icin). T: tahkik sonuclari; caprazin narinligi (burkulma kapasitesi) oradan alinir."""
    say, out, B, guse = defaultdict(int), [], defaultdict(list), defaultdict(list)
    for b in h.bolts:
        if b["real"] and b["pos"]:
            for j in b["parts"]:
                B[j].append(b)
    son = {}
    for q, (i, _, _) in enumerate(s.C.meta):
        son.setdefault(i, [q, q])[1] = q
    capraz = Boylar(M, h).capraz
    Ed = np.stack([s.deprem_f(e, True) if e else np.zeros(s.f.shape[:2]) for _, _, e in s.birlesim], -1)
    for i, c in M.cubuklar.items():
        if i not in son or c.tur in ("asik", "kusak", "kolon"):
            continue
        e = celik.enkesit(h.secs[c.profil])[0]
        if not e or e.tip not in ("M", "RO", "L", "U"):
            continue
        for k in (0, 1):
            if c.uc[k] != "mafsal":
                continue
            q, u = son[i][k], 6 * k
            f, en = s.f[q, u:u + 3], Ed[q, u:u + 3]
            N, eN = (-1 if k == 0 else 1) * f[0], en[0]
            V = np.hypot(np.abs(f[1]) + en[1], np.abs(f[2]) + en[2])
            if float(V.max()) > 0.5 * float((np.abs(N) + eN).max()):
                say["kesme kuvveti baskın, eksenel kuvvet küçük"] += 1
                continue
            try:
                x, g = _bir(M, h, s, c, k, e, B, N, eN, i in capraz, T[i].lam if T and i in T else 0.0)
                out.append(x)
                guse[g[0].id].append((x, *g))
            except _Atla as x:
                if str(x) == YOK and e.tip == "M":
                    try:
                        out.append(_alin(M, h, s, c, k, e, B, *_talep(c, e, N, eN, i in capraz, T[i].lam if T and i in T else 0.0), V, FUB.get(sinif)))
                        continue
                    except _Atla as y:
                        x = y
                say[str(x)] += 1
    J = [j for j, r in h.parts.items() if r["f"]]
    h._kutu = J, np.array([h.parts[j]["min"] for j in J], float), np.array([h.parts[j]["max"] for j in J], float)
    for L in guse.values():
        _mesnet_kaynagi(M, h, s, L, B)
    for x in out:
        x.notlar = list(dict.fromkeys(x.notlar))
    out.sort(key=lambda x: -x.oran)
    return out, dict(say)


def _mesnet_kaynagi(M, h, s, L, B):
    """Bir gusede birlesen cubuklarin kuvvetleri birlikte kaynaga verilir."""
    x, p, T, y0, d, Nt, Nc, eN = L[0]
    F = []
    for _, q, _, y, dq, nt, nc, en in L:
        n = np.where(nt >= nc, nt, -nc)                      # kapasiteyle sinirlanmis kuvvet
        e_ = np.minimum(en, np.abs(n))                       # depremin payi; kalani isareti belli statik kuvvet
        o = p.iki(q.o + y * q.y)[0]
        F.append((np.array([dq @ p.d, dq @ p.y]), o, n - np.sign(n) * e_, e_))
    r = kaynak_grubu(T, F, p.Fu)
    for z in L:
        if r is None:
            z[0].notlar.append(OLCUSUZ)
        elif any(min(q[3]) <= 0 for q in T):
            z[0].notlar.append(TEK)
    if r is None:
        return
    b = int(r.argmax())
    ek, ad = p.kaynaksiz(h, T, {j for q in B[p.id] for j in q["parts"]} | {z[0].cubuk for z in L})
    eksik = ""
    if ek and r[b] > 0.5:
        r2 = float(kaynak_grubu(T + ek, F, p.Fu).max())
        if r2 < 0.8 * r[b]:
            eksik = f" (kaynaksız kenar var: {', '.join(sorted(ad))})"
            for z in L:
                z[0].kenar = (", ".join(sorted(ad)), float(r[b]), r2)
    x, n = max(((z[0], max(z[5][b], z[6][b])) for z in L), key=lambda q: q[1])
    if r[b] > x.oran:
        x.oran, x.neden, x.yuk = float(r[b]), "Guse–mesnet kaynağı" + eksik, s.birlesim[b][0] + (" (E×D)" if s.birlesim[b][2] and s.deprem else "")
        z = next(z for z in L if z[0] is x)
        x.N, x.dayanim = float(n if z[5][b] >= z[6][b] else -n) / 1e3, float(n / r[b]) / 1e3


def _talep(c, e, N, eN, capraz, lam):
    """En buyuk cekme ve basinc. TBDY 9.7.5: caprazin olasi cekme ve basinc dayanimi yeter."""
    Nt, Nc = np.maximum(N + eN, 0), np.maximum(eN - N, 0)
    Fy = celik.akma(c.malzeme, e.k.tw)
    if capraz and Fy:
        ust = RY * Fy * e.k.A
        bas = min(ust, 1.14 * celik._fcr(math.pi**2 * E / lam**2, RY * Fy) * e.k.A) if lam > 1 else ust
        Nt, Nc = np.minimum(Nt, np.maximum(ust, N)), np.minimum(Nc, np.maximum(1.1 * bas, -N))
    return Nt, Nc


def t_parcasi(n, aralik, m, ek, en, t, Fy, Ft):
    """Borunun iki karsi yuzunun disinda n'er civata: toplam cekme dayanimi (N), belirleyen. EN 1993-1-8 Tablo 6.2; Ft: bir civatanin tasarim dayanimi, None: bilinmiyor."""
    l = min(en, n * 2 * math.pi * m, n * (4 * m + 1.25 * ek), 2 * math.pi * m + (n - 1) * aralik, 4 * m + 1.25 * ek + (n - 1) * aralik)
    Mp = 0.9 * Fy * l * t**2 / 4
    R = [(4 * Mp / m, "Uç levhası akması")]
    if Ft:
        q = min(ek, 1.25 * m)
        R += [((2 * Mp + q * 2 * n * Ft) / (m + q), "Uç levhası ve cıvata (kaldırma etkisiyle)"), (2 * n * Ft, "Cıvata çekmesi")]
    return min(R)


def _alin(M, h, s, c, k, e, B, Nt, Nc, V, Fub):
    """Kutu profilin ucuna dik kaynakli, karsi iki yuzun disindan civatali levha."""
    d, o = (c.yon, c.a) if k == 0 else (-c.yon, c.b)
    Q = lambda r: np.array([q for f in r["f"] for l in f for q in l], float) - o
    L = []
    for j in _kaynak(h).get(c.id, {}):
        if j in M.cubuklar or j not in h.parts or not h.parts[j]["f"]:
            continue
        n = _levha_normal(h.parts[j])
        if n is not None and abs(n @ d) > 0.99 and abs(float((Q(h.parts[j]) @ d).mean())) < 60:
            L.append(j)
    if len(L) != 1:
        raise _Atla(YOK)
    j, r = L[0], h.parts[L[0]]
    P = Q(r)
    t, b = float(np.ptp(P @ d)), [q for q in B[j] if c.id not in q["parts"]]
    if not b:
        raise _Atla("boru uç levhasında cıvata yok")
    C = np.array([q for v in b for q in v["pos"]], float) - o
    y = c.yerel - (c.yerel @ d) * d
    y /= np.linalg.norm(y)
    y, z = y, np.cross(d, y)
    K_ = Q(h.parts[c.id])
    for u, w in ((y, z), (z, y)):                            # u: borudan civataya dogru
        yari, eks = np.ptp(K_ @ u) / 2, (K_ @ u).max() / 2 + (K_ @ u).min() / 2
        x = C @ u - eks
        if (np.abs(x) > yari).all():
            break
    else:
        raise _Atla("boru uç levhasında cıvata düzeni desteklenmiyor")
    n = len(C) // 2
    ew = (K_ @ w).max() / 2 + (K_ @ w).min() / 2
    if (x > 0).sum() != n or len(C) != 2 * n or np.ptp(np.abs(x)) > 4 or abs(float((C @ w).mean()) - ew) > 4 or any(np.ptp(x[x * i > 0]) > 4 for i in (1, -1)):
        raise _Atla("boru uç levhasında cıvata düzeni desteklenmiyor")
    Fy, Fc = celik.akma(r["m"], t), celik.akma(c.malzeme, e.k.tw)
    if not Fy or not Fc:
        raise _Atla("levha malzemesi tanınmıyor")
    a, dc = max(_kaynak(h)[c.id][j]), max(q["d"] for q in b)
    kol = float(np.abs(x).mean())
    m, ek = kol - yari - 0.8 * a, min(float((P @ u).max()) - eks, eks - float((P @ u).min())) - kol
    if m <= 0 or ek <= 0:
        raise _Atla("boru uç levhasında cıvata boruya ya da kenara çok yakın")
    ara = float(np.ptp(C @ w)) / (n - 1) if n > 1 else 0.0
    F, neden = t_parcasi(n, ara, m, ek, float(np.ptp(P @ w)), t, Fy, 0.75 * 0.75 * Fub * math.pi * dc**2 / 4 if Fub else None)
    Fu, Fuc, l = _FU.get(celik.akma(r["m"], 10), 360.0), _FU.get(celik.akma(c.malzeme, 10), 360.0), float(np.ptp(K_ @ w))
    Nm = np.maximum(Nt, Nc)
    R = [(Nt / F, neden, Nt), (Nt / (0.9 * Fc * 2 * l * e.k.tw), "Boru cidarı (cıvata tarafındaki iki yüz)", Nt)]   # kuvvet civatalara bakan iki yuzden gecer
    notlar = [KARSI] + ([] if Fub else [SINIFSIZ])
    if a > 0:
        R.append((np.hypot(Nm, V) / (0.75 * 0.6 * min(Fu, Fuc) * 0.7071 * a * 2 * l), "Boru–uç levhası kaynağı", np.hypot(Nm, V)))
    else:
        notlar.append(OLCUSUZ)
    Z = np.stack([q[0] for q in R])
    i, q = np.unravel_index(int(Z.argmax()), Z.shape)
    oran, Fm = float(Z[i, q]), float(R[i][2][q])
    return Baglanti(c.id, k, r["p"].split("*")[0], f"uç levhası, {2 * n}M{dc:g}", oran, R[i][1], s.birlesim[q][0] + (" (E×D)" if s.birlesim[q][2] and s.deprem else ""),
                    (Fm if Nt[q] >= Nc[q] else -Fm) / 1e3, Fm / max(oran, 1e-9) / 1e3, notlar, tuple(o))


def _bir(M, h, s, c, k, e, B, N, eN, capraz, lam=0.0):
    p1, b0, p2, b1, T, d, o = _uc(M, h, c, k, B)
    Fy = celik.akma(c.malzeme, e.k.tw)
    if not Fy:
        raise _Atla("çubuk malzemesi tanınmıyor")
    Fu = _FU.get(celik.akma(c.malzeme, 10), 360.0)
    Nt, Nc = _talep(c, e, N, eN, capraz, lam)
    Nm = np.maximum(Nt, Nc)
    R, notlar, W = [], [], _kaynak(h)

    def ekle(neden, F, dayanim):
        R.append((F / max(dayanim, 1e-3), neden, F))
    K_ = p1.iki(np.array([q for f in h.parts[c.id]["f"] for l in f for q in l], float))
    K_ = K_[K_[:, 0] < 1500] if (K_[:, 0] < 1500).any() else K_
    xm, ylo, yhi = float(K_[:, 0].min()), float(K_[:, 1].min()), float(K_[:, 1].max())
    y0 = float((c.a - o) @ p1.y)
    if b0:                                                   # cubuk dogrudan guseye civatali
        P, dh = p1.iki(np.array([q for b in b0 for q in b["pos"]], float)), _delik(b0)
        X, Y = _satirlar(P, dh)
        yb = float(np.mean(Y))
        n = max(int((np.abs(P[:, 0] - x) < dh / 2).sum()) for x in X)
        g = max(Y) - min(Y)
        w, wn, ar = _whitmore(p1, max(X), min(X), g, yb, n * dh, n)
        ekle("Guse levhası kopması", Nt, 0.75 * p1.Fu * wn * p1.t)
        q, r = p1.dilim(1, yb, min(X)), p1.dilim(0, min(X), yb)
        ekle("Guse blok kırılması", Nt, blok(p1.t, p1.Fy, p1.Fu, dh, X, Y, q[1] - min(X), (min(Y) - r[0], r[1] - max(Y))))
        if e.tip in ("L", "U"):
            kn = (min(Y) - ylo, yhi - max(Y))
            if e.tip == "L":                                 # topuk tarafinda oteki kol var: yalniz serbest kenara kopar
                kn = (kn[0], None) if kn[0] > kn[1] else (None, kn[1])
            else:
                kn = (None, None)                            # govdenin iki yani baslikla cevrili
            t = e.k.tw
            ekle("Çubuk ucunda blok kırılma", Nt, blok(t, Fy, Fu, dh, X, Y, max(X) - xm, kn))
        x1, tip = min(X), "cıvatalı"
    else:
        l = float(p1.p[:, 0].max()) - xm
        s12 = W[c.id][p1.id]
        if l < 20:
            raise _Atla("çubuk levhaya uçtan kaynaklı")
        ic = e.tip in ("M", "RO") and abs(p1.orta - o @ p1.n) < 0.25 * e.k.h
        catal = ic and p1.dilim(0, xm + 5, (ylo + yhi) / 2) is None
        yarik = ic and not catal
        if catal:                                            # levha borunun iki yanina kollarla sarilir: kuvvet once kollardan gecer
            kol = sum(b - a for a, b in p1.dilim(0, xm + 5, None)) * p1.t
            ekle("Levhanın boruya sarılan kolları", np.maximum(Nt, Nc * kol / (kol + 2 * e.k.tw * p1.t)), 0.9 * p1.Fy * kol)
        a = [0.7071 * v for v in s12 if v > 0]
        if not a:
            notlar.append(OLCUSUZ)
        else:
            if len(a) == 1:
                notlar.append(TEK)
            le = l - 2 * max(a)
            ekle("Çubuk–levha kaynağı", Nm, 0.75 * 0.6 * min(Fu, p1.Fu) * sum(a) * (2 if ic else 1) * le)
            ekle("Çubuk cidarında kesme (kaynak boyunca)", Nm, min(0.75 * 0.6 * Fu, 0.6 * Fy) * (4 if ic else 2) * e.k.tw * l)
        ekle("Çubuk ucunda kopma", Nt, _cubuk_ucu(e, "catal" if catal else "yarik" if yarik else "yuz", l, Fu, p1.t + 2, a))
        w, _, ar = _whitmore(p1, xm + l, xm - 1, yhi - ylo, (ylo + yhi) / 2)
        x1, yb, tip = xm, (ylo + yhi) / 2, "kaynaklı"
    ekle("Guse levhası akması" if not p2 else "Çubuğa kaynaklı levhanın akması", Nt, 0.9 * p1.Fy * w * p1.t)
    guse, xg, ag, yg = p1, x1, ar, yb
    if p2:
        P, dh = p1.iki(np.array([q for b in b1 for q in b["pos"]], float)), _delik(b1)
        X, Y = _satirlar(P, dh)
        yb, g = float(np.mean(Y)), max(Y) - min(Y)
        n = max(int((np.abs(P[:, 0] - x) < dh / 2).sum()) for x in X)
        kes = []
        for p, xg_, xc, ad in ((p1, min(X), max(X), "Çubuğa kaynaklı levhanın"), (p2, max(X), min(X), "Guse levhasının")):
            w, wn, ar = _whitmore(p, xg_, xc, g, yb, n * dh, n)
            kes.append((w, ar))
            ekle(ad + " kopması", Nt, 0.75 * p.Fu * wn * p.t)
            ekle(ad + " akması", Nt, 0.9 * p.Fy * w * p.t)
            q, r = p.dilim(1, yb, xc), p.dilim(0, xc, yb)
            ekle(ad + " blok kırılması", Nt, blok(p.t, p.Fy, p.Fu, dh, X, Y, (q[1] - xc) if p is p2 else (xc - q[0]), (min(Y) - r[0], r[1] - max(Y))))
        guse, xg, ag, yg = p2, min(X), kes[1][1], yb
        L = _boy(p2, xg, *ag, T) + max(x1 - xg, 0)
        ek = abs(p1.orta - p2.orta)
        r = [q[0] * p.t**3 for q, p in zip(kes, (p1, p2))]
        for (w, _), p, pay, ad in zip(kes, (p1, p2), r, ("Çubuğa kaynaklı levhanın", "Guse levhasının")):
            z, lam = egilme_burkulma(Nc, p.t, w, p.Fy, L, ek * pay / sum(r))
            R.append((z, ad + " burkulması (kaçıklıkla)", Nc))
        tip = "bayrak + cıvata"
    else:
        L = _boy(p1, x1, *ag, T)
        z, lam = egilme_burkulma(Nc, p1.t, ag[1] - ag[0], p1.Fy, L, 0.0)
        R.append((z, "Guse levhası burkulması", Nc))
    if lam > 200:
        notlar.append("Basınçtaki levhanın narinliği 200'ü aşıyor.")
    ortak = sum(j in M.cubuklar for j in W.get(guse.id, {})) + sum(j in M.cubuklar and j != c.id for b in B[guse.id] for j in b["parts"])
    kk = kenar_kesiti(T, yg, guse.t, guse.Fy) if ortak < 2 else None   # tek cubuk baglaniyorsa
    if kk:
        n_, v_, m_ = (Nm * q for q in kk)
        R.append((np.where((n_**2 + v_**4 + m_) > 1, np.maximum(np.maximum(n_, v_) + m_, 1.0), np.maximum(np.maximum(n_, v_), n_**2 + v_**4 + m_)), "Guse levhasının mesnet kenarı", Nm))
    it, ic_ = int(Nt.argmax()), int(Nc.argmax())
    tasi = [(b0 and p1.iki(np.array([q for b in b0 for q in b["pos"]], float)), max((b["d"] for b in b0), default=0.0)) if b0 else ([(xm, float(p1.p[:, 0].max()), y) for y in (ylo, yhi)], 0.0)]
    if p2:
        tasi.append((p1.iki(np.array([q for b in b1 for q in b["pos"]], float)), max(b["d"] for b in b1)))
    ag_ = {"tur": "guse", "Nt": float(Nt[it]), "Nc": float(Nc[ic_]), "yuk": s.birlesim[it if Nt[it] >= Nc[ic_] else ic_][0], "bindirme": bool(p2),
           "levha": [{"ad": p.r["p"].split("*")[0], "p": p.p, "t": p.t, "fy": p.Fy, "yuk": tasi[k_], "mesnet": [q[:2] for q in T] if k_ == len(tasi) - 1 else tasi[1]} for k_, p in enumerate((p1, p2) if p2 else (p1,))],
           "formul": float(max((r[0].max() for r in R if ("Guse" in r[1] or "evhanın" in r[1]) and not (p2 and "burkulma" in r[1])), default=0.0))}
    Z = np.stack([r[0] for r in R])
    t, b = np.unravel_index(int(Z.argmax()), Z.shape)
    oran, F = float(Z[t, b]), float(R[t][2][b])
    ad = lambda p: p.r["p"].split("*")[0]
    return Baglanti(c.id, k, ad(p1) + (" + " + ad(p2) if p2 else ""), tip, oran, R[t][1], s.birlesim[b][0] + (" (E×D)" if s.birlesim[b][2] and s.deprem else ""),
                    (F if Nt[b] >= Nc[b] and "burkulma" not in R[t][1] else -F) / 1e3, F / max(oran, 1e-9) / 1e3, notlar, tuple(o), ag_), (guse, T, float((c.a - guse.o) @ guse.y), d, Nt, Nc, eN)
