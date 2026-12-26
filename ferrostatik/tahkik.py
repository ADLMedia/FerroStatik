"""Cubuk kesit tahkiki: burkulma boylari modelden bulunur, dayanimlar codes/celik.py, ic kuvvetler genel analiz yonteminden (CYTHYE 6.3, K = 1.0).
Moment yayilisi Cb ile (Denk. 9.1) yalniz I profilde, tutulma noktalari arasinda hesaba katilir."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .codes import celik, ince
from .model import guse

KISA = 400.0                                                 # mm; daha kisa cubuk birlesim parcasidir
SIRA = {"kolon": 5, "makas": 4, "kiris": 4, "boru": 3, "dikme": 3, "capraz": 2, "asik": 1, "kusak": 1}   # tasiyan > tasinan
CAPRAZ_PAY = 1000.0                                          # mm; caprazin kolondaki dugumu ile kiris dugumu arasi en cok
NARIN_CEKME = 300                                            # cekme elemaninda L/i siniri
YON = 0.35                                                   # tutan cubugun o dogrultudaki en az bileseni


@dataclass
class Tahkik:
    oran: float | None           # None: kontrol edilmedi
    neden: str
    birlesim: str = ""
    lam: float = 0.0
    boy: tuple = (0.0, 0.0, 0.0)  # Ly, Lz, Lb mm (belirleyen yerde)
    N: float = 0.0               # kN, basinc +
    My: float = 0.0              # kNm
    Mz: float = 0.0
    Pc: float = 0.0              # belirleyen eksenel dayanim kN
    Mc: float = 0.0              # kuvvetli eksen moment dayanimi kNm
    cekme: float = 0.0           # yalniz cekme orani
    Cb: float = 1.0              # belirleyen yerde moment duzeltme katsayisi
    D: float = 0.0               # D ile buyutulmus depremde N + M orani (TBDY 9.7.2, caprazli sistem)
    notlar: list = field(default_factory=list)


class Boylar:
    """Her cubugun iki dogrultuda ve iki baslikta yanal tutuldugu yerler."""

    def __init__(self, M, h):
        from .analiz import CAPRAZ_AD
        self.M, self.h = M, h
        ata = list(range(len(M.dugumler)))

        def bul(x):
            while ata[x] != x:
                ata[x] = ata[ata[x]]
                x = ata[x]
            return x
        for a, b in M.kollar:
            ata[bul(a)] = bul(b)
        self.bul = bul
        self.uye = defaultdict(list)                         # dugum grubu -> [(cubuk, dugum)]
        for c in M.cubuklar.values():
            if c.id not in M.bagsiz:
                for _, n in c.dugum:
                    self.uye[bul(n)].append((c.id, n))
        self.mesnet = {bul(n) for n in M.mesnetler}
        self.capraz = {c.id for c in M.cubuklar.values() if CAPRAZ_AD.search(c.ad)}
        self._zincir, self.tutulu, self.uyeler = {}, {}, {}  # tutulu: uclar eklenmeden once gercekten tutulan yerler

    def _tutan(self, c, n):
        """(z yonunde, y yonunde, ust baslik, alt baslik) tutulu mu?"""
        g = self.bul(n)
        if g in self.mesnet:
            return True, True, True, True
        M, z = self.M, c.yerel / np.linalg.norm(c.yerel)
        y = np.cross(z, c.yon)
        yk = float(self.h.secs[c.asil].get("HEIGHT") or 0)
        o = [False] * 4
        uc = n in (c.dugum[0][1], c.dugum[-1][1])
        komsu = [M.cubuklar[i] for i, _ in self.uye[g] if i != c.id]
        eklenti = any(abs(d.yon @ c.yon) > 0.98 for d in komsu)
        for i, m in self.uye[g]:
            d = M.cubuklar[i]
            if i == c.id or abs(d.yon @ c.yon) > 0.98 or len({self.bul(q) for _, q in d.dugum}) < 2:
                continue                                     # kendi devami ya da baska yere baglanmayan parca tutmaz
            if c.id in self.capraz and i in self.capraz and (not uc or eklenti):   # kesisen caprazlar birbirini tutar
                return True, True, True, True
            if uc and not eklenti or SIRA.get(d.tur, 0) > SIRA.get(c.tur, 0):   # cubugun ucu ya da ustune oturdugu tasiyici: iki yonde mesnet
                return True, True, True, True
            if abs(d.yon @ z) > YON:
                o[0] = True
            if abs(d.yon @ y) > YON:
                e = float((M.dugumler[m] - M.dugumler[n]) @ z)
                o[1] = True
                o[2] |= e > -0.25 * yk
                o[3] |= e < 0.25 * yk
        return tuple(o)

    def zincir(self, i):
        """Uc uca eklenmis ayni dogrultudaki cubuklar tek boy sayilir: [(cubuk, baslangic, yon)] ve tutulma noktalari."""
        if i in self._zincir:
            return self._zincir[i]
        M, c0 = self.M, self.M.cubuklar[i]

        def devam(c, uc):
            n = c.dugum[uc][1]
            for j, m in self.uye[self.bul(n)]:
                d = M.cubuklar[j]
                if j != c.id and abs(d.yon @ c.yon) > 0.98 and len(d.dugum) > 1 and np.linalg.norm(M.dugumler[m] - M.dugumler[n]) < 600:
                    if m == d.dugum[0][1]:
                        k = -1
                    elif m == d.dugum[-1][1]:
                        k = 0
                    else:
                        continue
                    ileri = (M.dugumler[d.dugum[k][1]] - M.dugumler[m]) @ (M.dugumler[n] - M.dugumler[c.dugum[0 if uc == -1 else -1][1]])
                    if ileri > 0 and abs(float(d.yerel @ c.yerel)) > 0.9:
                        return d, k
            return None
        L, gor = [i], {i}
        for uc, ekle in ((-1, L.append), (0, lambda x: L.insert(0, x))):
            c, u = c0, uc
            while (s := devam(c, u)) and s[0].id not in gor and not all(self._tutan(c, c.dugum[u][1])[:2]):
                c, u = s
                gor.add(c.id)
                ekle(c.id)
        e, o = c0.yon, M.dugumler[c0.dugum[0][1]]
        yer = {j: sorted(float((M.dugumler[n] - o) @ e) for _, n in M.cubuklar[j].dugum) for j in L}
        N = [[], [], [], []]
        a, b = min(v[0] for v in yer.values()), max(v[-1] for v in yer.values())
        for j in L:
            c = M.cubuklar[j]
            s = float(np.sign(c.yerel @ c0.yerel)) or 1.0
            for _, n in c.dugum:
                x, t = float((M.dugumler[n] - o) @ e), self._tutan(c, n)
                if s < 0:
                    t = (t[0], t[1], t[3], t[2])
                for k in range(4):
                    if t[k]:
                        N[k].append(x)
        self.tutulu[i] = [set(np.round(v, 1)) for v in N]
        self.uyeler[i] = L
        N = [np.unique(np.round([a, *v, b], 1)) for v in N]
        self._zincir[i] = (o, e, N)
        return self._zincir[i]

    def aralik(self, i, x, k):
        """k (2 ust, 3 alt baslik) icin x'in dustugu, iki ucu da tutulu aralik (zincir ekseninde); konsol ucunda None."""
        c = self.M.cubuklar[i]
        o, e, N = self.zincir(i)
        v, p = N[k], float((c.a + c.yon * x - o) @ e)
        if len(v) < 2:
            return None
        j = int(np.clip(np.searchsorted(v, p), 1, len(v) - 1))
        a, b = float(v[j - 1]), float(v[j])
        return (a, b) if {round(a, 1), round(b, 1)} <= {round(float(t), 1) for t in self.tutulu[i][k]} else None

    def boy(self, i, x):
        """x: cubugun 1. ucundan uzaklik. -> (Ly, Lz, Lb ust baslik, Lb alt baslik)"""
        c = self.M.cubuklar[i]
        o, e, N = self.zincir(i)
        p = float((c.a + c.yon * x - o) @ e)
        out = []
        for v in N:
            k = int(np.clip(np.searchsorted(v, p), 1, len(v) - 1)) if len(v) > 1 else 0
            out.append(float(v[k] - v[k - 1]) if k else c.L)
        return tuple(max(v, 1.0) for v in out)


