"""TBDY 2018 Bolum 9 detay kurallari: enkesit sinirlari, narinlik, yanal destek, capraz duzeni, sureklilik levhasi, kolon eki, guclu kolon.

Kuvvetle ilgisi olmayan ya da yalniz deprem tasiyicisina konan kosullar; dayanim oranlarindan ayri yazilir. Madde numaralari yonetmeliktekilerdir.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .analiz import cubuk_zarfi
from .codes import celik
from .codes.celik import E
from .tahkik import Boylar, _caprazli

EK_UZAK = 1200.0                                             # 9.2.10.1
KOMSU = 600.0                                                # capraz ucuyla kiris ucu arasindaki olagan kaciklik


@dataclass
class Detay:
    cubuk: str
    kural: str
    madde: str
    deger: str
    sinir: str
    oran: float                                              # > 1: kurala uymuyor


def yuksek(R):
    """Tablo 4.1: suneklik duzeyi sinirli celik sistemlerde R en cok 4'tur; daha buyugu yuksek (ya da karma) sistemdir."""
    return R > 4


def ry(Fy):                                                  # Tablo 9.2
    return 1.4 if Fy <= 235 else 1.3 if Fy <= 275 else 1.25


def enkesit_sinirlari(e, Fy, ust, capraz=False, Ca=0.0):
    """Tablo 9.3: [(parca, oran, sinir)]. ust: suneklik duzeyi yuksek."""
    k, q = e.k, math.sqrt(E / Fy)
    if e.tip in ("I", "U"):
        out = [("başlık", (k.b / 2 if e.tip == "I" else k.b) / k.tf, (0.30 if ust else 0.38) * q)]
        if e.tip == "I":
            if capraz:
                s = 1.49 * q
            elif Ca <= 0.125:
                s = 2.45 * q * (1 - 0.93 * Ca) if ust else 3.76 * q * (1 - 2.75 * Ca)
            else:
                s = max(0.77 * q * (2.93 - Ca) if ust else 1.12 * q * (2.33 - Ca), 1.49 * q)
            out.append(("gövde", (k.h - 2 * k.tf - 2 * e.r) / k.tw, s))
        return out
    if e.tip == "M":
        s = 0.55 * q if ust else 0.64 * q if capraz else 1.12 * q     # [a]
        return [("cidar", (max(k.h, k.b) - 3 * k.tw) / k.tw, s)]
    if e.tip == "RO":
        return [("çap/et", k.h / k.tw, (0.038 if ust else 0.044 if capraz else 0.07) * E / Fy)]     # [c]
    if e.tip == "L":
        return [("kol", max(k.h, k.b) / k.tw, (0.30 if ust else 0.38) * q)]
    return []


def sureklilik_gerekli(tcf, bbf, tbf, Fyb, Fyc):
    """9.3.4.3(c): levhasiz yeterli kolon baslik kalinligi (Denk. 9.14a, b)."""
    return max(0.4 * math.sqrt(1.8 * bbf * tbf * ry(Fyb) * Fyb / (ry(Fyc) * Fyc)), bbf / 6)


def _t(v, k=1):
    return f"{v:.{k}f}".replace(".", ",")


