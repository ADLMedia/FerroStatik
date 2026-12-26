"""Stud'lu (kompozit) doseme kirisleri: CYTHYE Bolum 12.4 ve 12.8, plastik gerilme dagilimi, kismi etkilesim. N, mm.

Yalniz iki ucu mafsalli I kirisler, yalniz pozitif moment. Sac hadveleri kirise dik sayilir (paralelse sonuc guvenli tarafta kalir).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .codes import celik
from .loads.alan import elemana

WC = 2300.0                                                  # beton birim agirligi kg/m3 (elastisite modulu icin, 12.2.1)
YAS_BETON = 25.0                                             # kN/m3, donatili yas beton
YAPIM_Q = 1.0                                                # kN/m2, beton dokulurken isci ve ekipman (kabul)
EN_AZ_ETKILESIM = 0.50                                       # 12.4.1.3
ALAN = (("h", "toplam kalınlık"), ("hr", "sac hadve yüksekliği"), ("fck", "beton sınıfı"), ("d", "stud çapı"), ("hs", "stud boyu"), ("ara", "stud aralığı"), ("fu", "stud çekme dayanımı"))


def bos():
    return {"var": False, "h": None, "hr": None, "fck": None, "d": None, "hs": None, "ara": None, "sira": 1, "fu": None, "dikme": False, "onayli": False}


def eksik(k):
    return [ad for a, ad in ALAN if k.get(a) is None] if k.get("var") else []


@dataclass
class Kompozit:
    aktif: bool = False
    neden: list = field(default_factory=list)                # aktif degilse nedenleri
    uymayan: list = field(default_factory=list)             # onayli projede: saglanmadigi halde sayilan olcu kosullari
    Md: float = 0.0              # tasarim pozitif moment dayanimi Nmm
    etkilesim: float = 0.0       # toplam stud dayanimi / tam etkilesim kuvveti
    I: float = 0.0               # kisa sureli etkin atalet
    I2: float = 0.0              # uzun sureli (2n)
    b: float = 0.0               # etkin genislik
    pay: float = 0.0             # yuk aldigi genislik
    n: int = 0                   # yarim acikliktaki stud
    yapim: float = 0.0           # beton dokulurken celik kirisin orani
    yas: float = 0.0             # yas beton + sac kN/m2
    dikme: bool = False


def uygunluk(k, tf):
    """Yonetmelikteki olcu kosullari; uymayanlarin listesi."""
    h, hr, d, hs, a = (float(k[x]) for x in ("h", "hr", "d", "hs", "ara"))
    e = []
    if not 20 <= k["fck"] <= 70:
        e.append("beton C20 ile C70 arasında olmalı (12.2.3)")
    if hr > 75:
        e.append("hadve en çok 75 mm olabilir (12.4.2.3)")
    if h - hr < 50:
        e.append(f"sacın üstündeki beton {h - hr:.0f} mm, en az 50 mm olmalı (12.4.2.3)")
    if hr and hs - hr < 38:
        e.append(f"stud sacın üstünde {max(hs - hr, 0):.0f} mm kalıyor, en az 38 mm olmalı (12.4.2.3)")
    if h - hs < 12:
        e.append(f"stud üstündeki beton {h - hs:.0f} mm, en az 12 mm olmalı (12.4.2.3)")
    if d > 19:
        e.append("stud çapı en çok 19 mm olabilir (12.8.1)")
    if d > 2.5 * tf and k["sira"] > 1:
        e.append(f"stud çapı başlık kalınlığının 2,5 katını ({2.5 * tf:.0f} mm) aşıyor (12.8.1)")
    if hs < 4 * d:
        e.append("stud boyu çapının 4 katından kısa (12.8.2)")
    if a < (6 if hr else 4) * d:
        e.append(f"stud aralığı en az {(6 if hr else 4) * d:.0f} mm olmalı (12.8.2.4)")
    if a > min(8 * h, 900):
        e.append(f"stud aralığı {a:.0f} mm, en çok {min(8 * h, 900):.0f} mm olabilir (12.8.2.4)")
    return e


def stud(k):
    """Bir stud'in karakteristik kayma dayanimi, Denk. 12.35."""
    A, Ec = math.pi * k["d"] ** 2 / 4, 0.043 * WC**1.5 * math.sqrt(k["fck"])
    rg = {1: 1.0, 2: 0.85}.get(int(k["sira"]), 0.70) if k["hr"] else 1.0
    return min(0.5 * A * math.sqrt(k["fck"] * Ec), rg * (0.60 if k["hr"] else 0.75) * A * k["fu"])