def _uc_moment(f, w, x0, x1, iv, im, sg):
    """Elemanin [x0, x1] araligindaki en buyuk ve en kucuk (isaretli) moment."""
    V, M0, x0, x1 = f[:, iv], f[:, im], x0[:, None], x1[:, None]
    m = lambda x: M0 + sg * (V * x + w * x * x / 2)
    with np.errstate(all="ignore"):
        x = np.where(np.abs(w) > 1e-9, -V / w, 0.0)
    a = np.stack([m(x0), m(x1), m(np.clip(x, x0, x1))])
    return a.max(0), a.min(0)


def _cb(C, B, f, wz, ek, M, i, ara, kat):
    """Denk. 9.1, her birlesim icin. Deprem ve fiktif yukun isareti bilinmedigi icin dort noktada da mutlak degerle
    toplanir: M / Cb bu momentlerin hepsiyle arttigindan sonuc guvenli tarafta kalir. kat: guseli yerde dayanim artisi."""
    o, e, _ = B.zincir(i)
    a, b = ara
    X = a + (b - a) * np.linspace(0, 1, 13)                   # 3, 6, 9: ceyrek noktalar
    m = np.zeros((13, f.shape[2]))
    for j in B.uyeler[i]:
        for q in B.elemanlar.get(j, ()):
            p0, p1 = (float((C.X[C.el[q][u]] - o) @ e) for u in (0, 1))
            t = (X - p0) / (p1 - p0)
            ic = (t >= -1e-6) & (t <= 1 + 1e-6)
            if not ic.any():
                continue
            t = np.clip(t[ic], 0, 1)[:, None]
            x = t * C.L[q]
            v = np.abs(f[q, 4] + f[q, 2] * x + wz[q] * x * x / 2) + ek[q, 4] * (1 - t) + ek[q, 10] * t
            m[ic] = np.maximum(m[ic], v / kat(j, q, x[:, 0])[:, None])
    en = m.max(0)
    pay = 2.5 * en + 3 * m[3] + 4 * m[6] + 3 * m[9]
    return np.where(pay > 1.0, 12.5 * en / np.maximum(pay, 1e-9), 1.0)