def detaylar(M, h, s, T, bir, d, sinif=None):
    """([Detay], {bakilamayan: sayi}). d: deprem girdileri; bir: birlesim.Birlesim listesi."""
    if not d.get("var") or s.deprem is None:
        return [], {}
    B, out, say = Boylar(M, h), [], defaultdict(int)
    Z = cubuk_zarfi(s)
    cc = _caprazli(M, B)
    C = {i: c for i, c in M.cubuklar.items() if i not in M.bagsiz}
    ust_yon = lambda c: yuksek(d["Rx"]) if abs(c.yon[0]) > abs(c.yon[1]) else yuksek(d["Ry"])
    ust_kol = yuksek(max(d["Rx"], d["Ry"]))
    capraz = [c for i, c in C.items() if i in B.capraz and c.tur == "capraz"]
    cerceve, dugum = _cerceve(M, B, C)
    ankastre = {c.id for c in C.values() if c.tur == "kolon" and any(M.mesnetler.get(n) == "ankastre" for _, n in c.dugum)}
    sistem = {i for i in cerceve | (cc & set(C)) | ankastre}
    ks = {}

    def kes(c):
        if c.id not in ks:
            e = celik.enkesit(h.secs[c.profil])[0]
            Fy = e and celik.akma(c.malzeme, max(e.k.tw, e.k.tf))
            ks[c.id] = (e, Fy) if Fy else None
        return ks[c.id]

    # 9.2.7 enkesit, 9.2.3.1 malzeme
    for c in [*(C[i] for i in sistem), *capraz]:
        cp = c.id in B.capraz
        q = kes(c)
        if not q:
            say["kesiti ya da malzemesi tanınmayan"] += 1
            continue
        e, Fy = q
        ust = ust_kol if c.tur == "kolon" else ust_yon(c)
        Ca = Z.get(c.id, {}).get("basinc", (0.0,))[0] * 1e3 / (0.9 * Fy * e.k.A)
        L = enkesit_sinirlari(e, Fy, ust, cp, Ca)
        if L:
            ad, v, sn = max(L, key=lambda x: x[1] / x[2])
            out.append(Detay(c.id, f"Enkesit sınırı ({ad})", "9.2.7, Tablo 9.3", _t(v), _t(sn), v / sn))
        en = 460.0 if c.tur == "kolon" else 355.0
        if Fy > en:
            out.append(Detay(c.id, "Çelik sınıfı", "9.2.3.1", f"{Fy:.0f}", f"{en:.0f} N/mm²", Fy / en))

    # caprazlar
    for c in capraz:
        ust, q = ust_yon(c), kes(c)
        v_ = k_ = False
        for k in (0, 1):
            n = c.dugum[-k][1]
            U = [C[j] for j, _ in B.uye[B.bul(n)] if j != c.id]
            kol = [u for u in U if u.tur == "kolon"]
            if kol:
                k_ |= _k_capraz(M, B, C, kol[0], n)
            else:
                v_ |= any(u.tur in ("kiris", "makas") and all(np.linalg.norm(M.dugumler[n] - M.dugumler[u.dugum[a][1]]) > KOMSU for a in (0, -1)) for u in U)
        t = T.get(c.id)
        if q and t and t.lam:
            tek = c.id in s.cekme
            sn = 300.0 if tek else 4.0 * math.sqrt(E / q[1]) if v_ and not ust else 200.0
            out.append(Detay(c.id, "Çapraz narinliği KL/i", "9.7.4.3" if tek else "9.6.3.1" if ust else "9.7.3.1", _t(t.lam, 0), _t(sn, 0), t.lam / sn))
            if tek and ust:
                out.append(Detay(c.id, "Yalnız çekmeye çalışan çapraz kullanılamaz", "9.6.4.3", "var", "yok", 9.99))
        if k_:
            out.append(Detay(c.id, "K çapraz (kolon ortasına bağlanan) kullanılamaz", "9.6.4.2" if ust else "9.7.4.2", "var", "yok", 9.99))
        if v_:
            say["kirişe bağlanan V çapraz: kirişe dengelenmemiş çapraz kuvveti (9.6.4.1, 9.7.4.1)"] += 1

    # 9.2.8 kiriste yanal destek
    for i in sistem:
        c, q = C[i], kes(C[i])
        if c.tur == "kolon" or not q or q[0].tip != "I":
            continue
        ust = ust_yon(c)
        en = 0.0
        for a, b in {(x[1], x[2]) for x in s.C.meta if x[0] == i}:
            L = B.boy(i, (a + b) / 2)
            en = max(en, L[3], 0.0 if i in s.ust_tutulu or i in s.kompozit else L[2])
        sn = (0.086 if ust else 0.17) * q[0].iz * E / q[1]
        out.append(Detay(i, "Kirişte yanal destek aralığı", "9.2.8.1", f"{en / 1000:.2f}".replace(".", ","), f"{sn / 1000:.2f} m".replace(".", ","), en / sn))

    # moment aktaran alin levhali birlesimler
    gor = set()
    for x in bir:
        if x.cubuk not in cerceve or x.karsi not in C or C[x.karsi].tur != "kolon":
            continue
        gor.add((x.cubuk, x.uc))
        out.append(Detay(x.cubuk, "Birleşim kirişin olası momentini taşımalı", "9.4.2.1(b), 9.3.4.1(b)", f"{x.Md:.0f}", f"en az {x.Mp:.0f} kNm", x.Mp / max(x.Md, 1e-9)))
        if x.kolon:
            tcf, bbf, tbf, Fyb, Fyc, berk = x.kolon
            g = sureklilik_gerekli(tcf, bbf, tbf, Fyb, Fyc)
            if tcf < g:
                out.append(Detay(x.cubuk, "Kolonda süreklilik levhası" + (" kalınlığı" if berk > 0 else ""), "9.3.4.3", _t(berk) if berk > 0 else "tek yanda" if berk < 0 else "yok", f"en az {_t(tbf)} mm", tbf / berk if berk > 0 else 9.99))
    n = sum((i, k) not in gor for L in dugum.values() for i, k, *_ in L)
    if n:
        say["moment aktaran uç: alın levhası hesabı yok"] += n
    if sinif and sinif not in ("8.8", "10.9"):
        i = next(iter(sistem), "")
        out.append(Detay(i, "Cıvata sınıfı", "9.2.3.2", str(sinif), "8.8 veya 10.9", 9.99))

    _ekler(M, B, C, out)
    if ust_kol:
        _guclu_kolon(M, B, C, d, Z, dugum, kes, out)
    out.sort(key=lambda x: -x.oran)
    return out, dict(say)


