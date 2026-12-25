"""Yuklerin kurulmasi, birlesimler, statik + modal analiz. Token harcamaz, internete cikmaz. Birim: N, mm."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

from . import kompozit
from .codes import tr
from .model.kur import KAPLAMA
from .loads.alan import bolgeler, elemana
from .solver.cerceve import Oynak, cqc, modelden

DURUM = {"G": "Sabit yük (kendi ağırlığı dahil)", "Q": "Kat hareketli yükü", "Qr": "Çatı hareketli yükü", "S": "Kar", "W+X": "Rüzgâr +X", "W-X": "Rüzgâr −X",
         "W+Y": "Rüzgâr +Y", "W-Y": "Rüzgâr −Y", "Wi": "Rüzgâr iç basıncı (cpi = 1)"}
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
            "civata": {"sinif": None, "dis_disarida": False}, "ek": []}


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
    cub = sum(h.parts[i]["w"] for i in M.cubuklar if i not in M.bagsiz)
    ana = {h.parts[i]["main"] for i in M.bagsiz}             # bagsiz adanin levhalari da sayilmaz
    hep = sum(r["w"] for i, r in h.parts.items() if i not in M.haric and i not in M.bagsiz and r["main"] not in ana)
    kat = max(hep / cub, 1.0) if cub else 1.0
    if kat > 1.6:
        Y.varsayim.append(f"Levha ve küçük parçalar çubuk ağırlığının %{(kat - 1) * 100:.0f} kadarı; ağırlık çubuklara eşit yayıldı.")
    ekle("G", C.w0 * kat)
    Y.bilgi["celik_kN"] = float(-(C.w0[:, 2] * C.L).sum() * kat / 1e3)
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
    return {"qp": q, "H": H, "egim": e, "cpe_cati": tuple(r["cpe"] or tr.cpe_cati(max(e, 5))), "boy": ((b[0] - a[0]) / 1000, (b[1] - a[1]) / 1000)}


def _ruzgar(M, C, B, r, ekle, Y):
    i = Y.bilgi["ruzgar"] = ruzgar_bilgi(M, B, r)
    q, (cw, cl) = i["qp"], i["cpe_cati"]
    acik = [b.ad[5:] for b in B if b.tur == "cephe" and not r["cephe"].get(b.ad[5:], True)]
    kapali = {b.ad[5:]: b for b in B if b.tur == "cephe" and b.ad[5:] not in acik}
    if len(acik) >= 2:
        Y.varsayim.append("İki veya daha çok cephe açık: TS EN 1991-1-4 bu durumda sundurma/serbest duvar kurallarını (7.3, 7.4) ister, burada kapalı bina katsayıları kullanıldı.")
    Y.varsayim.append("Çatı ve cephe kenar şeritlerindeki yüksek rüzgâr emmesi (A, F, G bölgeleri) dahil değil; kaplama ve kenar aşıkları için ayrıca bakılmalı.")
    if i["egim"] > 5:
        Y.varsayim.append("Eğimli çatıda rüzgârın bastırma (pozitif cpe) durumu dahil değil; yalnız emme alındı.")
    for d, e, s in (("W+X", 0, 1), ("W-X", 0, -1), ("W+Y", 1, 1), ("W-Y", 1, -1)):
        yon = np.zeros(3)
        yon[e] = s
        D, E, yan = tr.cpe_duvar(i["H"], max(i["boy"][e], 1))
        k = max(1.0, tr.W_ENAZ / (q * (D - E)))              # CYTHYE en az 0.5 kN/m2
        w = 0
        for ad, b in kapali.items():
            c = float(b.yon @ yon)
            cp = D * k if c < -0.5 else E * k if c > 0.5 else yan
            w = w + elemana(b, C.meta, lambda gp, gg, n, cp=cp: -n * cp * q * gg * 1e-3)
        for b in B:
            if b.tur == "cati":
                w = w + elemana(b, C.meta, lambda gp, gg, n: -n * (cw if n @ yon < -0.01 else cl) * q * gg * 1e-3)
        ekle(d, w)
    if not acik:
        w = 0
        for b in B:
            if b.tur in ("cati", "cephe"):
                w = w + elemana(b, C.meta, lambda gp, gg, n: n * q * gg * 1e-3)
        ekle("Wi", w)


@dataclass
class Sonuc:
    C: object
    Y: Yukleme
    birlesim: list               # (ad, katsayi, deprem mi)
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
    t2: dict | None = None       # genel analiz yontemi (azaltilmis rijitlik + fiktif yuk) ic kuvvetleri; kesit tahkiki icin

    def zarf(self):
        """Eleman uc kuvvetlerinin en buyuk mutlak degeri (eleman, 12) ve hangi birlesim oldugu."""
        d = np.abs(self.f)
        for k, (_, _, e) in enumerate(self.birlesim):
            if e:
                d[:, :, k] += self.deprem_f()
        return d.max(2), d.argmax(2)

    def deprem_f(self):
        a, b = self.deprem["f"]
        return np.maximum(a + 0.3 * b, 0.3 * a + b)          # TBDY Denk. 4.9

    def deprem_fD(self):
        """Dayanim fazlaligi katsayisi D ile buyutulmus deprem (TBDY 9.2.6)."""
        a, b = (f * d for f, d in zip(self.deprem["f"], self.deprem["D"]))
        return np.maximum(a + 0.3 * b, 0.3 * a + b)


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
    ud, Rd = C.coz(Fd)
    tepki = C.mesnet_tepkisi(Rd)
    TR = sum(t[:3] for t in tepki.values())
    yk = np.array([[Fd[q::6, k].sum() for k in range(len(durum))] for q in range(3)])
    hata = float(np.abs(TR + yk).max() / max(np.abs(yk).max(), 1.0))
    if not np.isfinite(hata) or hata > 1e-3:
        raise RuntimeError(f"Yük ile mesnet tepkisi tutmadı (fark %{hata * 100:.2f}). Sonuç güvenilir olmadığı için gösterilmiyor.")
    if np.abs(ud[[q for q in range(len(ud)) if q % 6 < 3]]).max() > 5000:
        raise Oynak(int(np.abs(ud.reshape(-1, 6, ud.shape[1])[:, :3]).max((1, 2)).argmax()))
    # modal: 1. mertebe rijitlikle
    dep = None
    if sp_:
        ilerle("Deprem analizi (modlar)…")
        dep = _deprem(M, C, Y, d, sp_)
    # P-Delta: en agir dusey birlesimin eksenel kuvvetleriyle
    ilerle("Yük birleşimleri çözülüyor…")
    ag = max((k for _, k, e in bir if not any(a[0] == "W" for a in k)), key=lambda k: -C.yuk(*top(k))[2::6].sum())
    w, f = top(ag)
    u0 = C.coz(C.yuk(w, f))[0][:, 0]
    q0 = C.kuvvet(u0, w)
    P = np.minimum((q0[:, 6] - q0[:, 0]) / 2, 0.0)
    # narin caprazlar basincta egilip yuku birakir, sistemi cokertmez: P-Delta'da basinclari sayilmaz, burkulanlar yazilir
    cp = np.array([bool(CAPRAZ_AD.search(M.cubuklar[i].ad)) for i, _, _ in C.meta])
    boy = np.array([M.cubuklar[i].L for i, _, _ in C.meta])
    euler = np.array([math.pi**2 * 2.1e5 * min(e[2].Iy, e[2].Iz) for e in C.el]) / boy**2
    burkulan = sorted({C.meta[k][0] for k in np.flatnonzero(cp & (-P > euler))})
    P[cp] = 0.0
    try:
        C.hazirla(P)
        ek = 1.0
        u1 = C.coz(C.yuk(w, f))[0][:, 0]
        ek = float(np.abs(u1[0::6]).max() / max(np.abs(u0[0::6]).max(), 1.0))
    except Oynak as x:
        raise RuntimeError("Düşey yükler altında burkulma: taşıyıcı sistem bu yükleri P-Delta etkisiyle taşıyamıyor.") from x
    TW = [top(k) for _, k, _ in bir]
    WW = np.stack([w for w, _ in TW], -1)
    u, R = C.coz(np.array([C.yuk(w, f) for w, f in TW]).T)
    s = Sonuc(C, Y, bir, u, C.kuvvet(u, WW), C.mesnet_tepkisi(R), {a: ud[:, k] for k, a in enumerate(durum)}, {a: TR[:, k] / 1e3 for k, a in enumerate(durum)},
              dep, hata, Y.varsayim)
    if burkulan:
        s.varsayim.append(f"DİKKAT: {len(burkulan)} çapraz düşey yükte burkulacak kadar basınç alıyor ({', '.join(sorted({M.cubuklar[i].profil for i in burkulan}))}). "
                          "Hesapta yük taşımaya devam ettikleri kabul edildi; gerçekte eğilip yüklerini komşu elemanlara bırakırlar.")
    s.burkulan = burkulan
    ilerle("Kesit kontrolü için azaltılmış rijitlikle çözülüyor…")
    s.ust_tutulu = {i for b in B if b.tur == "kat" and y["kat"].get(b.ad, {}).get("diyafram") for i in b.tum if M.cubuklar[i].tur == "kiris" and M.cubuklar[i].yerel[2] > 0.9}
    if y["cati"].get("tutulu"):
        s.ust_tutulu |= {i for b in B if b.tur == "cati" for i in b.pay if M.cubuklar[i].tur == "asik" and M.cubuklar[i].yerel[2] > 0}
    s.kompozit = kompozit.bul(M, h, C, B, y)
    for a in [a for a in durum if a[:2] in ("W+", "W-")]:    # CYTHYE 15.1 (4): G + 0.5Q + W
        v = s.durum_u["G"] + s.durum_u[a] + (0.5 * s.durum_u["Q"] if "Q" in s.durum_u else 0)
        s.otele += [(i, f"G + 0.5Q + {a}", yk_, float(np.hypot(*(v[6 * n2 + q] - v[6 * n1 + q] for q in (0, 1))))) for i, n1, n2, yk_ in C.parca]
    s.t2 = _genel(C, bir, TW, WW, P, dep, s)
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
            s.varsayim.append(f"{b.baslik}: {n} çubuğa yük verilmedi, çünkü komşusu çok uzak (döşemesiz/boşluk sayıldı).")
    s.varsayim += [f"{len(M.bagsiz)} çubuk hiçbir mesnete ulaşmadığı için hesaba girmedi (3B’de “Mesnete bağlı değil” listesine bakın)."] * bool(M.bagsiz)
    n = sum(v != KAPLAMA for v in M.haric.values())
    s.varsayim += [f"{n} parça (hazır merdiven vb.) hesaba girmedi; ağırlıkları ve taşıdıkları yük elle eklenmeli."] * bool(n)
    n = len(M.haric) - n
    s.varsayim += [f"{n} kaplama paneli çubuk sayılmadı; ağırlıkları “Kaplama ağırlığı” kutusuna girilen değerle hesaba girer."] * bool(n)
    s.varsayim += ["Kaynaklar, levhalar, moment aktaran alın levhaları, taban plakası, ankraj ve temel kontrol edilmiyor. TBDY Bölüm 9'dan yalnız kolonların D ile büyütülmüş eksenel kuvveti ve cıvata kuvvetleri kullanılıyor; enkesit sınırları, ek ve birleşim detayı kuralları kontrol edilmiyor."]
    return s


def _genel(C, bir, TW, WW, P, dep, s):
    """Genel analiz yontemi (CYTHYE 6.2, 6.3): rijitlikler 0.80, fiktif yuk 0.002 Yi. Cerceveyi eski haline getirir."""
    n = 6 * len(C.X)
    yatay = [k for k, (_, b, e) in enumerate(bir) if e or any(a[0] == "W" for a in b)]
    F = np.array([C.yuk(w, f) for w, f in TW]).T
    fk = np.zeros((n, 2 * len(bir)))
    for d in (0, 1):
        fk[d::6, d::2] = 0.002 * np.abs(F[2::6])
    u1 = C.coz(fk)[0]
    try:
        C.hazirla(P, 0.8)
        u = C.coz(F)[0]
        uf = C.coz(fk)[0]
        f = C.kuvvet(u, WW)
        q = np.abs(C.kuvvet(uf))
    except Oynak:
        s.varsayim.append("DİKKAT: Azaltılmış rijitlikle (genel analiz yöntemi) sistem düşey yükte burkuluyor; kesit kontrolü yapılamadı.")
        return None
    finally:
        C.hazirla(P)
    # B2: 2. mertebe / 1. mertebe oteleme; u1 0.8'siz oldugundan bolunur
    b2 = max((np.abs(uf[d::6, d::2]).max() / max(np.abs(u1[d::6, d::2]).max() / 0.8, 1e-9) for d in (0, 1)), default=1.0)
    ek = np.maximum(q[:, :, 0::2], q[:, :, 1::2])            # iki dogrultu ayni anda etkimez
    if b2 <= 1.7:                                            # 6.2.2.2(a): yalniz dusey birlesimlerde
        ek[:, :, yatay] = 0.0
    if dep:
        e = s.deprem_f()
        for k, (_, _, d) in enumerate(bir):
            if d:
                ek[:, :, k] += e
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
    fark = s.deprem_fD() - s.deprem_f() if dep else np.zeros(s.f.shape[:2])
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
            if s.C.meta[L[j - 1]][2] - s.C.meta[L[k]][1] < 400:   # mahyada ya da capraz baglantisinda yan yana noktalar: birlesim icindeki yerel kuvvet
                continue
            for q in L[k:j]:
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
    out = {"T": T, "oran": oran, "W_kN": mt * tr.G0, "TpA": TpA, "SDS": S.SDS, "SD1": S.SD1, "TB": S.TB, "m": m, "D": (d["Dx"], d["Dy"]), "otele": [], "yon": [], "sekil": [], "f": [], "u": [], "R": {}}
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
    if s.deprem:
        e = s.deprem_f()
        for k in range(n):
            if s.birlesim[k][2]:
                E[:, :, k] = e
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
            if v[q] > o[a][0]:
                o[a] = (float(v[q]), s.birlesim[k[q]][0])
    return out


def mesnet_zarfi(s: Sonuc):
    """{dugum: {basinc, cekme, V, M}} (deger kN/kNm, birlesim)."""
    out = {}
    e = {n: np.maximum(r[0] + .3 * r[1], .3 * r[0] + r[1]) for n, r in s.deprem["R"].items()} if s.deprem else {}
    for n, r in s.R.items():
        E = np.zeros_like(r)
        for k, (_, _, dep) in enumerate(s.birlesim):
            if dep:
                E[:, k] = e[n]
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
        EI = np.array([getattr(e[2], I) for e in C.el])[:, None] * 210000.0
        g = lambda X: (sg * f[:, im, None] * X**2 / 2 + f[:, iv, None] * X**3 / 6 + yl[:, k, None] * X**4 / 24) / EI
        d += (g(X) - g(L) * x[None])[:, :, None] * C.R3[:, None, k]
    return d