def tahkik(M, h, s, boylar=None):
    """{cubuk: Tahkik}. s: analiz.Sonuc; s.t2 genel analiz yontemi ic kuvvetleri. boylar: {cubuk: {y, z, b}} elle girilen burkulma boylari (mm)."""
    boylar, B, ek = boylar or {}, Boylar(M, h), s.t2["ek"]
    T, _ = _kontrol(M, h, s, boylar, B, ek)
    if s.deprem:
        ek = ek.copy()
        for k, (_, _, e) in enumerate(s.birlesim):
            if e:
                ek[:, :, k] += s.deprem_f(e, True) - s.deprem_f(e)
        cc = _caprazli(M, B)
        T2, N = _kontrol(M, h, s, boylar, B, ek)
        for i, x in T.items():
            c = M.cubuklar[i]
            if x.oran is None or c.tur not in ("kolon", "makas", "kiris"):
                continue
            x.D = T2[i].oran if i in cc else 0.0
            if c.tur == "kolon" and N[i][0] > x.oran:        # TBDY 9.3.1.3(b): kolonda D katli depremin eksenel kuvveti, momentsiz
                x.oran, x.birlesim, x.neden = N[i][0], N[i][1], "Eksenel kuvvet, D katı deprem"
                x.N, x.My, x.Mz = N[i][2] / 1e3, 0.0, 0.0
    return T


def _caprazli(M, B):
    """Dusey capraz baglanan kolon ve kirisler. TBDY 9.7.2 D katli kuvveti (momentle birlikte) yalniz caprazli cercevede ister;
    moment aktaran cercevede kolona yalniz eksenel (9.4.1.3), kirise hic uygulanmaz."""
    out = set()
    for i in B.capraz:
        c = M.cubuklar[i]
        if i in M.bagsiz or c.tur != "capraz":
            continue
        yon, orta = c.yon[:2] / max(np.linalg.norm(c.yon[:2]), 1e-9), (c.a + c.b)[:2] / 2
        for _, n in c.dugum:
            uye = {j for j, _ in B.uye[B.bul(n)] if M.cubuklar[j].tur in ("kolon", "kiris", "makas")}
            out |= uye
            for k in [j for j in uye if M.cubuklar[j].tur == "kolon"]:   # capraz kolona kirisin biraz altindan/ustunden baglanabilir
                for _, m in M.cubuklar[k].dugum:
                    if abs(M.dugumler[m][2] - M.dugumler[n][2]) > CAPRAZ_PAY:
                        continue
                    for j, _ in B.uye[B.bul(m)]:
                        d = M.cubuklar[j]
                        if d.tur not in ("kiris", "makas"):
                            continue
                        u = d.yon[:2] / np.linalg.norm(d.yon[:2])
                        x = (orta - d.a[:2]) @ u
                        if abs(u @ yon) > 0.95 and 0 < x < abs((d.b - d.a)[:2] @ u) and abs((orta - d.a[:2]) @ [-u[1], u[0]]) < 500:
                            out.add(j)
    return out