def moment(e, Fy, b, h, hr, fck, SQ):
    """(karakteristik pozitif moment, beton basinc kuvveti), Denk. 12.18-12.21. Profil yuvarlaklari sayilmaz."""
    k = e.k
    P = ((k.b, k.tf), (k.tw, k.h - 2 * k.tf), (k.b, k.tf))
    As = sum(w * t for w, t in P)
    C = min(Fy * As, 0.85 * fck * b * (h - hr), SQ)
    a = C / (0.85 * fck * b)
    bas = (Fy * As - C) / 2 / Fy                             # celigin basinca calisan alani, ustten
    y = m = 0.0
    kalan = bas
    for w, t in P:
        d = min(t, kalan / w)
        m += w * d * (y + d / 2)
        kalan -= w * d
        y += t
        if kalan <= 1e-9:
            break
    return C * (h - a / 2) + Fy * As * k.h / 2 - 2 * Fy * m, C


def atalet(e, b, h, hr, oran, n):
    """Etkin atalet, Denk. 12.17a/b. n: Es/Ec (uzun surede 2 kati)."""
    k, t = e.k, h - hr
    A = b * t / n
    z = k.h / 2 + h - t / 2                                  # beton merkezinin celik merkezine uzakligi
    o = A * z / (A + k.A)
    I = k.Iy + k.A * o**2 + A * (z - o) ** 2 + b * t**3 / 12 / n
    return max(0.75 * (k.Iy + math.sqrt(min(oran, 1.0)) * (I - k.Iy)), k.Iy)


def kiris(e, Fy, L, pay, k):
    r = Kompozit(pay=pay, dikme=bool(k["dikme"]))
    h, hr, fck = float(k["h"]), float(k["hr"]), float(k["fck"])
    r.yas = YAS_BETON * (h - hr / 2) / 1000 + (0.1 if hr else 0.0)
    if not r.dikme:                                          # 12.4.1.2: beton sertlesene kadar yuku celik tek basina tasir
        g, q = r.yas * pay * 1e-3 + e.k.A * 7.85e-6 * 9.81, YAPIM_Q * pay * 1e-3
        r.yapim = max(1.4 * g, 1.2 * g + 1.6 * q) * L * L / 8 / celik.egilme_y(e, Fy, 1.0)
    if e.tip != "I" or (e.k.h - 2 * e.k.tf - 2 * e.r) / e.k.tw > 3.76 * math.sqrt(celik.E / Fy):
        r.neden = ["profil kompozit hesap için uygun değil"]
        return r
    r.b = min(L / 4, pay)                                    # 12.4.1.1
    if r.b <= 0:
        r.neden = ["kirişe döşeme oturmuyor"]
        return r
    r.neden = uygunluk(k, e.k.tf)
    r.n = int(L / 2 // k["ara"]) * int(k["sira"])
    SQ = r.n * stud(k)
    tam = min(Fy * e.k.A, 0.85 * fck * r.b * (h - hr))
    r.etkilesim = SQ / tam
    if r.etkilesim < EN_AZ_ETKILESIM:
        r.neden.append(f"stud sayısı az: gereken kuvvetin %{r.etkilesim * 100:.0f}'i aktarılıyor, en az %50 olmalı (12.4.1.3)")
    if r.neden and k.get("onayli") and r.n and h > hr:        # stud'lar gercek (kismi) etkilesimle sayilir, uymayanlar yazilir
        r.uymayan, r.neden = r.neden, []
    if r.neden:
        return r
    r.aktif = True
    r.Md = 0.9 * moment(e, Fy, r.b, h, hr, fck, SQ)[0]
    n = celik.E / (0.043 * WC**1.5 * math.sqrt(fck))
    r.I, r.I2 = atalet(e, r.b, h, hr, r.etkilesim, n), atalet(e, r.b, h, hr, r.etkilesim, 2 * n)
    return r


def bul(M, h, C, B, y):
    """{cubuk: Kompozit}: stud'lu doseme secilen katlarda iki ucu mafsalli kirisler."""
    out = {}
    for b in B:
        k = y["kat"].get(b.ad, {}).get("kompozit") if b.tur == "kat" else None
        if not k or not k.get("var"):
            continue
        w = elemana(b, C.meta, lambda gp, gg, n: np.array([0, 0, gp]))[:, 2]
        top = {}
        for q, (i, _, _) in enumerate(C.meta):
            v = top.setdefault(i, [0.0, 0.0])
            v[0] += w[q] * C.L[q]
            v[1] += C.L[q]
        for i in b.pay:
            c = M.cubuklar[i]
            if i not in top or c.tur != "kiris" or c.uc != ["mafsal", "mafsal"] or abs(c.yerel[2]) < 0.9:
                continue
            e = celik.enkesit(h.secs[c.profil])[0]
            Fy = celik.akma(c.malzeme, max(e.k.tw, e.k.tf)) if e else None
            if Fy and top[i][0] > 0:
                out[i] = kiris(e, Fy, top[i][1], top[i][0] / top[i][1], k)
    return out
