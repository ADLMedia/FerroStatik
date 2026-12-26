"""Fiziksel (Tekla) modelden hesap modeli kurar.

Fikir: cubuk olmayan parcalar (levha, somun, ankraj, kosebent...) kaynak/civata/makro ile
birbirine baglanir; her bagli kume bir BIRLESIM'dir ve dokundugu cubuklari birbirine baglar.
Cubuk ekseni yerinden oynatilmaz: eksenler bulusmuyorsa aradaki kacikliik rijit kol olarak yazilir.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np

from .oku import Ham

DEGIL = re.compile(r"poly|poli|wood|ahsap|timber|beton|concrete|zero|insul|glass|cam|rockwool|eps|pir|pur|^c\d\d", re.I)   # tasiyici celik olmayan malzeme
ASIK_AD = re.compile(r"a[sş][iı]k|purlin|ku[sş]ak|girt|side ?rail", re.I)
KAPLAMA = "Kaplama / panel (taşıyıcı değil)"
CUBUK_TIPI = {"I", "U", "L", "M", "RO", "C", "T", "Z", "ZZ", "RU", "W"}


@dataclass
class Cubuk:
    id: str
    ad: str
    profil: str
    malzeme: str
    a: np.ndarray
    b: np.ndarray
    yerel: np.ndarray            # kesit yuksekligi yonu (birim)
    tur: str = ""
    uc: list = field(default_factory=lambda: ["bos", "bos"])   # rijit | mafsal | mesnet | bos
    uc_neden: list = field(default_factory=lambda: ["", ""])
    dugum: list = field(default_factory=list)                  # [(eksen boyunca mm, dugum no)]
    tekla: str = ""              # programda baska profil denendiyse Tekla'daki profil

    @property
    def asil(self):
        return self.tekla or self.profil

    @property
    def L(self):
        return float(np.linalg.norm(self.b - self.a))

    @property
    def yon(self):
        return (self.b - self.a) / self.L


@dataclass
class Birlesim:
    no: int
    cubuklar: list
    yer: np.ndarray
    parcalar: list
    makrolar: list
    civata: int = 0
    ankraj: bool = False


@dataclass
class Sorun:
    tur: str
    seviye: str      # 'hata' | 'soru' | 'bilgi'
    metin: str
    parcalar: list
    yer: np.ndarray


@dataclass
class Model:
    cubuklar: dict
    dugumler: np.ndarray
    kollar: list                 # rijit kol: (dugum, dugum)
    mesnetler: dict              # dugum -> 'ankastre' | 'mafsal'
    birlesimler: list
    sorunlar: list
    haric: dict                  # parca id -> neden
    bagsiz: set = field(default_factory=set)                   # mesnete ulasmayan cubuklar; analize girmez

    def elemanlar(self):
        """(cubuk id, dugum i, dugum j) - cubuk her dugumde bolunmus."""
        for c in self.cubuklar.values():
            for (s, i), (t, j) in zip(c.dugum, c.dugum[1:]):
                yield c.id, i, j

    def ozet(self):
        return {"cubuk": len(self.cubuklar), "dugum": len(self.dugumler), "eleman": sum(1 for _ in self.elemanlar()),
                "rijit_kol": len(self.kollar), "mesnet": len(self.mesnetler), "birlesim": len(self.birlesimler),
                "tur": dict(Counter(c.tur for c in self.cubuklar.values())),
                "uc": dict(Counter(u for c in self.cubuklar.values() for u in c.uc)),
                "sorun": dict(Counter(s.tur for s in self.sorunlar))}


class _Kume:
    def __init__(self):
        self.p = {}

    def bul(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def birles(self, a, b):
        self.p[self.bul(a)] = self.bul(b)


def _cubuk_mu(h: Ham, r) -> tuple[bool, str]:
    s = h.secs.get(r["p"], {})
    if s.get("type") not in CUBUK_TIPI or len(r["cl"]) < 2:
        return False, ""
    if _ankraj(h, r):
        return False, ""
    if DEGIL.search(r["m"]) or r["p"].upper().startswith("PNL"):
        return False, KAPLAMA
    boy, yuk = math.dist(r["cl"][0], r["cl"][-1]), max(s.get("HEIGHT", 0), s.get("WIDTH", 0), 1)
    f = h.comps.get(r["fc"])
    if f and f["t"] in ("Connection", "Detail", "Seam"):
        if boy > max(1500, 6 * yuk) and s.get("type") != "RU":
            return True, ""                                # makronun koydugu uzun profil (mahya dikmesi vb.) gercek cubuktur
        return False, ""                                   # makronun kendi parcasi (ankraj, kosebent...)
    if f or r["fc"]:
        return False, "Hazır bileşenin (merdiven vb.) parçası"
    if boy < (1.6 if s.get("type") == "L" else 1.0) * yuk or boy < 100:
        return False, ""                                   # kisa kosebent/boru: baglanti parcasi gibi davranir
    return True, ""


def _tur(c: Cubuk, tip: str) -> str:
    z = abs(c.yon[2])
    if tip in ("C", "Z", "ZZ"):
        return "asik"
    if z > 0.94:
        return "dikme" if tip in ("M", "RO", "L") else "kolon"
    if tip in ("M", "RO", "L", "RU"):
        return "capraz" if z > 0.25 else "boru"
    return "kiris" if z < 0.02 else ("makas" if z < 0.7 else "capraz")


def _yakin(p, u, q, v):
    """p+s*u ile q+t*v dogrularinin en yakin noktalari (s, t). Paralelse None."""
    b, w = float(u @ v), p - q
    d = 1 - b * b
    if d < 0.01:
        return None
    k, e = float(u @ w), float(v @ w)
    return (b * e - k) / d, (e - b * k) / d


def _kutular(h, C):
    """Cubuklarin kendi eksenlerindeki kutulari: id -> (R, lo, hi)."""
    out = {}
    for i, c in C.items():
        v = np.array([p for f in h.parts[i]["f"] for l in f for p in l], float)
        z = c.yerel - (c.yerel @ c.yon) * c.yon
        z /= np.linalg.norm(z)
        R = np.array([c.yon, z, np.cross(c.yon, z)])
        w = (v if len(v) else np.array([c.a, c.b])) @ R.T
        out[i] = (R, w.min(0), w.max(0), v)
    return out


def _degenler(h, C, KU, kim, pay=2.0):
    """Kaynagi/civatasi cizilmemis ama cubuga degen levha ve kisa parcalar: [(cubuk, parca, nokta)]."""
    P = h.parts
    L = [i for i in P if i not in C and P[i]["f"] and not DEGIL.search(P[i]["m"]) and not P[i]["p"].upper().startswith("PNL") and not _ankraj(h, P[i])]
    if not L:
        return []
    lo, hi = np.array([P[i]["min"] for i in L]), np.array([P[i]["max"] for i in L])
    V = {}
    out = []
    for i in kim:
        c, r = C[i], P[i]
        R, a, b, v = KU[i]
        for q in np.flatnonzero((lo <= np.array(r["max"]) + pay).all(1) & (hi >= np.array(r["min"]) - pay).all(1)):
            j = L[q]
            if j not in V:
                V[j] = np.array([p for f in P[j]["f"] for l in f for p in l], float), _levha_normal(P[j])
            w, n = V[j]
            u = w @ R.T
            ulo, uhi = u.min(0), u.max(0)
            if (ulo > b + pay).any() or (uhi < a - pay).any():
                continue
            d, e = w @ n, v @ n                              # levhanin kendi normalinde de degmeli
            if d.min() > e.max() + pay or d.max() < e.min() - pay:
                continue
            s = (max(a[0], ulo[0]) + min(b[0], uhi[0])) / 2 - c.a @ c.yon
            out.append((i, j, c.a + s * c.yon))
    return out


def kur(h: Ham, birlestir=30.0) -> Model:
    P, S = h.parts, h.secs
    C: dict[str, Cubuk] = {}
    haric, sorunlar = {}, []
    for i, r in P.items():
        ok, neden = _cubuk_mu(h, r)
        if ok:
            a, b = np.array(r["cl"][0], float), np.array(r["cl"][-1], float)
            c = Cubuk(i, r["n"], r["p"], r["m"], a, b, np.array(r["ay"], float))
            c.tur = _tur(c, S[r["p"]]["type"])
            C[i] = c
        elif neden:
            haric[i] = neden

    _kusak_ayir(C)
    KU = _kutular(h, C)
    # sirt sirta profillerde (kosebent, U) kaynak cogu zaman yalniz birine cizilir; degen guseye ikisi de bagli sayilir
    ilk = _degenler(h, C, KU, [i for i, c in C.items() if S[c.profil]["type"] in ("L", "U")])
    # --- birlesim kumeleri (cubuklarin icinden gecilmez)
    K, dokun, civ = _Kume(), defaultdict(set), defaultdict(list)
    temas = defaultdict(list)                                # (kume ogesi, cubuk) -> temas noktalari

    def merkez(i):
        return (np.array(P[i]["min"]) + np.array(P[i]["max"])) / 2

    def bagla(oge, ids, noktalar):
        K.bul(oge)
        for i in ids:
            if i in C:
                dokun[oge].add(i)
                temas[oge, i] += noktalar
            elif i in P and i not in haric:
                K.birles(oge, i)

    # icinde uzun cubuk olan makro tek dugum degildir: yalniz kendi kaynak/civatalariyla baglanir
    uzun = {P[i]["fc"] for i in C if P[i]["fc"]}
    for n, b in enumerate(h.bolts):
        ids = [i for i in dict.fromkeys(b["parts"]) if i in P]
        nk = [np.array(q, float) for q in b["pos"]]
        if len(ids) < 2 and not b["fc"]:
            continue
        bagla(("b", n), ids, nk)
        civ["b", n] = b
        if b["fc"] in h.comps and h.comps[b["fc"]]["t"] != "Component" and b["fc"] not in uzun:
            K.birles(("b", n), ("m", b["fc"]))
    for n, w in enumerate(h.welds):
        ids = [i for i in (w["a"], w["b"]) if i in P]
        if len(ids) < 2 or ids[0] == ids[1]:
            continue
        kucuk = min(ids, key=lambda i: math.dist(P[i]["min"], P[i]["max"]))
        if all(i in C for i in ids):                         # cubuk cubuga kaynak: yer = kucugun yakin ucu
            k, d = C[kucuk], C[[i for i in ids if i != kucuk][0]]
            o = min((k.a, k.b), key=lambda q: np.linalg.norm(q - d.a - np.clip((q - d.a) @ d.yon, 0, d.L) * d.yon))
            r = _yakin(k.a, k.yon, d.a, d.yon)
            if r is not None and 0.1 * k.L < r[0] < 0.9 * k.L and 0.1 * d.L < r[1] < 0.9 * d.L:   # ikisi de acikliklarinda kesisiyor (X capraz)
                p, q = k.a + r[0] * k.yon, d.a + r[1] * d.yon
                if np.linalg.norm(p - q) <= sum(max(S[c.profil].get("HEIGHT", 0), S[c.profil].get("WIDTH", 0)) for c in (k, d)) / 2 + 30:
                    o = (p + q) / 2
        elif kucuk in C:                                     # kisa cubuk buyuk levhaya: yer = ikisinin ust uste geldigi bolge
            d = P[[i for i in ids if i != kucuk][0]]
            o = (np.maximum(P[kucuk]["min"], d["min"]) + np.minimum(P[kucuk]["max"], d["max"])) / 2
        else:
            o = merkez(kucuk)
        bagla(("w", n), ids, [o])
    bilinen = defaultdict(set)
    for w in h.welds:
        bilinen[w["a"]].add(w["b"])
        bilinen[w["b"]].add(w["a"])
    for b in h.bolts:
        for i in b["parts"]:
            bilinen[i] |= set(b["parts"])
    varsay = set()
    for n, (i, j, o) in enumerate(ilk):
        if j not in bilinen[i]:
            bagla(("t", n), [i, j], [o])
            varsay.add(i)
    for i, m in h.comps.items():
        if m["t"] == "Component" or i in uzun:
            continue
        oge = ("m", i)
        K.bul(oge)
        for j in [m["pri"], *m["sec"]]:
            if j in C:
                dokun[oge].add(j)
    for i, r in P.items():
        if i not in C and i not in haric and r["fc"] not in uzun and h.comps.get(r["fc"], {}).get("t") not in (None, "Component"):
            K.birles(i, ("m", r["fc"]))

    grup = defaultdict(list)
    for x in list(K.p):
        grup[K.bul(x)].append(x)
    J: list[Birlesim] = []
    temas_j = []
    for uye in grup.values():
        cs = set().union(*(dokun[x] for x in uye if x in dokun)) if uye else set()
        if not cs:
            continue
        nk = defaultdict(list)
        for x in uye:
            for c in dokun.get(x, ()):
                nk[c] += temas.get((x, c), [])
        parca = [x for x in uye if isinstance(x, str)]
        hepsi = [q for v in nk.values() for q in v] or [merkez(x) for x in parca]
        if not hepsi:
            continue
        mk = [x[1] for x in uye if x[0] == "m" and not isinstance(x, str)]
        ank = any(_ankraj(h, P[x]) for x in parca)
        J.append(Birlesim(len(J), sorted(cs), np.mean(hepsi, 0), parca, mk,
                          sum(len(civ[x]["pos"]) for x in uye if x in civ), ank))
        temas_j.append(nk)

    # --- dugumler
    D: list[np.ndarray] = []
    kol: list[tuple[int, int]] = []
    ek: dict[str, list] = {i: [] for i in C}                 # cubuk -> [(s, dugum)]
    mesnet: dict[int, str] = {}

    def dugum_ekle(p):
        D.append(np.asarray(p, float))
        return len(D) - 1

    def ustunde(c: Cubuk, s):
        """Cubugun s konumundaki dugum; yakinda varsa onu kullanir."""
        for t, n in ek[c.id]:
            if abs(t - s) <= birlestir:
                return n
        n = dugum_ekle(c.a + s * c.yon)
        ek[c.id].append((s, n))
        return n

    def yuk(c):
        s = S[c.profil]
        return max(s.get("HEIGHT", 0), s.get("WIDTH", 0))

    for j, nk in zip(J, temas_j):
        cs = [C[i] for i in j.cubuklar]
        yer = {c.id: (np.mean(nk[c.id], 0) if nk.get(c.id) else j.yer) for c in cs}
        s0 = {c.id: float((yer[c.id] - c.a) @ c.yon) for c in cs}
        for c in cs:
            s0[c.id] = min(max(s0[c.id], 0.0), c.L)
        # uca mi bagli? temas noktasi uca, (birlesimin boyu kadar) yakin olmali
        def uc(c):
            s = s0[c.id]
            pay = min(max(2.0 * yuk(c), 400.0), 0.3 * c.L)
            return 0 if s <= pay else (1 if c.L - s <= pay else None)
        ucl = {c.id: uc(c) for c in cs}
        if j.ankraj or (len(cs) == 1 and _taban_mi(h, j)):
            for c in cs:
                if ucl[c.id] is not None and c.tur in ("kolon", "dikme"):
                    n = ustunde(c, 0.0 if ucl[c.id] == 0 else c.L)
                    mesnet.setdefault(n, "ankastre")
                    c.uc[ucl[c.id]] = "mesnet"
        if len(cs) == 1:
            j.no = -1 if not j.ankraj and not _taban_mi(h, j) else j.no
            continue
        # ana cubuk: asik baska cubugu tasimaz; once icinden gecilen, sonra digerinin alin levhasini tasiyan, sonra kesiti buyuk olan
        tasir = _tasiyan(h, j, C)
        ana = max(cs, key=lambda c: (c.tur != "asik", ucl[c.id] is None, c.id in tasir, S[c.profil].get("P_MOMENT_OF_INERTIA_X", 0) or yuk(c), c.L, c.id))
        for c in sorted((c for c in cs if c is not ana), key=lambda c: c.id):
            r = _yakin(c.a, c.yon, ana.a, ana.yon)
            boyu = [float((q - c.a) @ c.yon) for q in nk.get(c.id, ())]
            if r is None and boyu and max(boyu) - min(boyu) > 600:   # yan yana boydan boya bagli profiller: tek nokta degil, iki uctan bagli
                for s in (min(boyu), max(boyu)):
                    n1 = ustunde(ana, min(max(float((c.a + s * c.yon - ana.a) @ ana.yon), 0.0), ana.L))
                    n2 = ustunde(c, min(max(s, 0.0), c.L))
                    if n1 != n2:
                        kol.append((n1, n2))
                for u in (c, ana):
                    for k, v in ((0, min(boyu)), (1, c.L - max(boyu))):
                        if v < 500 and u.uc[k if u is c or u.yon @ c.yon > 0 else 1 - k] == "bos":
                            u.uc[k if u is c or u.yon @ c.yon > 0 else 1 - k] = "rijit"
                continue
            sc = s0[c.id] if ucl[c.id] is None else (0.0 if ucl[c.id] == 0 else c.L)
            sa = float((c.a + sc * c.yon - ana.a) @ ana.yon)
            if r is not None:
                pay = max(3.0 * yuk(ana), 3.0 * yuk(c), 600.0)
                if abs(r[0] - sc) <= pay and abs(r[1] - s0[ana.id]) <= pay + 400:
                    sa = r[1]
                    if ucl[c.id] is not None or 0 <= r[0] <= c.L:
                        sc = r[0]
            if ucl[ana.id] is None:
                sa = min(max(sa, 0.0), ana.L)
            elif abs(sa - (0.0 if ucl[ana.id] == 0 else ana.L)) > 1500:
                sa = s0[ana.id]
            n1, n2 = ustunde(ana, sa), ustunde(c, sc)
            if n1 != n2:
                kol.append((n1, n2))
            if ucl[c.id] is not None and c.uc[ucl[c.id]] in ("bos", "mafsal"):
                c.uc[ucl[c.id]], c.uc_neden[ucl[c.id]] = _uc_tipi(h, j, c, ucl[c.id], C)
        if ucl[ana.id] is not None and ana.uc[ucl[ana.id]] == "bos":
            # ana cubugun kendisi de ucta: diger ucun tipi ne ise dugumde sureklilik ona birakilir
            ana.uc[ucl[ana.id]], ana.uc_neden[ucl[ana.id]] = "rijit", "Düğümün ana çubuğu"

    # ortak uclarda cakisan dugumleri birlestir (kol boyu ~0)
    U = _Kume()
    for a, b in kol:
        if np.linalg.norm(D[a] - D[b]) < 1.0:
            U.birles(a, b)
    # serbest uclar
    for c in C.values():
        ss = [s for s, _ in ek[c.id]]
        for k, s in ((0, 0.0), (1, c.L)):
            if not ss or (min(ss) > birlestir if k == 0 else max(ss) < c.L - birlestir):
                pay = min(ss, default=9e9) if k == 0 else c.L - max(ss, default=-9e9)
                if c.uc[k] in ("rijit", "mafsal", "mesnet") or 0 <= pay <= 2.0 * yuk(c):
                    continue                                  # birlesim payi kadar cikinti; ayri eleman acma
                ek[c.id].append((s, dugum_ekle(c.a + s * c.yon)))
    yeni, no = {}, {}
    nokta = []
    for i in range(len(D)):
        k = U.bul(i)
        if k not in no:
            no[k] = len(nokta)
            nokta.append(D[k])
        yeni[i] = no[k]
    for c in C.values():
        d, on = [], None
        for s, n in sorted(ek[c.id]):
            if yeni[n] != on:
                d.append((s, yeni[n]))
                on = yeni[n]
        c.dugum = d
    kol2 = sorted({tuple(sorted((yeni[a], yeni[b]))) for a, b in kol if yeni[a] != yeni[b]})
    # butunuyle tek bir dugumun icinde kalan kisa parcalar (baslik takviyesi vb.) cubuk sayilmaz
    for i in [i for i, c in C.items() if len(c.dugum) < 2 and c.uc == ["bos", "bos"] and c.L < 1000 and any(i in j.cubuklar for j in J)]:
        del C[i]
    for j in J:
        j.cubuklar = [i for i in j.cubuklar if i in C]
    if varsay & set(C):
        sorunlar.append(Sorun("Kaynağı çizilmemiş", "bilgi", f"{len(varsay & set(C))} çubukta kaynak/cıvata çizilmemiş ama parçaya değiyor; bağlı kabul edildi", sorted(varsay & set(C)), C[min(varsay & set(C))].a))
    M = Model(C, np.array(nokta).reshape(-1, 3), kol2, {yeni[n]: t for n, t in mesnet.items()}, [j for j in J if j.no >= 0], sorunlar, haric)
    _denetle(h, M)
    return M


def _kusak_ayir(C):
    """Adi asik/kusak olan yatay cubuklar; ust uste dizilenler cephe kusagidir."""
    A = [c for c in C.values() if (c.tur == "asik" or ASIK_AD.search(c.ad)) and abs(c.yon[2]) < 0.35]
    if not A:
        return
    O = np.array([(c.a + c.b) / 2 for c in A])
    Y = np.array([c.yon for c in A])
    L = np.array([c.L for c in A])
    for k, c in enumerate(A):
        c.tur = "asik"
        w = O - O[k]
        x = w @ c.yon
        yan = np.linalg.norm((w - x[:, None] * c.yon)[:, :2], axis=1)
        if ((np.abs(Y @ c.yon) > 0.98) & (np.abs(x) < (L + c.L) / 2 - 100) & (yan < 60) & (np.abs(w[:, 2]) > 300) & (np.abs(w[:, 2]) < 4000)).any():
            c.tur = "kusak"


def _ankraj(h, r):
    ad = r["n"].upper()
    if h.secs.get(r["p"], {}).get("type") != "RU":
        return False
    return "ANCHOR" in ad or "ANKRAJ" in ad or (100 < r["len"] < 1500 and abs(r["ax"][2]) > 0.9)


def _taban_mi(h, j):
    return any("BASE" in h.parts[x]["n"].upper() or "TABAN" in h.parts[x]["n"].upper() for x in j.parcalar)


def _uc_tipi(h: Ham, j: Birlesim, c: Cubuk, k: int, C):
    """Birlesimin seklinden rijit/mafsal ONERISI. Karar kullanicinindir."""
    s, r = h.secs[c.profil], h.parts[c.id]
    H = s.get("HEIGHT", 0) or 1
    uc = c.a if k == 0 else c.b
    ids = {c.id}
    kayn = {w["b"] if w["a"] == c.id else w["a"] for w in _kaynak(h).get(c.id, ())}
    if s.get("type") in ("C", "Z", "ZZ"):
        return "mafsal", "Aşık bağlantısı"
    dogrudan = [i for i in kayn if i in C and i in j.cubuklar]
    if c.tur == "kusak":
        return "mafsal", "Cephe kuşağı bağlantısı"
    if s.get("type") == "L":
        return "mafsal", "Köşebent guseye bağlı"
    if s.get("type") in ("M", "RO"):
        if dogrudan:
            return "rijit", "Boru doğrudan kaynaklı"
        return "mafsal", "Levha/bayrakla bağlı boru"
    if dogrudan:
        return "rijit", "Doğrudan kaynaklı"
    yon_h = c.yerel
    alin = None
    for i in kayn & set(j.parcalar):
        q = h.parts[i]
        n = _levha_normal(q)
        if n is None or abs(n @ c.yon) < 0.85:
            continue
        v = np.array([p for f in q["f"] for l in f for p in l])
        if np.abs((v.mean(0) - uc) @ c.yon) > 1.5 * H + 300:
            continue
        boy = np.ptp(v @ yon_h)
        if alin is None or boy > alin[1]:
            alin = (i, boy)
    if alin:
        bz = [np.array(p) @ yon_h for b in h.bolts if alin[0] in b["parts"] for p in b["pos"]]
        if bz and np.ptp(bz) >= 0.6 * H and alin[1] >= 0.9 * H:
            return "rijit", "Alın levhası profil boyunca cıvatalı"
        if bz:
            return "mafsal", "Kısa alın levhası"
        return "soru", "Alın levhası var, cıvatası bulunamadı"
    if any(c.id in b["parts"] for b in _civata(h).get(c.id, ())):
        return "mafsal", "Gövdeden cıvatalı"
    return "soru", "Bağlantı şekli anlaşılamadı"


def _tasiyan(h: Ham, j: Birlesim, C):
    """Baska bir cubuga kaynakli alin levhasinin dogrudan civatalandigi cubuklar."""
    out, par = set(), set(j.parcalar)
    for d in j.cubuklar:
        for w in _kaynak(h).get(d, ()):
            q = w["b"] if w["a"] == d else w["a"]
            if q not in par or (n := _levha_normal(h.parts[q])) is None or abs(n @ C[d].yon) < 0.85:
                continue
            for b in _civata(h).get(q, ()):
                out |= {i for i in b["parts"] if i in j.cubuklar and i != d}
    return out


def _kaynak(h):
    if not hasattr(h, "_kw"):
        h._kw = defaultdict(list)
        for w in h.welds:
            h._kw[w["a"]].append(w)
            h._kw[w["b"]].append(w)
    return h._kw


def _civata(h):
    if not hasattr(h, "_cv"):
        h._cv = defaultdict(list)
        for b in h.bolts:
            for i in b["parts"]:
                h._cv[i].append(b)
    return h._cv


def _levha_normal(r):
    """Levhanin en buyuk yuzunun normali."""
    en, alan = None, 0.0
    for f in r["f"]:
        v = np.array(f[0], float)
        n = np.cross(v - v[0], np.roll(v, -1, 0) - v[0]).sum(0)
        a = np.linalg.norm(n)
        if a > alan:
            en, alan = n / a, a
    return en


def _denetle(h: Ham, M: Model):
    ekle = lambda *a: M.sorunlar.append(Sorun(*a))
    etiket = lambda c: f"{c.ad or 'Adsız'} {c.profil}"
    # ada (mesnete ulasmayan) parcalar
    U = _Kume()
    for i in range(len(M.dugumler)):
        U.bul(i)
    for _, i, j in M.elemanlar():
        U.birles(i, j)
    for a, b in M.kollar:
        U.birles(a, b)
    ana = {U.bul(n) for n in M.mesnetler}
    ada = defaultdict(list)
    M.bagsiz = set()
    for c in M.cubuklar.values():
        if len(c.dugum) < 2:
            ekle("Kopuk çubuk", "hata", f"{etiket(c)}: iki ucu hesap modelinde kurulamadı", [c.id], (c.a + c.b) / 2)
        elif U.bul(c.dugum[0][1]) not in ana:
            ada[U.bul(c.dugum[0][1])].append(c)
    for cs in ada.values():
        M.bagsiz |= {c.id for c in cs}
        ekle("Mesnete bağlı değil", "hata", f"{len(cs)} çubuk taşıyıcıya bağlanmıyor: " + ", ".join(sorted({etiket(c) for c in cs})[:4]),
             [c.id for c in cs], np.mean([(c.a + c.b) / 2 for c in cs], 0))
    for c in M.cubuklar.values():
        for k in (0, 1):
            p = c.a if k == 0 else c.b
            if c.uc[k] == "soru":
                c.uc[k] = "mafsal"
                ekle("Rijit mi mafsal mı?", "soru", f"{etiket(c)}: {c.uc_neden[k]}. Şimdilik mafsal alındı.", [c.id], p)
            elif c.uc[k] == "bos":
                if c.tur in ("kolon",) and p[2] <= min(c.a[2], c.b[2]) + 1:
                    ekle("Kolon altı boşta", "hata", f"{etiket(c)}: altında taban plakası veya bağlantı yok", [c.id], p)
                else:
                    ekle("Serbest uç", "bilgi" if c.tur in ("asik", "kiris", "makas", "kolon", "dikme") else "soru",
                         f"{etiket(c)}: ucu hiçbir şeye bağlı değil (konsol olabilir)", [c.id], p)
    for a, b in M.kollar:
        d = float(np.linalg.norm(M.dugumler[a] - M.dugumler[b]))
        if d > 400:
            cs = [c for c in M.cubuklar.values() if any(n in (a, b) for _, n in c.dugum)]
            ekle("Büyük kaçıklık", "soru", f"Eksenler arası {d:.0f} mm: " + ", ".join(sorted({etiket(c) for c in cs})[:3]), [c.id for c in cs], M.dugumler[a])
    for m in h.comps.values():
        if m["st"] and m["st"] not in ("STATUS_OK", "OK"):
            i = m["pri"]
            if i in h.parts:
                ekle("Hatalı makro", "soru", f"{m['n']} ({m['no']}) Tekla'da uyarı veriyor", [i], (np.array(h.parts[i]["min"]) + np.array(h.parts[i]["max"])) / 2)
    grp = defaultdict(list)
    for i, n in M.haric.items():
        grp[n, h.parts[i]["fc"]].append(i)
    for (n, _), ids in grp.items():
        p = np.mean([h.parts[i]["min"] for i in ids], 0)
        ekle("Hesaba katılmadı", "bilgi", f"{len(ids)} parça: {n}", ids, p)
    if not M.mesnetler:
        ekle("Mesnet yok", "hata", "Taban plakası/ankraj bulunamadı; mesnetleri elle seçin", [], np.zeros(3))
    M.sorunlar.sort(key=lambda s: (("hata", "soru", "bilgi").index(s.seviye), s.tur))