def _kontrol(M, h, s, boylar, B, ek):
    """({cubuk: Tahkik}, {cubuk: (yalniz eksenel oran, birlesim, N)}). ek: isareti bilinmeyen kisim (deprem + fiktif yuk)."""
    C, f = s.C, s.t2["f"]
    w = np.stack([np.einsum("eij,ej->ei", C.R3, sum((v * s.Y.W[a] for a, v in k.items() if a in s.Y.W), np.zeros((len(C.el), 3)))) for _, k, _ in s.birlesim], -1)
    ks, out, kabul = {}, {}, {}
    n = len(C.el)
    P = np.full((n, 6), np.inf)                               # Pc, Pt, My+ , My-, Mz, (bos)
    My_ = np.full((2, n, w.shape[2]), np.inf)                 # Cb birlesime gore degisir: (ust, alt baslik) moment dayanimi
    CB = np.ones((2, n, w.shape[2]))
    B.elemanlar = defaultdict(list)
    for q, (i, _, _) in enumerate(C.meta):
        B.elemanlar[i].append(q)
    bellek = {}

    def kat(j, q, x):                                         # guseli yerde dayanim artisi
        G = getattr(M, "guse", {}).get(j)
        e = ks.get(M.cubuklar[j].profil) or celik.enkesit(h.secs[M.cubuklar[j].profil])
        Fy = celik.akma(M.cubuklar[j].malzeme, 10)
        return np.array([guse.katsayi(e[0], G, C.meta[q][1] + v, Fy, celik.akma) for v in x]) if G and e[0] and Fy else np.ones(len(x))
    V = np.full((n, 2), np.inf)
    bilgi = [None] * n
    # cubugun gercek uclari: dugum kolon eksenine uzatilmissa kolonun icindeki moment sayilmaz
    x0 = np.array([max(-a, 0.0) for _, a, _ in C.meta])
    x1 = C.L - np.array([max(b - M.cubuklar[i].L, 0.0) for i, _, b in C.meta])
    for q, (i, a, b) in enumerate(C.meta):
        c = M.cubuklar[i]
        if c.L < KISA:
            out[i] = Tahkik(None, "Kısa bağlantı parçası")
            continue
        if c.profil not in ks:
            ks[c.profil] = celik.enkesit(h.secs[c.profil])
        if x1[q] - x0[q] < 1:
            continue
        e, neden = ks[c.profil]
        Fy = celik.akma(c.malzeme, max(e.k.tw, e.k.tf)) if e else None
        if not Fy:
            out[i] = Tahkik(None, neden or f"Malzeme tanınmadı ({c.malzeme or 'boş'})")
            continue
        Ly, Lz, Lu, La = B.boy(i, (a + b) / 2)
        el = boylar.get(i, {})
        Ly, Lz = el.get("y") or Ly, el.get("z") or Lz
        if i in s.ust_tutulu:                                # beton doseme ya da kaplama ust basligi surekli tutar
            Lz = Lu = 1.0
        if el.get("z"):
            Lz = el["z"]
        if el.get("b"):
            Lu = La = el["b"]
        orgu = e.tip == "L" and c.tur in ("capraz", "dikme", "boru") and all(min(x, c.L - x) < 300 for x, _ in c.dugum) and set(c.uc) <= {"mafsal", "rijit"}
        if orgu:
            Ly = Lz = Lu = La = max(Ly, Lz, c.dugum[-1][0] - c.dugum[0][0]) if not el else max(Ly, Lz)
        an = (c.profil, Fy, round(Ly), round(Lz), round(Lu), round(La), orgu)
        if an not in kabul:
            Pc, lam = celik.basinc(e, Fy, Ly, Lz, orgu)
            kabul[an] = (Pc, celik.cekme(e, Fy), celik.egilme_parca(e, Fy, Lu), celik.egilme_parca(e, Fy, La), celik.egilme_z(e, Fy, max(Ly, Lz)), lam, celik.kesme(e, Fy), (Ly, Lz))
        v = kabul[an]
        P[q, [0, 1, 4]] = np.maximum((v[0], v[1], v[4]), 1e-3)
        for u in (0, 1):
            lt, diger = v[2 + u]
            if e.tip == "I" and lt < diger and not el.get("b"):   # yanal burulma belirliyorsa moment yayilisi ise yarar
                ara = B.aralik(i, (a + b) / 2, 2 + u)
                if ara:
                    an2 = (i, u, ara)
                    if an2 not in bellek:
                        bellek[an2] = _cb(C, B, f, w[:, 2], ek, M, i, ara, kat)
                    CB[u, q] = np.maximum(bellek[an2], 1.0)
            My_[u, q] = np.maximum(np.minimum(CB[u, q] * lt, diger), 1e-3)
        km = s.kompozit.get(i)
        if km and km.aktif:                                  # beton basincta: yalniz ust baslik basinci (pozitif moment)
            My_[0, q] = np.maximum(My_[0, q], km.Md)
        V[q] = np.maximum(v[6], 1e-3)
        bilgi[q] = (e.tip, orgu, v[5], (Ly, Lz, Lu, La))
    var = np.array([b is not None for b in bilgi])
    kor = np.array([bool(b) and b[0] == "L" for b in bilgi])
    org = np.array([bool(b) and b[1] for b in bilgi])
    # egilme: + moment ust basligi (yerel z) basinca calistirir
    Yp, Yn = _uc_moment(f, w[:, 2], x0, x1, 2, 4, 1)
    ham_uc = lambda k: np.maximum(ek[:, k], ek[:, k + 6])
    Yp, Yn = np.maximum(Yp + ham_uc(4), 0), np.maximum(-Yn + ham_uc(4), 0)
    gp, gn = np.ones_like(Yp), np.ones_like(Yn)               # guse: o noktadaki dayanim / yalin profil dayanimi
    for q, (i, a, _) in enumerate(C.meta):
        G = getattr(M, "guse", {}).get(i)
        if not G or not bilgi[q]:
            continue
        e, Fy = ks[M.cubuklar[i].profil][0], celik.akma(M.cubuklar[i].malzeme, 10)
        x = np.linspace(x0[q], x1[q], 13)
        kat = [guse.katsayi(e, G, a + v, Fy, celik.akma) for v in x]
        if max(kat) <= 1:
            continue
        for yer, (Y, g) in enumerate(((Yp, gp), (Yn, gn))):
            en = np.full(Y.shape[1], -1.0)
            for j in range(12):
                m_ = _uc_moment(f[q:q + 1], w[q:q + 1, 2], x[j:j + 1], x[j + 1:j + 2], 2, 4, 1)[yer][0]
                t = x[j:j + 2] / C.L[q]                       # deprem zarfi uclar arasinda dogrusal (guvenli taraf)
                v = np.maximum((m_ if yer == 0 else -m_) + (ek[q, 4] * (1 - t[:, None]) + ek[q, 10] * t[:, None]).max(0), 0)
                k_ = min(kat[j], kat[j + 1])
                yeni = v / k_ > en
                en, Y[q], g[q] = np.where(yeni, v / k_, en), np.where(yeni, v, Y[q]), np.where(yeni, k_, g[q])
    Zp, Zn = _uc_moment(f, w[:, 1], x0, x1, 1, 5, -1)
    Mz = np.maximum(Zp, -Zn) + ham_uc(5)
    Vy = np.maximum(np.abs(f[:, 1]) + ek[:, 1], np.abs(f[:, 7]) + ek[:, 7])
    pn = sorted(s.panel)
    Mz[pn] = Vy[pn] = 0.0                                     # asiklar arasinda yandan egilmeyi cati paneli tasir (analiz._panel)
    Nb = np.maximum(np.maximum(f[:, 0] + ek[:, 0], -f[:, 6] + ek[:, 6]), 0)
    if s.cekme:
        Nb[[q for q, (i, _, _) in enumerate(C.meta) if i in s.cekme]] = 0.0   # basinc almaz
    Nc = np.maximum(np.maximum(-f[:, 0] + ek[:, 0], f[:, 6] + ek[:, 6]), 0)
    p = lambda k: P[:, k][:, None]
    My = np.maximum(Yp / gp / My_[0], Yn / gn / My_[1])
    m = np.where(org[:, None], 0.0, My + Mz / p(4))           # orgu korniyeri: dismerkezlik etkin narinlikte (8.3)

    def etki(a):                                              # Denk. 11.1; korniyerde Denk. 11.3
        return np.where(kor[:, None], a + m, np.where(a >= 0.2, a + 8 / 9 * m, a / 2 + m))
    rb, rc = etki(Nb / p(0)), etki(Nc / p(1))
    rv = np.maximum(np.maximum(np.abs(f[:, 2]) + ek[:, 2], np.abs(f[:, 8]) + ek[:, 8]) / V[:, 0][:, None],
                    Vy / V[:, 1][:, None])
    R = np.stack([rb, rc, rv])
    en = R.max((0, 2))
    salt = (Nc / p(1)).max(1)
    Ne, a = {}, np.stack([Nb / p(0), Nc / p(1)])
    for q in np.flatnonzero(var):
        t, k = np.unravel_index(int(a[:, q].argmax()), a[:, q].shape)
        if C.meta[q][0] not in Ne or a[t, q, k] > Ne[C.meta[q][0]][0]:
            Ne[C.meta[q][0]] = (float(a[t, q, k]), s.birlesim[k][0], float((Nb if t == 0 else -Nc)[q, k]))
    for q in np.flatnonzero(var):
        i = C.meta[q][0]
        if i in out and out[i].oran is not None and out[i].oran >= en[q]:
            out[i].cekme = max(out[i].cekme, float(salt[q]))
            continue
        t, k = np.unravel_index(int(R[:, q].argmax()), R[:, q].shape)
        tip, orgu, lam, (Ly, Lz, Lu, La) = bilgi[q]
        ust = Yp[q, k] / gp[q, k] / My_[0, q, k] >= Yn[q, k] / gn[q, k] / My_[1, q, k]
        a = (Nb if t == 0 else Nc)[q, k] / P[q, min(t, 1)]
        if t == 2:
            ad = "Kesme"
        else:
            e = float(m[q, k])
            eks = "Basınç (burkulma)" if t == 0 else "Çekme"
            ad = eks if a >= 3 * e else ("Eğilme" if a < 0.05 else eks + " + eğilme")
        x = Tahkik(float(en[q]), ad, s.birlesim[k][0], lam, (Ly, Lz, Lu if ust else La), float((Nb if t == 0 else -Nc)[q, k]) / 1e3, float((Yp if ust else Yn)[q, k]) / 1e6,
                   float(Mz[q, k]) / 1e6, float(P[q, min(t, 1)]) / 1e3, float(My_[0 if ust else 1, q, k] * (gp if ust else gn)[q, k]) / 1e6, max(float(salt[q]), out[i].cekme if i in out else 0.0), float(CB[0 if ust else 1, q, k]))
        out[i] = x
    for c in M.cubuklar.values():
        if c.id not in out:
            out[c.id] = Tahkik(None, "Hesaba girmedi (mesnete bağlı değil)" if c.id in M.bagsiz else "Kısa bağlantı parçası")
    _ince(M, h, s, boylar, B, out, Ne, x0, x1, Yp, Yn, Mz, Nb, Nc, np.maximum(np.abs(f[:, 2]) + ek[:, 2], np.abs(f[:, 8]) + ek[:, 8]), w[:, 2])
    # narinlik ve capraz notlari
    bas, panelli = defaultdict(float), {C.meta[q][0] for q in s.panel}
    for q in np.flatnonzero(var):
        i = C.meta[q][0]
        if Nb[q].max() > 1e3:
            bas[i] = max(bas[i], bilgi[q][2])
    for i, x in out.items():
        if x.oran is None:
            continue
        if bas[i] > celik.NARIN_BASINC:
            x.notlar.append(f"Basınç alıyor ama çok narin (λ = {bas[i]:.0f}, sınır 200).")
        if i in s.cekme:
            x.notlar.append("Yalnız çekmeye çalışan çapraz; basınçta sayılmadı.")
            e = ks[M.cubuklar[i].profil][0]
            t = (B.boy(i, M.cubuklar[i].L / 2)[1]) / (min(e.iy, e.iz) if not getattr(e, "imin", 0) else e.imin)
            if t > NARIN_CEKME:
                x.notlar.append(f"Çekme çaprazı çok narin (L/i = {t:.0f}, sınır 300; TBDY 9.7.4.3, ÇYTHYE 7.1.1).")
        if i in B.capraz and x.oran > 1 and x.neden.startswith("Basınç"):
            x.notlar.append(f"Basınçta burkulan çapraz. Yalnız çekmeye çalışacaksa yükün tamamı karşı çapraza kalır; çekme oranı bugünkü modelde {x.cekme:.2f}, yaklaşık iki katına çıkar. Yükler bölümündeki “X çaprazlar yalnız çekmeye çalışır” seçeneğiyle hesaplayabilirsiniz.")
        if getattr(M, "guse", {}).get(i):
            x.notlar.append("Uçtaki guse hesaba katıldı.")
        if i in panelli:
            x.notlar.append("Aşıklar arasında yandan eğilmeyi çatı panelinin taşıdığı kabul edildi.")
        km = s.kompozit.get(i)
        if km:
            if km.aktif:
                x.notlar.append(f"Stud'lu (kompozit) kiriş olarak hesaplandı: yarım açıklıkta {km.n} stud, etkileşim %{min(km.etkilesim, 1) * 100:.0f}, moment dayanımı {km.Md / 1e6:.0f} kNm.")
                if km.uymayan:
                    x.notlar.append("Stud'lar onaylı projede olduğu için sayıldı; yönetmeliğin tutmayan koşulları: " + "; ".join(km.uymayan) + ".")
            else:
                x.notlar.append("Stud'lar hesaba katılamadı: " + "; ".join(km.neden) + ".")
            if km.yapim > x.oran:
                x.oran, x.neden, x.birlesim, x.My = km.yapim, "Beton dökülürken eğilme (dikmesiz)", "Yapım aşaması", km.yapim * celik.egilme_y(ks[M.cubuklar[i].profil][0], celik.akma(M.cubuklar[i].malzeme, 10), 1.0) / 1e6
        elif x.oran > 1 and i in s.ust_tutulu and M.cubuklar[i].tur == "kiris":
            x.notlar.append("Çelik profil tek başına alındı. Betonla birlikte (kompozit) çalışma sayılmadı; bunun için kirişe kayma çivisi (stud) gerekir.")
        if boylar.get(i):
            x.notlar.append("Burkulma boyunu siz girdiniz.")
    return out, Ne


