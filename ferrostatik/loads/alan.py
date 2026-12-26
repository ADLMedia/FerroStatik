"""Yuk bolgelerini (cati, kat, cephe) bulur; alan yukunu tasiyan cubuklara etki genisligiyle dagitir."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np

from ..model.kur import KAPLAMA

EN_BUYUK = {"cati": 3500.0, "kat": 4000.0, "cephe": 9000.0}   # bundan genis bosluk (delik, merdiven) yuklenmez


@dataclass
class Bolge:
    ad: str                      # 'cati', 'kat1', 'cephe-X' ...
    tur: str
    baslik: str
    cubuklar: list
    yon: np.ndarray | None = None                            # cephe dis normali
    kot: float = 0.0
    pay: dict = field(default_factory=dict)                  # cubuk -> [(s0, s1, plan genislik, gercek genislik, normal)]
    yan: dict = field(default_factory=dict)                  # cubuk -> [(serit ortasi, dik yon, arti genislik, eksi genislik)], pay ile ayni sirada
    alan: float = 0.0                                        # m2 (plan / cephe alani)
    alan_gercek: float = 0.0
    kusak: Bolge | None = None                               # cephe: kaplamayi tasiyan yatay kusaklar


def bolgeler(M, h):
    C = list(M.cubuklar.values())
    out = []
    asik = [c for c in C if c.tur == "asik" and abs(c.yon[2]) < 0.7]
    if not asik:                                             # asiksiz cati: en ust egimli/yatay kirisler
        ust = max((c.a[2] + c.b[2] for c in C if c.tur in ("makas", "kiris")), default=0) / 2
        asik = [c for c in C if c.tur == "makas" and c.L > 1500 and (c.a[2] + c.b[2]) / 2 > ust - 3000]
        asik = asik if len(asik) > 1 else []
    if asik:
        out.append(Bolge("cati", "cati", "Çatı", [c.id for c in asik]))
    # katlar: yatay kirisler, ayni kot
    kir = sorted((c for c in C if c.tur == "kiris" and c.L > 1000 and "bos" not in c.uc), key=lambda c: c.a[2])
    grup = []
    for c in kir:
        if grup and c.a[2] - grup[-1][-1].a[2] < 400:
            grup[-1].append(c)
        else:
            grup.append([c])
    n = 0
    for g in grup:
        # tasiyici dogrultu: iki ucu mafsalli (tali) kirislerin cogunlukta oldugu dogrultu
        d = defaultdict(list)
        for c in g:
            d[round(np.degrees(np.arctan2(c.yon[1], c.yon[0])) / 10) % 18].append(c)
        if sum(len(v) for v in d.values()) < 4:
            continue
        k = max(d, key=lambda q: (sum(c.L for c in d[q] if c.uc == ["mafsal", "mafsal"]), len(d[q])))
        z = float(np.median([c.a[2] for c in g]))
        b = Bolge("", "kat", "", [c.id for c in d[k]], kot=z)
        _dagit(M, b)
        if b.alan < 6:
            continue
        n += 1
        b.ad, b.baslik = f"kat{n}", f"Kat döşemesi (+{z / 1000:.2f})"
        b.tum = [c.id for c in g]
        out.append(b)
    out += _tavanlar(M, h, out)
    # cepheler: dis hattaki yere basan kolonlar
    kol = [c for c in C if c.tur == "kolon"]
    yer = [c for c in kol if "mesnet" in c.uc]
    if len(yer) >= 4:
        for ad, e, s in (("-X", 0, -1), ("+X", 0, 1), ("-Y", 1, -1), ("+Y", 1, 1)):
            u = max(s * c.a[e] for c in yer)
            cs = [c.id for c in kol if u - 600 <= s * (c.a[e] + c.b[e]) / 2 <= u + 600]
            if len(cs) > 1:
                v = np.zeros(3)
                v[e] = s
                b = Bolge("cephe" + ad, "cephe", f"{ad} cephesi", cs, yon=v)
                k = [c.id for c in C if c.tur == "kusak" and abs(c.yon[2]) < 0.1 and abs(c.yon[e]) < 0.1 and u - 600 <= s * (c.a[e] + c.b[e]) / 2 <= u + 600]
                if len(k) > 1:
                    b.kusak = Bolge("kusak" + ad, "cephe", f"{ad} cephesi kuşakları", k, yon=v)
                    _dagit(M, b.kusak)
                out.append(b)
    for b in out:
        if not b.pay:
            _dagit(M, b)
    return [b for b in out if b.alan > 0]


def _tavanlar(M, h, var):
    """Modelde yatay panel cizilmis ama ustundeki/altindaki cubuklar cati ya da kat degilse: asma tavan."""
    dolu = {i for b in var for i in b.cubuklar}
    G = defaultdict(list)
    for i, n in M.haric.items():
        r = h.parts[i]
        if n == KAPLAMA and r["cl"]:
            y = np.subtract(r["cl"][-1], r["cl"][0])
            if abs(y[2]) < 0.35 * np.linalg.norm(y) and abs(r["ay"][2]) > 0.7:
                G[round((r["min"][2] + r["max"][2]) / 2 / 500)].append(r)
    out = []
    for g in G.values():
        lo, hi = np.min([r["min"] for r in g], 0), np.max([r["max"] for r in g], 0)
        d = defaultdict(list)
        for c in M.cubuklar.values():
            o = (c.a + c.b) / 2
            if c.id in dolu or c.id in M.bagsiz or c.tur not in ("boru", "kiris") or abs(c.yon[2]) > 0.05 or c.L < 1000:
                continue
            if (o[:2] > lo[:2] - 300).all() and (o[:2] < hi[:2] + 300).all() and -200 < o[2] - hi[2] < 300:
                d[c.asil, round(np.degrees(np.arctan2(c.yon[1], c.yon[0])) / 10) % 18].append(c)
        if not d:
            continue
        cs = max(d.values(), key=lambda v: sum(c.L for c in v))
        if len(cs) < 4:
            continue
        b = Bolge(f"tavan{len(out) + 1}", "kat", f"Asma tavan (+{hi[2] / 1000:.2f})", [c.id for c in cs], kot=float(cs[0].a[2]))
        b.tum = b.cubuklar
        _dagit(M, b)
        if b.alan > 6:
            out.append(b)
    return out


def _dagit(M, b: Bolge, adim=400.0):
    """Her cubuk boyunca adim adim iki yana dik bakar; en yakin komsuyla arayi yari yariya paylasir."""
    cs = [M.cubuklar[i] for i in b.cubuklar]
    A, B = np.array([c.a for c in cs]), np.array([c.b for c in cs])
    if b.tur == "cephe":
        e = 1 if abs(b.yon[0]) > 0.5 else 0
        P = np.array([[0, 0, 0], [0, 0, 1.0]])
        P[0, e] = 1
    else:
        P = np.array([[1.0, 0, 0], [0, 1.0, 0]])
    a2, b2 = A @ P.T, B @ P.T
    en = 6000.0 if b.ad.startswith("tavan") else EN_BUYUK[b.tur]
    b.pay, b.yan, b.alan, b.alan_gercek = {}, {}, 0.0, 0.0
    d2 = b2 - a2
    L2 = np.linalg.norm(d2, axis=1)
    y2 = d2 / np.maximum(L2, 1e-9)[:, None]
    if b.tur == "kat" and not b.ad.startswith("tavan"):                                       # olagan araligin 2.5 katindan genis yer bosluk sayilir
        ar = []
        for q in range(len(cs)):
            if L2[q] > 1:
                o = (A[q] + B[q])[:2] / 2
                e = np.abs((a2 - o) @ [-y2[q, 1], y2[q, 0]])
                e = e[(np.abs(y2 @ y2[q]) > 0.9) & (e > 60)]
                ar += [e.min()] if len(e) else []
        en = min(en, 2.5 * float(np.median(ar))) if ar else en
    for q, c in enumerate(cs):
        if L2[q] < 1:
            continue
        n = max(int(np.ceil(c.L / adim)), 1)
        dik = np.array([-y2[q, 1], y2[q, 0]])
        par = np.abs(y2 @ y2[q]) > 0.9
        par[q] = False
        liste, kom = [], []
        for k in range(n):
            t = (k + 0.5) / n
            p = a2[q] + t * d2[q]
            p3 = A[q] + t * (B[q] - A[q])
            # komsu dogru parcasiyla kesisim
            den = dik[0] * d2[:, 1] - dik[1] * d2[:, 0]
            w = a2 - p
            with np.errstate(all="ignore"):
                m = (w[:, 0] * d2[:, 1] - w[:, 1] * d2[:, 0]) / den
                s = (w[:, 0] * dik[1] - w[:, 1] * dik[0]) / den
            tol = 60.0 / np.maximum(L2, 1)
            ok = par & (s >= -tol) & (s <= 1 + tol) & (np.abs(m) > 60) & (np.abs(m) <= en)
            gp = gg = 0.0
            en2 = {1: 0.0, -1: 0.0}
            nor = np.zeros(3)
            ust = max((np.asarray(c.yerel, float), np.cross(c.yon, c.yerel)), key=lambda x: abs(x[2]))   # yatik konmus kutuda diger eksen
            ust = ust * (1 if ust[2] >= 0 else -1)           # cubugun kendi yuzey normali
            for yan in (1, -1):
                z = np.flatnonzero(ok & (m * yan > 0))
                if not len(z):
                    continue
                j = z[np.argmin(np.abs(m[z]))]
                v = A[j] + s[j] * (B[j] - A[j]) - p3
                gp += abs(m[j]) / 2
                en2[yan] = abs(m[j]) / 2
                v = v - (v @ c.yon) * c.yon
                if b.tur == "cephe":
                    gg += abs(m[j]) / 2
                else:
                    x = np.cross(c.yon, v)
                    x *= np.sign(x[2]) / max(np.linalg.norm(x), 1e-9)
                    if x @ ust > 0.94:                       # 20 dereceden fazla sapan komsu baska yuzeydedir (sundurma, kademe)
                        nor += x * abs(m[j])
            if gp:
                boy, pb = c.L / n, L2[q] / n
                if b.tur == "cephe":
                    nor = b.yon
                else:
                    nor = nor / np.linalg.norm(nor) if nor.any() else ust
                    gp *= pb / boy                           # egimli cubukta plan yuku cubuk boyuna gore
                    gg = gp / max(nor[2], 0.3)
                liste.append((k * boy, (k + 1) * boy, gp, gg, nor))
                kom.append((p3, dik @ P, en2[1], en2[-1]))
                b.alan += gp * (pb if b.tur == "cephe" else boy) / 1e6
                b.alan_gercek += gg * boy / 1e6
        if liste:
            b.pay[c.id], b.yan[c.id] = liste, kom


def elemana(b: Bolge, meta, f, kat=None):
    """f(plan_genislik, gercek_genislik, normal, c_L_orani) -> N/mm vektoru; eleman ortalamasina cevirir. (eleman, 3)
    kat: {cubuk: serit basina carpan}."""
    out = np.zeros((len(meta), 3))
    yer = defaultdict(list)
    for q, (i, s, t) in enumerate(meta):
        yer[i].append((q, s, t))
    for i, liste in b.pay.items():
        el = yer.get(i, [])
        if not el:
            continue
        alt, ust = min(s for _, s, _ in el), max(t for _, _, t in el)
        for k, (s0, s1, gp, gg, nor) in enumerate(liste):
            w = f(gp, gg, nor) * (s1 - s0) * (kat[i][k] if kat else 1.0)
            if s1 <= alt or s0 >= ust:                       # cubugun hesap boyu disindaki uc: en yakin elemana
                q, s, t = (min if s1 <= alt else max)(el, key=lambda e: e[1])
                out[q] += w / (t - s)
                continue
            top = sum(max(0.0, min(t, s1) - max(s, s0)) for _, s, t in el)
            for q, s, t in el:
                o = max(0.0, min(t, s1) - max(s, s0))
                if o:
                    out[q] += w * (o / top) / (t - s)
    return out


def ozet(bl):
    return Counter({b.ad: round(b.alan, 1) for b in bl})