def _cerceve(M, B, C):
    """Moment aktaran cerceve elemanlari ve {kolon: [(kiris, uc, dugum grubu, kot)]}. En az iki kolona ulasan kiris dizisi
    cerceve kirisidir (mahyadan devam eden makas dahil); konsol ve parapet yatay yuk tasimaz."""
    L = [c for c in C.values() if c.tur in ("kiris", "makas")]
    ata = {c.id: c.id for c in L}

    def bul(i):
        while ata[i] != i:
            i = ata[i]
        return i
    kolon = defaultdict(set)
    for c in L:
        for k in (0, -1):
            for j, m in B.uye[B.bul(c.dugum[k][1])]:
                d = C[j]
                if d.tur == "kolon":
                    kolon[c.id].add(j)
                elif j in ata and c.uc[k] == "rijit" and m in (d.dugum[0][1], d.dugum[-1][1]):
                    ata[bul(c.id)] = bul(j)
    grup = defaultdict(set)
    for i, v in kolon.items():
        grup[bul(i)] |= v
    out, dugum = set(), defaultdict(list)
    for c in L:
        if len(grup[bul(c.id)]) < 2:
            continue
        for k in (0, 1):
            n = c.dugum[-k][1]
            if c.uc[k] != "rijit":
                continue
            g = B.bul(n)
            kol = [j for j, _ in B.uye[g] if C[j].tur == "kolon"]
            out |= {c.id, *kol}
            for j in kol:
                dugum[j].append((c.id, k, g, float(M.dugumler[n][2])))
    return out, dugum


def _k_capraz(M, B, C, kolon, n):
    """Capraz kolona, kiris ya da kat baglantisi olmayan ara noktada mi baglaniyor?"""
    p = M.dugumler[n]
    if min(np.linalg.norm(p - kolon.a), np.linalg.norm(p - kolon.b)) < 2 * KOMSU:
        return False
    for _, m in kolon.dugum:
        if np.linalg.norm(M.dugumler[m] - p) > 2 * KOMSU:
            continue
        if any(C[j].tur in ("kiris", "makas", "boru") and abs(C[j].yon[2]) < 0.3 for j, _ in B.uye[B.bul(m)]):
            return False
    return True


def _ekler(M, B, C, out):
    """9.2.10.1: kolon eki kiris birlesiminden en az 1.2 m uzakta (net yukseklik 2.4 m'den azsa ortada)."""
    gor = set()
    for c in C.values():
        if c.tur != "kolon":
            continue
        for u in (0, -1):
            n = c.dugum[u][1]
            for j, _ in B.uye[B.bul(n)]:
                k = C[j]
                if j == c.id or k.tur != "kolon" or abs(k.yon @ c.yon) < 0.98 or tuple(sorted((c.id, j))) in gor:
                    continue
                gor.add(tuple(sorted((c.id, j))))
                z = float(M.dugumler[n][2])
                kot = [float(M.dugumler[m][2]) for q in (c, k) for _, m in q.dugum if any(C[v].tur in ("kiris", "makas") for v, _ in B.uye[B.bul(m)])]
                if not kot:
                    continue
                a = min(abs(z - v) for v in kot)
                out.append(Detay(c.id, "Kolon ekinin kirişe uzaklığı", "9.2.10.1", f"{a / 1000:.2f}".replace(".", ","), "en az 1,20 m", EK_UZAK / max(a, 1.0)))


def _guclu_kolon(M, B, C, d, Z, dugum, kes, out):
    """9.3.2 (yalniz suneklik duzeyi yuksek); en ust kat kolonunda Pu < 0.3 Fy A ise aranmaz (9.3.3.1a)."""
    for j, L in dugum.items():
        kol = C[j]
        q = kes(kol)
        if not q:
            continue
        for g in {x[2] for x in L}:
            for e in (0, 1):
                ki = [C[x[0]] for x in L if x[2] == g and abs(C[x[0]].yon[e]) > 0.7]
                if not ki or not yuksek(d["Rx" if e == 0 else "Ry"]):
                    continue
                kot = max(x[3] for x in L if x[2] == g)
                P = Z.get(j, {}).get("basinc", (0.0,))[0] * 1e3
                son = max(kol.a[2], kol.b[2]) - kot < KOMSU
                ustu = any(C[v].tur == "kolon" and v != j and max(C[v].a[2], C[v].b[2]) - kot > KOMSU for v, _ in B.uye[g])
                if son and not ustu and P < 0.3 * q[1] * q[0].k.A:
                    continue
                w = q[0].k.Wply if abs(kol.yerel[e]) > 0.7 else q[0].k.Wplz
                Mc = (1 if son and not ustu else 2) * w * max(q[1] - P / q[0].k.A, 0.0)
                Mb = sum(1.1 * ry(kes(k)[1]) * kes(k)[1] * kes(k)[0].k.Wply for k in ki if kes(k))
                if Mb:
                    out.append(Detay(j, "Kolon kirişten güçlü olmalı", "9.3.2.1", f"{Mc / 1e6:.0f}", f"en az {Mb / 1e6:.0f} kNm", Mb / max(Mc, 1.0)))