def _ince(M, h, s, boylar, B, out, Ne, x0, x1, Yp, Yn, Mz, Nb, Nc, V, wz):
    """Soguk sekillendirilmis C ve Z profil, TS EN 1993-1-3. Kaplamanin tuttugu asikta 10.1 (dis baslik tutulu, ic baslik serbest), digerinde 6.1 ve 6.2."""
    C, K, D = s.C, {}, {}
    cd = float(getattr(s, "cd", 0) or 0)
    for q, (i, a, b) in enumerate(C.meta):
        c = M.cubuklar[i]
        p = h.secs[c.profil]
        if p.get("type") not in ("C", "ZZ") or c.L < KISA or x1[q] - x0[q] < 1:
            continue
        if (c.profil, c.malzeme) not in K:
            H, Bf, t, A = (float(p.get(k) or 0) for k in ("HEIGHT", "WIDTH", "P_PLATE_THICKNESS", "P_CROSS_SECTION_AREA"))
            Fy = celik.akma(c.malzeme, t) if t else None
            K[c.profil, c.malzeme] = ((None, "Kesit ölçüleri Tekla'da eksik") if min(H, Bf, t, A) <= 0 else (None, f"Malzeme tanınmadı ({c.malzeme or 'boş'})") if not Fy
                                      else ince.kesit(H, Bf, max(ince.dudak(H, Bf, t, A), 0.0), t, Fy, z=p["type"] == "ZZ"))
        k, neden = K[c.profil, c.malzeme]
        if not k:
            out[i] = Tahkik(None, neden)
            continue
        el, tut = boylar.get(i, {}), i in s.ust_tutulu
        if k.z and not tut:
            out[i] = Tahkik(None, "Z aşık yalnız çatı kaplaması tutuyorsa kontrol edilir (TS EN 1993-1-3 6.2.4(2))")
            continue
        Ly, Lz, Lu, La = B.boy(i, (a + b) / 2)
        Ly, Lz, Lu, La = el.get("y") or Ly, el.get("z") or Lz, el.get("b") or Lu, el.get("b") or La
        an = (id(k), tut, round(Ly), round(Lz), round(Lu), round(La))
        if an not in D:
            if tut:
                sb = ince.serbest_baslik(k, cd)
                D[an] = (ince.eksen_y(k, Ly), 0.0, 0.0, sb, *ince.kaldirma(k, sb, La), *ince.kaldirma(k, sb, La, True))
            else:
                D[an] = (ince.basinc(k, Ly, Lz, max(Lu, La)), ince.egilme_serbest(k, Lu, True), ince.egilme_serbest(k, La, True), None, 1.0, 1.0, 1.0, 1.0)
        Pc, Mu, Ma, sb, x, kr, xa, kra = D[an]
        f = ince.FI * k.fy
        Mc, Mcz, Pt, Vd = f * k.Weff, f * k.Wz * k.Aeff / k.A, f * k.A, ince.kesme(k)
        yp, yn, nb, nc, v = Yp[q], Yn[q], Nb[q], Nc[q], V[q] / Vd
        pan = tut and bool(s.panel)                          # cati paneli makasi yandan tutuyorsa asigin yandan egilmesini de o tasir
        mz = (Mz[q] * (not pan) + nb * k.eN) / Mcz
        ykes = np.where(v > 0.5, (2 * v - 1) ** 2, 0.0)        # 6.1.10; baslik payi (Mf/Mpl) sayilmaz, guvenli taraf
        cek = nc / Pt + np.maximum(yp, yn) / Mc + mz + ykes
        if tut:
            # serbest baslik cekmedeyken yanal moment sayilmaz (10.1.4.1(5)); ters momentin payi oraninda alinir
            qh = np.where(wz[q] > 0, sb.kh, -sb.kh0) * wz[q] * np.minimum(yn / np.maximum(yp, 1.0), 1.0) * La**2 / 8 * np.where(wz[q] > 0, kr, kra) / sb.W / f    # Denk. 10.4, 10.5
            yukari = np.maximum(yn / Mc / np.where(wz[q] > 0, x, xa) + nb / (f * k.Aeff) / x, 0) + qh + mz                     # Denk. 10.7
            asagi = yp / Mc + nb / np.minimum(Pc, x * f * k.Aeff) + mz
            R = np.stack([asagi, np.where(yn > 0, yukari, 0.0), cek, v])
            ad = ("Eğilme", "Serbest başlık burkulması", "Eğilme + çekme", "Kesme")
        else:
            bas = lambda m, Mb: ((nb / Pc) ** 0.8 + (m / Mb + mz) ** 0.8) ** 1.25 + ykes    # Denk. 6.36
            R = np.stack([bas(yp, Mu), bas(yn, Ma), cek, v])
            ad = ("Yanal burulmalı burkulma", "Yanal burulmalı burkulma", "Eğilme + çekme", "Kesme")
        t, j = np.unravel_index(int(R.argmax()), R.shape)
        o = float(R[t, j])
        n = max((float(nb[u] / Pc), s.birlesim[u][0], float(nb[u])) for u in [int(nb.argmax())])
        if i not in Ne or n[0] > Ne[i][0]:
            Ne[i] = n
        if out.get(i) and out[i].oran is not None and out[i].oran >= o:
            continue
        ust = yp[j] >= yn[j]
        Md = Mc if t == 2 or tut and t != 1 else Mc * (x if wz[q, j] > 0 else xa) if tut else Mu if ust else Ma
        out[i] = Tahkik(o, "Eğilme" if t == 2 and nc[j] < 0.05 * Pt or tut and t == 0 else ad[t], s.birlesim[j][0], La / sb.i if tut else Lz / float(np.sqrt(k.Iz / k.A)), (Ly, 1.0 if tut else Lz, 1.0 if tut and ust else Lu if ust else La),
                        float(-nc[j] if t == 2 or nc[j] > nb[j] else nb[j]) / 1e3, float(yp[j] if ust else yn[j]) / 1e6, 0.0 if pan else float(Mz[q, j]) / 1e6, float(Pt if t == 2 else Pc) / 1e3, Md / 1e6, float((nc / Pt).max()))
        n = [f"TS EN 1993-1-3 ile kontrol edildi (etkin kesit: W {k.Weff / 1e3:.1f} cm³, brüt {k.Wy / 1e3:.1f})."]
        if tut:
            n.append("Kaplama dış başlığı tutuyor kabul edildi. " + (f"Dönme rijitliği {cd:.0f} Nm/m/rad alındı." if cd else "Dönme rijitliği girilmediği için 0 alındı; rüzgâr emmesinde güvenli taraftadır."))
        if pan:
            n.append("Yandan eğilmeyi çatı panelinin taşıdığı kabul edildi.")
        out[i].notlar = n
