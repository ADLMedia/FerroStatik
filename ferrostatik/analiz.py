"""Yuklerin kurulmasi, birlesimler, statik + modal analiz. Token harcamaz, internete cikmaz. Birim: N, mm."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from . import kompozit
from .cekme import Cekme, birlestir, x_caprazlar
from .codes import tr
from .model.kur import KAPLAMA
from .loads import ruzgar as rz
from .loads.alan import bolgeler, elemana
from .solver.cerceve import E_, Oynak, cqc, modelden

DURUM = {"G": "Sabit yük (kendi ağırlığı dahil)", "Q": "Kat hareketli yükü", "Qr": "Çatı hareketli yükü", "S": "Kar", "W+X": "Rüzgâr +X", "W-X": "Rüzgâr −X",
         "W+Y": "Rüzgâr +Y", "W-Y": "Rüzgâr −Y", "W+Xb": "Rüzgâr +X, çatıyı bastıran", "W-Xb": "Rüzgâr −X, çatıyı bastıran", "W+Yb": "Rüzgâr +Y, çatıyı bastıran", "W-Yb": "Rüzgâr −Y, çatıyı bastıran", "Wi": "Rüzgâr iç basıncı (cpi = 1)"}
CAPRAZ_AD = re.compile(r"[cçÇ]apraz|brac", re.I)
KG = 9.81e-3                                                 # kg/m2 -> kN/m2


class Eksik(ValueError):
    """Girilmemis yuk bilgileri; analiz baslamaz."""

    def __init__(self, liste):
        super().__init__("Girilmemiş bilgiler var:\n• " + "\n• ".join(liste))
        self.liste = liste


def bos_yuk():
    return {"cati": {"g": None, "s": None, "qr": None, "tutulu": False, "panel": False}, "kat": {}, "ruzgar": {"var": True, "vb": None, "arazi": None, "cephe": {}, "cpe": None},
            "deprem": {"var": True, "ss": None, "s1": None, "zemin": None, "Rx": None, "Ry": None, "Dx": None, "Dy": None, "I": None, "n": None, "ss3": None, "s13": None},
            "civata": {"sinif": None, "dis_disarida": False}, "ek": [],
            "taban": {"fck": None, "celik": None, "ayak_x": None, "ayak_y": None, "harc": None, "qt": None, "t": None, "derin": None}}


def eksikler(y, B):
    e = []
    if any(b.tur == "cati" for b in B):
        for k, ad in (("g", "Çatı kaplama ağırlığı"), ("s", "Kar yükü"), ("qr", "Çatı hareketli yükü")):
            if y["cati"].get(k) is None:
                e.append(ad)
    for b in B:
        if b.tur == "kat":
            k = y["kat"].get(b.ad, {})
            e += [f"{b.baslik}: {ad}" for q, ad in (("g", "döşeme ağırlığı"), ("q", "hareketli yük")) if k.get(q) is None]
            e += [f"{b.baslik}, stud'lu hesap: {ad}" for ad in kompozit.eksik(k.get("kompozit") or {})]
            q = k.get("kompozit") or {}
            e += [f"{b.baslik}, stud'lu hesap: {ad} sıfırdan büyük olmalı" for a, ad in kompozit.ALAN if q.get("var") and a != "hr" and q.get(a) is not None and q[a] <= 0]
    r = y["ruzgar"]
    if r["var"]:
        e += ["Rüzgâr hızı"] * (r["vb"] is None) + ["Arazi türü"] * (r["arazi"] is None)
    d = y["deprem"]
    if d["var"]:
        e += ["Deprem: " + ad for k, ad in (("ss", "SS"), ("s1", "S1"), ("zemin", "zemin sınıfı"), ("Rx", "R (X yönü)"), ("Ry", "R (Y yönü)"), ("Dx", "D (X yönü)"), ("Dy", "D (Y yönü)"), ("I", "önem katsayısı I"), ("n", "hareketli yük kütle katsayısı n")) if d.get(k) is None]
        e += [f"Deprem: {k} sıfırdan büyük olmalı" for k in ("ss", "s1", "Rx", "Ry", "Dx", "Dy") if d.get(k) is not None and d[k] <= 0]
    if r["var"] and r["vb"] is not None and r["vb"] < tr.VB_ENAZ:
        e.append(f"Rüzgâr hızı en az {tr.VB_ENAZ:.0f} m/s olmalı (Çelik Yapılar Yönetmeliği)")
    return e


@dataclass
class Yukleme:
    W: dict                      # durum -> (eleman, 3) N/mm
    F: dict                      # durum -> (6n,) N
    bilgi: dict = field(default_factory=dict)
    varsayim: list = field(default_factory=list)


def yukle(M, h, C, B, y) -> Yukleme:
    """Girilen degerlerden (kN/m2) yuk durumlarini kurar. 1 kN/m2 * 1 mm = 1e-3 N/mm."""
    ne, nd = len(C.el), 6 * len(C.X)
    W, F = {}, {}
    Y = Yukleme(W, F)

    def ekle(d, w):
        W[d] = W.get(d, 0) + w
    # kendi agirligi: cubuklar + baglanti levhalari (toplam Tekla agirligina oranlanir)
    oran = {c.id: C.ks[c.profil].A / C.ks[c.asil].A for c in M.cubuklar.values() if c.tekla}   # programda degistirilen profiller
    kg = lambda i: h.parts[i]["w"] * oran.get(i, 1.0)
    cub = sum(kg(i) for i in M.cubuklar if i not in M.bagsiz)
    ana = {h.parts[i]["main"] for i in M.bagsiz}             # bagsiz adanin levhalari da sayilmaz
    hep = sum(kg(i) for i, r in h.parts.items() if i not in M.haric and i not in M.bagsiz and r["main"] not in ana)
    kat = max(hep / cub, 1.0) if cub else 1.0
    if kat > 1.6:
        Y.varsayim.append(f"Levha ve küçük parçalar çubuk ağırlığının %{(kat - 1) * 100:.0f} kadarı; ağırlık çubuklara eşit yayıldı.")
    w0 = float(-(C.w0[:, 2] * C.L).sum())
    if w0 and all(h.parts[i]["w"] > 0 for i in M.cubuklar if i not in M.bagsiz):   # hesap cubuklari dugume kadar uzar: toplam Tekla agirligina esitlenir
        kat *= min(cub * 9.81 / w0, 1.0)
    ekle("G", C.w0 * kat)
    Y.bilgi["celik_kN"] = w0 * kat / 1e3
    asagi = np.array([0, 0, -1.0])
    plan = lambda q: (lambda gp, gg, n: asagi * q * gp * 1e-3)
    gercek = lambda q: (lambda gp, gg, n: asagi * q * gg * 1e-3)
    for b in B:
        if b.tur == "cati":
            c = y["cati"]
            for d, q, f in (("G", c["g"], gercek), ("S", c["s"], plan), ("Qr", c["qr"], plan)):
                if q:
                    ekle(d, elemana(b, C.meta, f(q)))
        elif b.tur == "kat":
            k = y["kat"].get(b.ad, {})
            for d, q in (("G", k.get("g")), ("Q", k.get("q"))):
                if q:
                    ekle(d, elemana(b, C.meta, plan(q)))
    if y["ruzgar"]["var"]:
        _ruzgar(M, C, B, y["ruzgar"], ekle, Y)
    for e in y["ek"]:                                        # elle: {cubuk, durum, tur: yayili|tekil, deger (kN/m | kN), yon, yer}
        el = [q for q, (i, _, _) in enumerate(C.meta) if i == e["cubuk"]]
        if not el:
            Y.varsayim.append("Silinmiş bir çubuğa ait elle girilen yük atlandı.")
            continue
        v = np.zeros(3)
        v["XYZ".index(e["yon"][-1])] = -1 if e["yon"][0] == "-" else 1
        if e["tur"] == "yayili":
            w = np.zeros((ne, 3))
            w[el] = v * e["deger"]
            ekle(e["durum"], w)
        else:                                                # en yakin iki dugume kaldiracla paylastir
            x = e["yer"] * M.cubuklar[e["cubuk"]].L
            q = min(el, key=lambda q: max(C.meta[q][1] - x, x - C.meta[q][2], 0))
            _, s, t = C.meta[q]
            o = min(max((x - s) / (t - s), 0), 1)
            f = F.setdefault(e["durum"], np.zeros(nd))
            f[6 * C.el[q][0]:6 * C.el[q][0] + 3] += v * e["deger"] * 1e3 * (1 - o)
            f[6 * C.el[q][1]:6 * C.el[q][1] + 3] += v * e["deger"] * 1e3 * o
            if 0.02 < o < 0.98:
                Y.varsayim.append("Elle girilen tekil yük, çubuğun iki komşu düğümüne paylaştırıldı; açıklıktaki yerel moment eksik kalır.")
    if y["cati"].get("tutulu"):                              # kaplama asigi yanal tutuyor: yanal bilesen kaplamayla uclara gider
        A = np.array([M.cubuklar[i].tur == "asik" for i, _, _ in C.meta])
        yan = C.R3[:, 1]
        for d in W:
            q = np.where(A[:, None], np.einsum("ej,ej->e", W[d], yan)[:, None] * yan, 0.0)
            W[d] = W[d] - q
            f = F.setdefault(d, np.zeros(nd))
            for u in (0, 1):
                for k in range(3):
                    np.add.at(f, 6 * np.array([e[u] for e in C.el]) + k, q[:, k] * C.L / 2)
        Y.varsayim.append("Çatı kaplamasının aşıkları yana dönmeye karşı tuttuğu kabul edildi (sizin seçiminiz); kaplama ve vidaları buna uygun olmalı.")
    if oran:
        g = {}
        for i in oran:
            v = g.setdefault((M.cubuklar[i].tekla, M.cubuklar[i].profil), [0, 0.0])
            v[0], v[1] = v[0] + 1, v[1] + kg(i) - h.parts[i]["w"]
        Y.varsayim.append("Programda profil değiştirildi, Tekla modeli değişmedi: " + "; ".join(f"{a} → {b} ({n} adet, {k:+.0f} kg)" for (a, b), (n, k) in sorted(g.items()))
                          + ". Eksenler ve birleşimler eski yerinde kaldı; birleşimleri yeni profile göre ayrıca düzenleyin.")
    for d in [d for d in W if not np.any(W[d])]:
        del W[d]
    for b in B:
        k = y["kat"].get(b.ad, {}) if b.tur == "kat" else {}
        if k.get("geri"):
            Y.varsayim.append(f"{b.baslik}: hareketli yük ({k['q'] / KG:.0f} kg/m²) projeden alınmadı, kesitlerin taşıyabildiği en büyük yük olarak bulundu. Bu katın kesitlerinin kurtarması bu yüzden bir doğrulama değildir.")
    Y.varsayim = list(dict.fromkeys(Y.varsayim))
    return Y


def _egim(B):
    a = [math.degrees(math.acos(min(1, abs(n[2])))) for b in B if b.tur == "cati" for l in b.pay.values() for *_, n in l]
    return float(np.median(a)) if a else 0.0


def ruzgar_bilgi(M, B, r):
    X = M.dugumler
    a, b = X.min(0), X.max(0)
    H = (b[2] - min(X[n][2] for n in M.mesnetler)) / 1000 if M.mesnetler else (b[2] - a[2]) / 1000
    q = tr.qp(r["vb"], r["arazi"], H)
    e = _egim(B)
    return {"qp": q, "H": H, "egim": e, "cpe_cati": tuple(r["cpe"] or tr.cpe_cati(e)), "boy": ((b[0] - a[0]) / 1000, (b[1] - a[1]) / 1000)}


def _ruzgar(M, C, B, r, ekle, Y):
    i = Y.bilgi["ruzgar"] = ruzgar_bilgi(M, B, r)
    q, (cw, cl) = i["qp"], i["cpe_cati"]
    acik = [b.ad[5:] for b in B if b.tur == "cephe" and not r["cephe"].get(b.ad[5:], True)]
    kapali = {b.ad[5:]: b for b in B if b.tur == "cephe" and b.ad[5:] not in acik}
    if len(acik) >= 2:
        Y.varsayim.append("İki veya daha çok cephe açık: TS EN 1991-1-4 bu durumda sundurma/serbest duvar kurallarını (7.3, 7.4) ister, burada kapalı bina katsayıları kullanıldı.")
    Y.varsayim.append("Çatı kenar, köşe ve mahya şeritleri ile cephe köşelerindeki yüksek rüzgâr emmesi hesaba katıldı (TS EN 1991-1-4, A, F, G, J bölgeleri). Yüklenen alanı 10 m²'den küçük aşık ve kuşaklarda katsayı standarda göre büyütülür. Parapetin ve arka arkaya çatıların emmeyi azaltması sayılmadı (güvenli taraf). Kaplama vidaları ve saçak altı basıncı dahil değil.")
    bas = None if r["cpe"] else tr.cpe_cati_bastirma(i["egim"])
    if r["cpe"]:
        Y.varsayim.append("Çatı rüzgâr katsayıları elle girildi; rüzgârın çatıyı bastırdığı durum ve çatı kenar şeritleri ayrıca hesaplanmadı.")
    kus = {ad: b.kusak for ad, b in kapali.items() if b.kusak and b.kusak.pay}
    if kus:
        Y.varsayim.append("Cephe rüzgârı kolonlara tam olarak verildi; kuşaklar ayrıca kendi açıklıklarında rüzgârla eğilir. En alt ve en üst kuşağın dış yanındaki kaplama payı sayılmadı; kaplamanın kuşağı yandan tuttuğu da sayılmadı (güvenli taraf).")
    for d, e, s in (("W+X", 0, 1), ("W-X", 0, -1), ("W+Y", 1, 1), ("W-Y", 1, -1)):
        yon = np.zeros(3)
        yon[e] = s
        D, E, _ = tr.cpe_duvar(i["H"], max(i["boy"][e], 1))
        k = max(1.0, tr.W_ENAZ / (q * (D - E)))              # CYTHYE en az 0.5 kN/m2
        w, wk = 0, 0
        for ad, b in kapali.items():
            c = float(b.yon @ yon)
            f = lambda gp, gg, n, a=k if abs(c) > 0.5 else 1.0: -n * a * q * gg * 1e-3
            w = w + elemana(b, C.meta, f, rz.duvar(M, b, yon, i["H"], i["boy"]))
            if ad in kus:
                wk = wk + elemana(kus[ad], C.meta, f, rz.duvar(M, kus[ad], yon, i["H"], i["boy"]))
        duvar = w
        kat = {b.ad: rz.cati(M, b, yon, i["H"], i["egim"]) for b in B if b.tur == "cati" and not r["cpe"]}
        for b in B:
            if b.tur == "cati" and r["cpe"]:
                w = w + elemana(b, C.meta, lambda gp, gg, n: -n * (cw if n @ yon < -0.01 else cl) * q * gg * 1e-3)
            elif b.tur == "cati":
                w = w + elemana(b, C.meta, lambda gp, gg, n: -n * q * gg * 1e-3, kat[b.ad][0])
        ekle(d, w)
        _kusaga(M, C, Y, d, wk)
        c1, c2, par = bas or (0, 0, 0)
        if any(b.tur == "cati" for b in B) and max(c1, c2, par) > 0:
            w = duvar
            for b in B:
                if b.tur == "cati":                           # 5 dereceden dik catida ruzgara bakan, arka ve paralel yamaclar ayri
                    w = w + elemana(b, C.meta, lambda gp, gg, n: -n * q * gg * 1e-3, kat[b.ad][1])
            ekle(d + "b", w)
            _kusaga(M, C, Y, d + "b", wk)
    if not acik:
        w = 0
        for b in B:
            if b.tur in ("cati", "cephe"):
                w = w + elemana(b, C.meta, lambda gp, gg, n: n * q * gg * 1e-3)
        ekle("Wi", w)
        _kusaga(M, C, Y, "Wi", sum(elemana(b, C.meta, lambda gp, gg, n: n * q * gg * 1e-3) for b in kus.values()))


def _kusaga(M, C, Y, d, w):
    """Kusaklarin yerel egilmesi: yayili yuk kusaga, basit kiris tepkisinin tersi bagli oldugu kolon dugumune.
    Kolonlar cephe yukunu zaten tam aldigi icin toplam yuk degismez."""
    if not isinstance(w, np.ndarray) or not w.any():
        return
    kol = {C._bul(n) for c in M.cubuklar.values() if c.tur == "kolon" for _, n in c.dugum}
    F = Y.F.setdefault(d, np.zeros(6 * len(C.X)))
    Y.W[d] = Y.W[d] + w
    dizi = {}
    for q, (i, _, _) in enumerate(C.meta):
        dizi.setdefault(i, []).append(q)
    for L in dizi.values():
        if not w[L].any():
            continue
        nk = [C.el[L[0]][0]] + [C.el[q][1] for q in L]
        x = np.r_[0, np.cumsum(C.L[L])]
        tut = [k for k, n in enumerate(nk) if C._bul(n) in kol] or [0, len(nk) - 1]
        for k, q in enumerate(L):
            P, o = w[q] * C.L[q], (x[k] + x[k + 1]) / 2
            a = max((t for t in tut if t <= k), default=None)
            b = min((t for t in tut if t > k), default=None)
            if a is None or b is None:                        # konsol uc: hepsi tek mesnede
                pay = [(a if b is None else b, 1.0)]
            else:
                r = (o - x[a]) / (x[b] - x[a])
                pay = [(a, 1 - r), (b, r)]
            for t, r in pay:
                F[6 * nk[t]:6 * nk[t] + 3] -= P * r


def dogrultu(a, b, e):
    return a + 0.3 * b if e == 1 else 0.3 * a + b


@dataclass
class Sonuc:
    C: object
    Y: Yukleme
    birlesim: list               # (ad, katsayi, deprem: 0 | 1 | 2)
    u: np.ndarray                # (6n, birlesim) - depremde yalniz statik kisim
    f: np.ndarray                # (eleman, 12, birlesim)
    R: dict                      # mesnet dugumu -> (6, birlesim)
    durum_u: dict                # yuk durumu -> (6n,)
    durum_R: dict                # yuk durumu -> toplam tepki (3,) kN
    deprem: dict | None = None   # T, oran, Vt, ... , f(2,eleman,12), u(2,6n), R{n:(2,6)}
    denge: float = 0.0
    varsayim: list = field(default_factory=list)
    ust_tutulu: set = field(default_factory=set)   # ust basligi doseme ya da kaplamayla tutulan cubuklar
    kompozit: dict = field(default_factory=dict)   # {cubuk: Kompozit}: stud'lu doseme kirisleri
    panel: set = field(default_factory=set)        # yandan egilmesini cati panelinin tasidigi makas elemanlari
    panel_kuvvet: tuple | None = None              # panele dusen en buyuk kuvvet: (kN, kN/m, D katli kN/m)
    otele: list = field(default_factory=list)      # ruzgarda kolon otelemesi: (cubuk, birlesim, yukseklik, mm)
    burkulan: list = field(default_factory=list)   # dusey yukte Euler yukunu asan caprazlar
    ikinci: list | None = None   # TBDY 4.9.2: x ve y icin (teta, buyutme)
    cd: float | None = None      # kaplamanin donme rijitligi Nm/m/rad
    cekme: set = field(default_factory=set)        # yalniz cekmeye calisan X caprazlar
    t2: dict | None = None       # genel analiz yontemi (azaltilmis rijitlik + fiktif yuk) ic kuvvetleri; kesit tahkiki icin

    def zarf(self):
        """Eleman uc kuvvetlerinin en buyuk mutlak degeri (eleman, 12) ve hangi birlesim oldugu."""
        d = np.abs(self.f)
        for k, (_, _, e) in enumerate(self.birlesim):
            if e:
                d[:, :, k] += self.deprem_f(e)
        return d.max(2), d.argmax(2)

    def deprem_f(self, e, D=False):
        """Deprem ic kuvvetleri, isaretsiz. e: 1 Ex + 0.3Ey, 2 0.3Ex + Ey (TBDY Denk. 4.9). D: dayanim fazlaligi ile buyutulmus (9.2.6)."""
        a, b = (f * (d if D else 1.0) for f, d in zip(self.deprem["f"], self.deprem["D"]))
        return dogrultu(a, b, e)


def analiz(M, h, y, ilerle=lambda s: None, B=None) -> Sonuc:
    B = B or bolgeler(M, h)
    e = eksikler(y, B)
    if e:
        raise Eksik(e)
    B = [b for b in B if not b.pay or set(b.pay) - M.bagsiz]
    if not M.mesnetler:
        raise ValueError("Modelde mesnet yok; önce kolon altlarını kontrol edin.")
    ilerle("Hesap modeli kuruluyor…")
    C, _ = modelden(M, h)
    for b in B:
        if b.tur == "kat" and y["kat"].get(b.ad, {}).get("diyafram"):
            C.diyafram.append(sorted({n for i in b.tum for _, n in M.cubuklar[i].dugum if abs(M.dugumler[n][2] - b.kot) < 400}))
    C.parca = kolon_parcalari(M, [b.kot for b in B if b.tur == "kat"])
    Y = yukle(M, h, C, B, y)
    durum = sorted(set(Y.W) | set(Y.F), key=list(DURUM).index)
    sp_ = None
    d = y["deprem"]
    if d["var"]:
        sp_ = tr.Spektrum(d["ss"], d["s1"], d["zemin"])
    bir = tr.birlesimler(set(durum), sp_.SDS if sp_ else 0.0)
    sifir = np.zeros((len(C.el), 3))
    top = lambda k: (sum((v * Y.W[a] for a, v in k.items() if a in Y.W), sifir), sum((v * Y.F[a] for a, v in k.items() if a in Y.F), np.zeros(6 * len(C.X))))
    ilerle("Statik analiz…")
    C.hazirla()
    # tek tek yuk durumlari (1. mertebe) + denge
    Fd = np.array([C.yuk(Y.W.get(a), Y.F.get(a)) for a in durum]).T
    X = x_caprazlar(M, CAPRAZ_AD) if y.get("capraz", {}).get("cekme") else {}
    T_ = Cekme(C, X)                                         # X bossa butun caprazlar iki yonde de calisir
    ud, Rd, _ = T_.coz(Fd)
    tepki = C.mesnet_tepkisi(Rd)
    TR = sum(t[:3] for t in tepki.values())
    yk = np.array([[Fd[q::6, k].sum() for k in range(len(durum))] for q in range(3)])
    hata = float(np.abs(TR + yk).max() / max(np.abs(yk).max(), 1.0))
    if not np.isfinite(hata) or hata > 1e-3:
        raise RuntimeError(f"Yük ile mesnet tepkisi tutmadı (fark %{hata * 100:.2f}). Sonuç güvenilir olmadığı için gösterilmiyor.")
    if np.abs(ud[[q for q in range(len(ud)) if q % 6 < 3]]).max() > 5000:
        raise Oynak(int(np.abs(ud.reshape(-1, 6, ud.shape[1])[:, :3]).max((1, 2)).argmax()))
    TW = [top(k) for _, k, _ in bir]
    fk = _fiktif(C, TW)
    maske = list(T_.durumlar()) if X else [None]

    def durumda(is_, *a):                                    # is_: her X'in yalniz bir caprazi calisirken
        out = []
        for m_ in maske:
            C.hazirla(*a, kapali=m_)
            out.append(is_())
        return out
    uk = durumda(lambda: C.coz(fk)[0])                       # fiktif yatay yukun 1. mertebe yer degistirmesi: B2 ve TBDY 4.9.2 icin
    # modal: 1. mertebe rijitlikle
    dep = None
    if sp_:
        ilerle("Deprem analizi (modlar)…")
        dep = durumda(lambda: _deprem(M, C, Y, d, sp_))
        dep = birlestir(*dep) if len(dep) > 1 else dep[0]
    C.hazirla()
    # P-Delta: en agir dusey birlesimin eksenel kuvvetleriyle
    ilerle("Yük birleşimleri çözülüyor…")
    ag = max((k for _, k, e in bir if not any(a[0] == "W" for a in k)), key=lambda k: -C.yuk(*top(k))[2::6].sum())
    w, f = top(ag)
    u0, _, kp = T_.coz(C.yuk(w, f))
    q0, u0 = T_.kuvvet(u0, kp, w[..., None])[:, :, 0], u0[:, 0]
    P = np.minimum((q0[:, 6] - q0[:, 0]) / 2, 0.0)
    # narin caprazlar basincta egilip yuku birakir, sistemi cokertmez: P-Delta'da basinclari sayilmaz, burkulanlar yazilir
    cp = np.array([bool(CAPRAZ_AD.search(M.cubuklar[i].ad)) for i, _, _ in C.meta])
    boy = np.array([M.cubuklar[i].L for i, _, _ in C.meta])
    euler = np.array([math.pi**2 * E_ * min(e[2].Iy, e[2].Iz) for e in C.el]) / boy**2
    burkulan = sorted({C.meta[k][0] for k in np.flatnonzero(cp & (-P > euler)) if C.meta[k][0] not in X})
    P[cp] = 0.0
    try:
        C.hazirla(P)
        ek = 1.0
        u1 = T_.coz(C.yuk(w, f))[0][:, 0]
        ek = float(np.abs(u1[0::6]).max() / max(np.abs(u0[0::6]).max(), 1.0))
    except Oynak as x:
        raise RuntimeError("Düşey yükler altında burkulma: taşıyıcı sistem bu yükleri P-Delta etkisiyle taşıyamıyor.") from x
    ik = _ikinci_mertebe(M, C, uk, durumda(lambda: C.coz(fk)[0], P), d, dep) if dep else None
    C.hazirla(P)
    WW = np.stack([w for w, _ in TW], -1)
    u, R, kp = T_.coz(np.array([C.yuk(w, f) for w, f in TW]).T)
    s = Sonuc(C, Y, bir, u, T_.kuvvet(u, kp, WW), C.mesnet_tepkisi(R), {a: ud[:, k] for k, a in enumerate(durum)}, {a: TR[:, k] / 1e3 for k, a in enumerate(durum)},
              dep, hata, Y.varsayim)
    if burkulan:
        s.varsayim.append(f"DİKKAT: {len(burkulan)} çapraz düşey yükte burkulacak kadar basınç alıyor ({', '.join(sorted({M.cubuklar[i].profil for i in burkulan}))}). "
                          "Hesapta yük taşımaya devam ettikleri kabul edildi; gerçekte eğilip yüklerini komşu elemanlara bırakırlar.")
    s.burkulan, s.ikinci, s.cekme, s.cd = burkulan, ik, set(X), y["cati"].get("cd")
    if y.get("capraz", {}).get("cekme"):
        n = len({c.id for c in M.cubuklar.values() if c.id not in M.bagsiz and c.L > 400 and (c.tur == "capraz" or CAPRAZ_AD.search(c.ad))} - set(X))
        s.varsayim.append(f"{len(X)} X çapraz çubuğu yalnız çekmeye çalışıyor kabul edildi (sizin seçiminiz); basınç alan çapraz o birleşimde hesaptan çıkarıldı."
                          + (" TBDY 9.7.4.3 bunu yalnız süneklik düzeyi sınırlı çaprazlı çerçevede kabul eder." if dep else "")
                          + (f" Karşı çaprazı bulunmayan {n} çapraz iki yönde de çalışıyor." if n else ""))
    if ik:
        s.varsayim += [f"{'XY'[q]} yönünde deprem kuvvetleri ikinci mertebe etkisi için {b:.2f} ile büyütüldü (TBDY 4.9.2)." for q, (_, b) in enumerate(ik) if b > 1]
    n = sum(t == "ankastre" for t in M.mesnetler.values())
    if n:
        s.varsayim.insert(0, f"{n} kolon altı temele rijit (ankastre) bağlı kabul edildi. Bu kabul ötelemeyi ve kesitleri çok etkiler; taban plakası, ankraj ve temel bunu sağlamalı. Mafsallı ise 3B'de kolon altını seçip değiştirin.")
    c = y["cati"]
    if any(b.tur == "cati" for b in B) and not c["s"] and not c["qr"]:
        s.varsayim.insert(0, "Çatıya kar ve bakım (hareketli) yükü verilmedi; ikisi de 0 girildi.")
    ilerle("Kesit kontrolü için azaltılmış rijitlikle çözülüyor…")
    s.ust_tutulu = {i for b in B if b.tur == "kat" and y["kat"].get(b.ad, {}).get("diyafram") for i in b.tum if M.cubuklar[i].tur == "kiris" and M.cubuklar[i].yerel[2] > 0.9}
    if y["cati"].get("tutulu"):
        s.ust_tutulu |= {i for b in B if b.tur == "cati" for i in b.pay if M.cubuklar[i].tur == "asik" and M.cubuklar[i].yerel[2] > 0}
    s.kompozit = kompozit.bul(M, h, C, B, y)
    for a in [a for a in durum if a[:2] in ("W+", "W-")]:    # CYTHYE 15.1 (4): G + 0.5Q + W
        v = s.durum_u["G"] + s.durum_u[a] + (0.5 * s.durum_u["Q"] if "Q" in s.durum_u else 0)
        s.otele += [(i, f"G + 0.5Q + {a}", yk_, float(np.hypot(*(v[6 * n2 + q] - v[6 * n1 + q] for q in (0, 1))))) for i, n1, n2, yk_ in C.parca]
    s.t2 = _genel(C, bir, TW, WW, P, dep, s, fk, uk, T_, maske)
    if y["cati"].get("panel") and s.t2:
        _panel(M, s, dep)
    if not all(np.isfinite(v).all() for v in (s.f, s.u, *([dep["f"][0], dep["f"][1]] if dep else []), *([s.t2["f"], s.t2["ek"]] if s.t2 else []))):
        raise RuntimeError("Hesapta geçersiz sayı oluştu. Sonuç güvenilir olmadığı için gösterilmiyor.")
    s.pdelta, s.durum_yuk = ek, {a: yk[:, k] / 1e3 for k, a in enumerate(durum)}
    if C.kaba:
        s.varsayim.append("Kesit değerleri Tekla'da yok, dış ölçülerden yaklaşık alındı: " + ", ".join(C.kaba))
    for b in B:
        n = len(b.cubuklar) - len(b.pay)
        if n:
            s.varsayim.append(f"{b.baslik}: {n} çubuğa yük verilmedi, çünkü komşusu çok uzak (döşemesiz/boşluk sayıldı). Yük verilen alan {b.alan:.0f} m²; orada döşeme varsa hesap eksik kalır.")
    s.varsayim += [f"{len(M.bagsiz)} çubuk hiçbir mesnete ulaşmadığı için hesaba girmedi (3B’de “Mesnete bağlı değil” listesine bakın)."] * bool(M.bagsiz)
    n = sum(v != KAPLAMA for v in M.haric.values())
    s.varsayim += [f"{n} parça (hazır merdiven vb.) hesaba girmedi; ağırlıkları ve taşıdıkları yük elle eklenmeli."] * bool(n)
    n = len(M.haric) - n
    s.varsayim += [f"{n} kaplama paneli çubuk sayılmadı; ağırlıkları “Kaplama ağırlığı” kutusuna girilen değerle hesaba girer."] * bool(n)
    s.varsayim += ["Alın levhası, taban plakası ve ankraj, cıvata ve beton sınıfı seçilirse kontrol edilir; mafsallı kiriş ve aşık uçlarının levha ve kaynakları ile temel donatısı kontrol edilmiyor. TBDY Bölüm 9'un detay kuralları “Deprem detayı” tablosunda ayrıca yazılır, doluluk oranına katılmaz."]
    return s


def _fiktif(C, TW):
    """Fiktif yatay yukler 0.002 Yi (CYTHYE 6.2.2.2): her birlesim icin x ve y dogrultusu yan yana."""
    out = np.zeros((6 * len(C.X), 2 * len(TW)))
    for k, (w, f) in enumerate(TW):
        out[0::6, 2 * k] = out[1::6, 2 * k + 1] = 0.002 * np.abs(C.yuk(w, f)[2::6])
    return out


def _ikinci_mertebe(M, C, u1, u2, d, dep):
    """TBDY 4.9.2: [(teta, beta)] x ve y icin; gerekirse deprem kuvvetlerini buyutur. Dusey yuke orantili yatay yukte
    1. ve 2. mertebe (P-Delta) kat otelemelerinin orani 1 - teta'dir; en agir dusey birlesim kullanilir (guvenli taraf).
    u1, u2: her capraz durumu icin ayri cozum; buyuk teta alinir."""
    kat = {}
    for p in C.parca:
        kat.setdefault(round(float(M.dugumler[p[1]][2]) / 600), []).append(p)
    out = []
    for q in (0, 1):
        t = 0.0
        for L in kat.values():
            a, b = (6 * np.array([p[k] for p in L]) + q for k in (1, 2))
            for ua, ub in zip(u1, u2):
                x, z = (np.abs(u[b, q::2] - u[a, q::2]).mean(0) for u in (ua, ub))
                t = max(t, float((1 - x / np.maximum(z, 1e-12))[z > 1e-9].max(initial=0.0)))
        R, D = d["R" + "xy"[q]], d["D" + "xy"[q]]
        be = 1.0 if t <= 0.12 * D / R else max(0.88 + R / D * t, 1.0)   # Denk. 4.36, 4.37 (celikte Ch = 1)
        dep["f"][q] = dep["f"][q] * be
        dep["yon"][q]["ikinci"] = be
        for r in dep["R"].values():
            r[q] *= be
        out.append((t, be))
    return out


def _genel(C, bir, TW, WW, P, dep, s, fk, u1, T_, maske):
    """Genel analiz yontemi (CYTHYE 6.2, 6.3): rijitlikler 0.80, fiktif yuk 0.002 Yi. Cerceveyi eski haline getirir."""
    yatay = [k for k, (_, b, e) in enumerate(bir) if e or any(a[0] == "W" for a in b)]
    F = np.array([C.yuk(w, f) for w, f in TW]).T
    try:
        q, b2 = 0.0, 1.0
        for m_, u_ in zip(maske, u1):
            C.hazirla(P, 0.8, m_)
            uf = C.coz(fk)[0]
            q = np.maximum(q, np.abs(C.kuvvet(uf)))
            # B2: 2. mertebe / 1. mertebe oteleme; u1 0.8'siz oldugundan bolunur
            b2 = max(b2, *(np.abs(uf[d::6, d::2]).max() / max(np.abs(u_[d::6, d::2]).max() / 0.8, 1e-9) for d in (0, 1)))
        if maske[0] is not None:
            C.hazirla(P, 0.8)
        u, _, kp = T_.coz(F, 0.8)
        f = T_.kuvvet(u, kp, WW)
    except Oynak:
        s.varsayim.append("DİKKAT: Azaltılmış rijitlikle (genel analiz yöntemi) sistem düşey yükte burkuluyor; kesit kontrolü yapılamadı.")
        return None
    finally:
        C.hazirla(P)
    ek = np.maximum(q[:, :, 0::2], q[:, :, 1::2])            # iki dogrultu ayni anda etkimez
    if b2 <= 1.7:                                            # 6.2.2.2(a): yalniz dusey birlesimlerde
        ek[:, :, yatay] = 0.0
    for k, (_, _, e) in enumerate(bir):
        if e:
            ek[:, :, k] += s.deprem_f(e)
    return {"f": f, "ek": ek, "b2": float(b2)}


def _panel(M, s, dep):
    """Asiklar arasinda makasin yandan egilmesini cati paneli tasir (kullanicinin secimi). Panele dusen kuvvet: makasin
    iki asik arasinda tasidigi yanal kesme; asiklarin iki yandaki yarim acikliklarina yayilir."""
    komsu, pay = {}, {}
    for a, b in s.C.kol:
        komsu.setdefault(a, set()).add(b)
        komsu.setdefault(b, set()).add(a)
    for c in M.cubuklar.values():
        if c.tur == "asik" and c.id not in M.bagsiz:
            for (a, i), (b, j) in zip(c.dugum, c.dugum[1:]):
                for n in (i, j):
                    pay[n] = pay.get(n, 0.0) + (b - a) / 2
    el = {}
    for q, (i, a, _) in enumerate(s.C.meta):
        if M.cubuklar[i].tur == "makas":
            el.setdefault(i, []).append((a, q))
    fark = np.maximum(*(s.deprem_f(e, True) - s.deprem_f(e) for e in (1, 2))) if dep else np.zeros(s.f.shape[:2])
    en = [0.0, 0.0, 0.0]
    f, ek = s.t2["f"], s.t2["ek"]
    for L in el.values():
        L = [q for _, q in sorted(L)]
        n = [s.C.el[L[0]][0]] + [s.C.el[q][1] for q in L]
        A = [sum(pay.get(k, 0.0) for k in {x, *komsu.get(x, ())}) for x in n]
        ic = [k for k, a in enumerate(A) if a > 0]
        if len(ic) < 2:
            continue
        s.panel |= set(L[ic[0]:ic[-1]])
        for k, j in zip(ic, ic[1:]):
            for q in L[k:j]:
                if s.C.meta[q][2] - s.C.meta[q][1] < 400:    # capraz uclari ya da mahya: birlesim icindeki yerel kuvvet
                    continue
                V = max(float((np.abs(f[q, u]) + ek[q, u]).max()) for u in (1, 7)) / 1e3
                D, a = V + float(max(fark[q, 1], fark[q, 7])) / 1e3, min(A[k], A[j]) / 1e3
                en = [max(en[0], V), max(en[1], V / a), max(en[2], D / a)]
    if s.panel:
        s.panel_kuvvet = tuple(en)
        s.varsayim.insert(0, f"Makasların aşıklar arasında yandan eğilmesini çatı panelinin taşıdığı kabul edildi (sizin seçiminiz). Bunun için panel ve vidaları düzlemi içinde en çok {en[1]:.1f} kN/m taşımalı"
                          + (f", D katı depremde {en[2]:.1f} kN/m" if dep else "") + "; üretici değeriyle ayrıca doğrulanmalı.")


def kolon_parcalari(M, kotlar):
    """Kolonlarin kat kotlari arasindaki parcalari: [(cubuk, alt dugum, ust dugum, yukseklik)]."""
    out = []
    for c in M.cubuklar.values():
        if c.tur != "kolon" or c.id in M.bagsiz or len(c.dugum) < 2:
            continue
        D = sorted((float(M.dugumler[n][2]), n) for _, n in c.dugum)
        v = [D[0]]
        for z, n in D[1:-1]:
            if any(abs(z - k) < 400 for k in kotlar) and z - v[-1][0] > 1500 and D[-1][0] - z > 1500:
                v.append((z, n))
        v.append(D[-1])
        out += [(c.id, a[1], b[1], b[0] - a[0]) for a, b in zip(v, v[1:]) if b[0] - a[0] > 1500]
    return out


def _deprem(M, C, Y, d, S):
    """Mod birlestirme (TBDY 4.8.2, EK 4B), taban kesmesi buyutmesi 4.8.4, %5 dismerkezlik 4.5.10."""
    n = len(C.X)
    w = np.zeros(n)
    for a, k in (("G", 1.0), ("Q", d["n"]), ("S", tr.KAR_KUTLE)):
        if a in Y.W or a in Y.F:
            w -= k * C.yuk(Y.W.get(a), Y.F.get(a))[2::6]
    w = np.maximum(w, 0)
    for q in M.mesnetler:
        w[q] = 0
    m = w / (tr.G0 * 1000)
    T, U, g, oran = C.modlar(m)
    if min(oran.sum(1)) < tr.KUTLE_KATILIM:
        raise RuntimeError(f"Modal analiz yatay kütlenin yalnız %{min(oran.sum(1)) * 100:.0f} kadarını yakaladı (en az %95 gerekir). Oynak veya bağlantısız bir bölüm olabilir.")
    ro = cqc(T)
    om = 2 * np.pi / T
    fm = C.kuvvet(U)                                         # (eleman, 12, mod)
    mt = m.sum()
    H = (M.dugumler[:, 2].max() - min(M.dugumler[q][2] for q in M.mesnetler)) / 1000
    TpA = tr.CT_CELIK * H**0.75
    out = {"T": T, "oran": oran, "W_kN": mt * tr.G0, "TpA": TpA, "SDS": S.SDS, "SD1": S.SD1, "TB": S.TB, "m": m, "D": (d["Dx"], d["Dy"]), "otele": [], "yon": [], "sekil": [], "f": [], "u": [], "R": {}, "burulma": [], "SaR": []}
    kare = lambda A: np.sqrt(np.maximum(np.einsum("...k,kl,...l->...", A, ro, A, optimize=True), 0))
    Rmod = C.K @ U
    for q in (0, 1):
        R_, D_ = (d["Rx"], d["Dx"]) if q == 0 else (d["Ry"], d["Dy"])
        sa = np.array([S.SaR(t, R_, D_, d["I"]) for t in T]) * tr.G0 * 1000
        sd = g[q] * sa / om**2
        Vt = float(np.sqrt(max((g[q] ** 2 * sa) @ ro @ (g[q] ** 2 * sa), 0)))
        Tp = float(T[np.argmax(oran[q])])
        Th = min(Tp, 1.4 * TpA)                              # 4.7.3.2
        Vte = float(mt * tr.G0 * 1000 * max(S.SaR(Th, R_, D_, d["I"]), 0.04 * d["I"] * S.SDS))   # Denk. 4.19
        be = max(1.0, tr.GAMMA_E * Vte / Vt)
        f, u = kare(fm * sd) * be, kare(U * sd) * be
        # %5 dismerkezlik: toplam torku Vte * 0.05 * L olan dugum kuvvetleri
        X = M.dugumler
        c = 1 - q
        L = float(np.ptp(X[:, c]))
        hz = m * np.maximum(X[:, 2] - X[:, 2].min(), 0)
        kol = X[:, c] - (hz @ X[:, c]) / hz.sum()
        P = np.zeros(6 * n)
        if hz @ kol**2 > 1e-6 * hz.sum() * max(L, 1.0) ** 2:    # butun kutle ayni hizadaysa (tek cerceve) burulma kolu yok
            P[q::6] = hz * kol / (hz @ kol**2) * Vte * 0.05 * L
        out["burulma"].append(P)
        out["SaR"].append(lambda t, R_=R_, D_=D_: S.SaR(t, R_, D_, d["I"]))
        ue, Re = C.coz(P)
        f, u = f + np.abs(C.kuvvet(ue[:, 0])), u + np.abs(ue[:, 0])
        # goreli kat otelemesi 4.9.1: en az taban kesmesi buyutmesi (be) girmez
        if C.parca:
            n1, n2 = (6 * np.array([p[k] for p in C.parca]) + q for k in (1, 2))
            du = kare((U[n2] - U[n1]) * sd) + np.abs(ue[n2, 0] - ue[n1, 0])
            lam = 1.0
            if d.get("ss3") and d.get("s13"):                # DD-3 / DD-2 spektral ivme orani
                lam = min(tr.Spektrum(d["ss3"], d["s13"], d["zemin"]).Sae(Tp) / S.Sae(Tp), 1.0)
            out["otele"] += [(p[0], q, p[3], float(v), float(lam * R_ / d["I"] * v / p[3])) for p, v in zip(C.parca, du)]
            out["lam"] = max(out.get("lam", 0.0), lam)
        out["f"].append(f)
        out["u"].append(u)
        tr_ = C.mesnet_tepkisi(Rmod * sd)
        te = C.mesnet_tepkisi(Re)
        for k in tr_:
            out["R"].setdefault(k, np.zeros((2, 6)))[q] = kare(tr_[k]) * be + np.abs(te[k][:, 0])
        b = U[:, int(np.argmax(oran[q]))]
        out["sekil"].append(b / np.abs(b.reshape(-1, 6)[:, :3]).max() * u.reshape(-1, 6)[:, :3].max())
        out["yon"].append({"Tp": Tp, "Vt": Vt / 1e3, "Vte": Vte / 1e3, "beta": be, "katilim": float(oran[q].sum())})
    return out


def _alan(f, wz, L, iv, im, isaret):
    """Eleman icinde en buyuk |moment|: uclar + kesme sifir noktasi. f (eleman, 12, durum), wz (eleman, durum)."""
    V, M0, L = f[:, iv], f[:, im], L[:, None]
    m = lambda x: M0 + isaret * (V * x + wz * x * x / 2)
    with np.errstate(all="ignore"):
        x = np.where(np.abs(wz) > 1e-9, -V / wz, 0.0)
    ic = np.where((x > 0) & (x < L), np.abs(m(np.clip(x, 0, L))), 0.0)
    return np.maximum(np.maximum(np.abs(M0), np.abs(f[:, im + 6])), ic)


def cubuk_zarfi(s: Sonuc):
    """{cubuk: {N+: cekme, N-: basinc, V, My, Mz, sehim ve her birinin birlesimi}} kN, kNm."""
    C, Y = s.C, s.Y
    n = len(s.birlesim)
    f = s.f
    w = np.stack([np.einsum("eij,ej->ei", C.R3, sum((v * Y.W[a] for a, v in k.items() if a in Y.W), np.zeros((len(C.el), 3)))) for _, k, _ in s.birlesim], -1)
    E = np.zeros_like(f)
    for k in range(n):
        if s.birlesim[k][2]:
            E[:, :, k] = s.deprem_f(s.birlesim[k][2])
    uc = lambda q: np.maximum(E[:, q], E[:, q + 6])
    d = {"cekme": np.maximum(-f[:, 0] + E[:, 0], f[:, 6] + E[:, 6]), "basinc": np.maximum(f[:, 0] + E[:, 0], -f[:, 6] + E[:, 6]),
         "V": np.maximum(np.hypot(np.abs(f[:, 1]) + E[:, 1], np.abs(f[:, 2]) + E[:, 2]), np.hypot(np.abs(f[:, 7]) + E[:, 7], np.abs(f[:, 8]) + E[:, 8])),
         "My": _alan(f, w[:, 2], C.L, 2, 4, 1) + uc(4), "Mz": _alan(f, w[:, 1], C.L, 1, 5, -1) + uc(5)}
    out = {}
    bol = {"cekme": 1e3, "basinc": 1e3, "V": 1e3, "My": 1e6, "Mz": 1e6}
    en = {a: (np.maximum(v.max(1), 0) / bol[a], v.argmax(1)) for a, v in d.items()}
    for q, (i, _, _) in enumerate(C.meta):
        o = out.setdefault(i, {a: (0.0, "") for a in d})
        for a, (v, k) in en.items():
            if a == "basinc" and i in getattr(s, "cekme", ()):
                continue
            if v[q] > o[a][0]:
                o[a] = (float(v[q]), s.birlesim[k[q]][0])
    return out


def mesnet_zarfi(s: Sonuc):
    """{dugum: {basinc, cekme, V, M}} (deger kN/kNm, birlesim)."""
    out = {}
    for n, r in s.R.items():
        E = np.zeros_like(r)
        for k, (_, _, dep) in enumerate(s.birlesim):
            if dep:
                E[:, k] = dogrultu(*s.deprem["R"][n], dep)
        d = {"basinc": (r[2] + E[2]) / 1e3, "cekme": (-r[2] + E[2]) / 1e3, "V": np.hypot(np.abs(r[0]) + E[0], np.abs(r[1]) + E[1]) / 1e3, "M": np.hypot(np.abs(r[3]) + E[3], np.abs(r[4]) + E[4]) / 1e6}
        out[n] = {a: (max(float(v.max()), 0.0), s.birlesim[int(v.argmax())][0]) for a, v in d.items()}
    return out


def sekil(s: Sonuc, u, w=None, nokta=6):
    """Sekil degistirmis eksenler: (eleman, nokta+1, 3) yer degistirme. w verilirse eleman ici sehim de eklenir."""
    C = s.C
    x = np.linspace(0, 1, nokta + 1)
    U = np.asarray(u).reshape(-1, 6)[:, :3]
    i, j = np.array([e[0] for e in C.el]), np.array([e[1] for e in C.el])
    d = U[i][:, None] * (1 - x)[None, :, None] + U[j][:, None] * x[None, :, None]
    f = C.kuvvet(np.asarray(u), w)
    yl = np.zeros((len(C.el), 3)) if w is None else np.einsum("eij,ej->ei", C.R3, w)
    L = C.L[:, None]
    X = x[None] * L
    for (iv, im, k, I, sg) in ((2, 4, 2, "Iy", 1), (1, 5, 1, "Iz", -1)):
        EI = np.array([getattr(e[2], I) for e in C.el])[:, None] * E_
        g = lambda X: (sg * f[:, im, None] * X**2 / 2 + f[:, iv, None] * X**3 / 6 + yl[:, k, None] * X**4 / 24) / EI
        d += (g(X) - g(L) * x[None])[:, :, None] * C.R3[:, None, k]
    return d
