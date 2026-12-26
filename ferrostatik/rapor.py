"""Sonuc tablolari ve rapor metni (HTML). Pencereden bagimsiz; PDF'e ui/pencere.py cevirir."""
from __future__ import annotations

import csv
import html
from dataclasses import dataclass, field
from datetime import date

import numpy as np

from . import analiz as an
from .codes import tr

SINIR_A, SINIR_B = 0.008 * 0.5, 0.016 * 0.5                  # TBDY Denk. 4.34a/b, celikte kappa = 0.5


def yaz(v, n=2):
    return "" if v is None else f"{v:.{n}f}".rstrip("0").rstrip(".").replace(".", ",") if n else f"{v:.0f}"


@dataclass
class Tablo:
    ad: str
    kolon: list
    satir: list = field(default_factory=list)                # [(oran, cubuk, [hucre])]
    not_: str = ""


def _grupla(T, M, ek=lambda i: ()):
    g = {}
    for i, x in T.items():
        c = M.cubuklar[i]
        g.setdefault((c.ad or "Adsız", c.profil, *ek(i)), []).append((x.oran, i, x))
    return sorted(((k, sorted(v, key=lambda q: -q[0])) for k, v in g.items()), key=lambda q: -q[1][0][0])


def _adet(v):
    a = sum(q[0] > 1 for q in v)
    return f"{len(v)}" + (f" ({a} aşıyor)" if a else "")


def kesit(T, M):
    t = Tablo("Kesit kontrolü", ["Parça", "Profil", "Doluluk", "Belirleyen", "Birleşim", "λ", "N kN", "My kNm", "Mz kNm", "Adet"],
              not_="Çelik Yapılar Yönetmeliği, YDKT, genel analiz yöntemi. N: basınç artı.")
    for (ad, p), v in _grupla({i: x for i, x in T.items() if x.oran is not None}, M):
        o, i, x = v[0]
        t.satir.append((o, i, [ad, p, yaz(o), x.neden, x.birlesim, yaz(x.lam, 0), yaz(x.N, 1), yaz(x.My, 1), yaz(x.Mz, 1), _adet(v)]))
    return t


def sehim(S, M):
    t = Tablo("Sehim", ["Parça", "Profil", "Oran", "Yük", "Sehim mm", "Açıklık m", "Sınır", "Sınır mm", "Adet"],
              not_="Çelik Yapılar Yönetmeliği 15.2: hareketli yükte kat L/360, çatı L/240; toplam yükte L/300; konsol L/150. Ters sehim (kiriş ortasının baştan yukarı kaldırılması) ve sünme sayılmadı.")
    for (ad, p), v in _grupla(S, M):
        o, i, x = v[0]
        t.satir.append((o, i, [ad, p, yaz(o), x.birlesim, yaz(x.mm, 1), yaz(x.L / 1000), ("konsol " if x.konsol else "") + f"L/{x.sinir}", yaz(x.L / x.sinir, 1), _adet(v)]))
    return t


def civata(L, say, M, sinif, dis_disarida=False):
    t = Tablo("Cıvata", ["Parça", "Profil", "Cıvata", "Oran", "Belirleyen", "Birleşim", "N kN", "V kN", "Dayanım kN/adet", "Uç sayısı"])
    if not sinif:
        t.not_ = "Cıvata sınıfı seçilmedi. Yükler bölümünden seçip yeniden analiz edin."
        return t
    g = {}
    for x in L:
        c = M.cubuklar[x.cubuk]
        g.setdefault((c.ad or "Adsız", c.profil, f"{x.adet}M{x.cap:.0f}"), []).append((x.oran, x.cubuk, x))
    for k, v in g.items():
        o, i, x = max(v, key=lambda q: q[0])
        t.satir.append((o, i, [*k, yaz(o), x.neden, x.birlesim, yaz(x.N, 1), yaz(x.V, 1), yaz(x.dayanim, 1), _adet(v)]))
    t.satir.sort(key=lambda q: -q[0])
    t.not_ = (f"Sınıf {sinif}, cıvata dişinin kesme düzleminin {'dışında' if dis_disarida and sinif in ('8.8', '10.9') else 'içinde'} olduğu kabul edildi. Depremde kuvvet D katıyla alındı (TBDY 9.7.2). Yalnız mafsallı uçlar kontrol edilir: {say['rijit']} moment aktaran uç ile "
              f"{say['bakilmayan']} uca (aşık, karışık bağlantı) bakılmadı. Moment aktaran uçlar “Alın levhası” tablosundadır. Bu tabloda levha, kaynak ve kaldırma (prying) etkisi dahil değil.")
    if sinif not in ("8.8", "10.9"):
        t.not_ += " TBDY 9.2.3.2, deprem yükü alan elemanların birleşimlerinde 8.8 veya 10.9 cıvata ister."
    return t


def alin(L, say, M, sinif):
    t = Tablo("Alın levhası", ["Parça", "Profil", "Bağlandığı", "Levha", "Cıvata", "Oran", "Belirleyen", "Birleşim", "M kNm", "Dayanım kNm", "V kN", "Uç sayısı"])
    if not sinif:
        t.not_ = "Cıvata sınıfı seçilmedi. Yükler bölümünden seçip yeniden analiz edin."
        return t
    g = {}
    for x in L:
        c = M.cubuklar[x.cubuk]
        g.setdefault((c.ad or "Adsız", c.profil, M.cubuklar[x.karsi].profil, x.levha, x.civata), []).append((x.oran, x.cubuk, x))
    for k, v in g.items():
        o, i, x = max(v, key=lambda q: q[0])
        t.satir.append((o, i, [*k, yaz(o), x.neden, x.yuk, yaz(x.M, 1), yaz(x.Md, 1), yaz(x.V, 1), _adet(v)]))
    t.satir.sort(key=lambda q: -q[0])
    zayif = sum(x.Md < x.Mp for x in L if M.cubuklar[x.karsi].tur == "kolon")
    t.not_ = (f"Sınıf {sinif}. Çekme bölgesi TS EN 1993-1-8 (T parçası, kaldırma etkisi dahil), diğerleri Çelik Yapılar Yönetmeliği 13. Kaynak ölçüsü dikiş ayağı sayıldı; kaynak dolgusu ana metal kadar dayanımlı alındı. "
              "Kolon gövdesine ek levha varsa sayılmadı.")
    if zayif:
        t.not_ += (f" TBDY 9.4.2.1, deprem çerçevesinde birleşimin kirişin olası plastik momentini (Ry, Cpr ile) taşımasını ister; {zayif} kolon birleşimi bu değerin altında. Bu kural orana katılmadı, statik sorumlusu değerlendirmeli.")
    if say:
        t.not_ += " Bakılmayan uçlar: " + "; ".join(f"{k} ({n})" for k, n in sorted(say.items(), key=lambda q: -q[1])) + "."
    return t


def baglanti(L, say, M):
    t = Tablo("Guse levhaları", ["Parça", "Profil", "Levha", "Bağlantı", "Oran", "Belirleyen", "Birleşim", "N kN", "Dayanım kN", "Uç sayısı"])
    g = {}
    for x in L:
        c = M.cubuklar[x.cubuk]
        g.setdefault((c.ad or "Adsız", c.profil, x.levha, x.tip), []).append((x.oran, x.cubuk, x))
    for k, v in g.items():
        o, i, x = max(v, key=lambda q: q[0])
        t.satir.append((o, i, [*k, yaz(o), x.neden, x.yuk, yaz(x.N, 1), yaz(x.dayanim, 1), _adet(v)]))
    t.satir.sort(key=lambda q: -q[0])
    t.not_ = ""
    d = [x for x in L if x.kenar and x.kenar[1] > 1]
    if d:
        x = max(d, key=lambda q: q.kenar[1])
        t.not_ = (f"Dikkat: {len(d)} uçta guse, kaynak girilmemiş bir kenarıyla başka parçaya değiyor ({', '.join(sorted({q.kenar[0] for q in d}))}). En kötüsünde kaynak oranı {yaz(x.kenar[1])}; "
                  f"o kenar da aynı ölçüde kaynaklanırsa {yaz(x.kenar[2])}. Modeldeki kaynakları kontrol edin. ")
    t.not_ += ("Çelik Yapılar Yönetmeliği 7.1.3, 13.2 ve 13.4; kuvvet levhada 30° yayılır (Whitmore). Deprem D ile büyütülür, çaprazın kendi olası dayanımıyla sınırlanır (TBDY 9.7.5). Basınçta levha tek kenarı tutulu sayılır (K = 1,2); üst üste binen iki levhanın "
               "kaçıklığından doğan moment, rijitlikleri oranında paylaştırılır. Kaynak ölçüsü dikiş ayağı sayıldı.")
    for n in dict.fromkeys(n for x in L for n in x.notlar):
        t.not_ += f" {n}" + (f" ({sum(n in x.notlar for x in L)} uç)" if "tek taraf" in n else "")
    if say:
        t.not_ += " Bakılmayan uçlar: " + "; ".join(f"{k} ({n})" for k, n in sorted(say.items(), key=lambda q: -q[1])) + "."
    return t


def detay(L, say, M, d):
    t = Tablo("Deprem detayı", ["Kural", "TBDY", "Parça", "Profil", "Değer", "Sınır", "Oran", "Sonuç", "Adet"])
    g = {}
    for x in L:
        c = M.cubuklar[x.cubuk]
        g.setdefault((x.kural, x.madde, c.ad or "Adsız", c.profil), []).append((x.oran, x.cubuk, x))
    for k, v in g.items():
        o, i, x = max(v, key=lambda q: q[0])
        t.satir.append((o, i, [*k, x.deger, x.sinir, yaz(o) if o < 9.9 else "–", "Uygun" if o <= 1 else "Uymuyor", _adet(v)]))
    t.satir.sort(key=lambda q: -q[0])
    ad = lambda R: "yüksek" if R > 4 else "sınırlı"
    t.not_ = (f"Süneklik düzeyi R katsayısından alındı (Tablo 4.1): X yönü {ad(d['Rx'])}, Y yönü {ad(d['Ry'])}. " + ("Karma sistemde moment aktaran çerçeve sınırlı olabilir; burada hepsine yüksek düzeyin sınırı uygulandı. " if max(d["Rx"], d["Ry"]) in (5, 6) else "")
              + "Bunlar dayanım değil detay kurallarıdır; deprem taşıyan çerçeve ve çaprazlara bakılır. Birleşim levhasının denenmiş detay koşulu (Ek 9B), kaynak türü, cıvata önçekmesi, eklerin dayanımı"
              + (", çaprazların mekanizma kuvvetleri (9.6.2) ve net kesiti (9.6.3.4)" if max(d["Rx"], d["Ry"]) > 4 else "") + " kontrol edilmez.")
    if say:
        t.not_ += " Bakılmayanlar: " + "; ".join(f"{k} ({n})" for k, n in sorted(say.items(), key=lambda q: -q[1])) + "."
    return t


def taban(L, say, M, y):
    t = Tablo("Kolon ayağı", ["Kolon", "Profil", "Taban plakası", "Ankraj", "Oran", "Belirleyen", "Birleşim", "N kN", "M kNm", "V kN", "Ankraj çekmesi kN", "Donatısız beton", "Kare temel m", "Adet"])
    if not (y or {}).get("fck"):
        t.not_ = "Beton sınıfı seçilmedi. Yükler bölümünden seçip yeniden analiz edin."
        return t
    g = {}
    for x in L:
        c = M.cubuklar[x.cubuk]
        g.setdefault((c.ad or "Adsız", c.profil, x.levha, x.ankraj), []).append((x.oran, x.cubuk, x))
    for k, v in g.items():
        o, i, x = max(v, key=lambda q: q[0])
        b = max((q[2] for q in v), key=lambda q: q.koni or 0)
        te = max((q[2].temel or 0 for q in v))
        t.satir.append((o, i, [*k, yaz(o), x.neden, x.yuk, yaz(x.N, 0), yaz(x.M, 0), yaz(x.V, 0), yaz(max(q[2].T for q in v), 0),
                               "–" if b.koni is None else yaz(b.koni) + (f" ({b.beton})" if b.beton else ""), "" if not te else "8'den büyük" if te == float("inf") else yaz(te), _adet(v)]))
    t.satir.sort(key=lambda q: -q[0])
    t.not_ = "Ankraj ve levha Çelik Yapılar Yönetmeliği 13.7 ve 13.8, levhanın eğilmesi akma çizgileriyle, beton TS EN 1992-4 (çatlaklı). Deprem, ayakta D ile büyütülür (TBDY 9.12). "
    en = max(L, key=lambda x: x.oran, default=None)
    if en and en.oran > 1 and 0 < en.olagan < 0.98 * en.oran:
        t.not_ += f"En büyük oran D ile büyütülmeden {yaz(en.olagan)} olur. "
    t.not_ += "“Donatısız beton” 1'i aşarsa ankraj kuvvetini ayak donatısı taşımalıdır; donatı kontrol edilmez. Ayak berkitmeleri rijit kabul edilir."
    if any(x.temel for x in L):
        t.not_ += " Temel boyutu, bağ kirişi olmayan kare tekil temel içindir; deprem 0,6·D ile büyütülür (TBDY 4.10.3.1)."
        z = max((x.zimba or 0 for x in L), default=0)
        t.not_ += f" En büyük zımbalama oranı {yaz(z)}."
    for n in dict.fromkeys(n for x in L for n in x.notlar if not n.startswith("ÇYTHYE")):
        t.not_ += " " + n
    k = sorted({n.split(":")[0] if ":" in n else n for x in L for n in x.notlar if n.startswith("ÇYTHYE")})
    if k:
        t.not_ += f" ÇYTHYE 13.8'in çap, gömme veya kenar şartını tutmayan ayak: {sum(any(n.startswith('ÇYTHYE') for n in x.notlar) for x in L)} (parça bilgisinde yazar)."
    if say:
        t.not_ += " Bakılmayan ayaklar: " + "; ".join(f"{k} ({n})" for k, n in say.items()) + "."
    return t


def otele(s, M):
    t = Tablo("Kat ötelemesi", ["Kolon", "Profil", "Yük", "Kolon parçası m", "Öteleme mm", "Etkin oran", "Sınır (bitişik / esnek)", "Durum"])
    d = s.deprem
    if d and d["otele"]:
        g = {}
        for i, q, h, v, r in d["otele"]:
            c = M.cubuklar[i]
            g.setdefault((c.ad or "Adsız", c.profil, "Deprem " + "XY"[q]), []).append((r, i, h, v))
        for k, v in sorted(g.items(), key=lambda q: -max(q[1])[0]):
            r, i, h, m = max(v)
            t.satir.append((r / SINIR_B, i, [*k, yaz(h / 1000), yaz(m, 1), yaz(r, 4), "0,004 / 0,008", "Uygun" if r <= SINIR_A else "Yalnız esnek bağlı cephe ve duvarda uygun" if r <= SINIR_B else "Aşıyor"]))
        t.not_ = "TBDY 4.9.1, etkin oran = λ·(R/I)·Δ/h. " + (f"λ = {yaz(d['lam'], 2)} (DD-3 / DD-2)." if d["lam"] < 1 else "DD-3 için SS ve S1 girilmediğinden λ = 1 alındı; gerçek oran belirgin küçük çıkar. AFAD haritasından DD-3 değerlerini girin.")
    if s.otele:
        g = {}
        for i, b, h, v in s.otele:
            c = M.cubuklar[i]
            g.setdefault((c.ad or "Adsız", c.profil), []).append((v / h, i, h, v, b))
        for k, v in sorted(g.items(), key=lambda q: -max(q[1])[0]):
            r, i, h, m, b = max(v)
            t.satir.append((0.0, i, [*k, b, yaz(h / 1000), yaz(m, 1), f"h/{1 / r:.0f}" if r > 1e-5 else "–", "yönetmelikte sayı yok", "Bilgi"]))
    return t


def tablolar(p, s, T, S, civ, bir=None, tab=None, bag=None, det=None):
    M = p.model
    return [kesit(T, M), sehim(S, M), civata(*civ, M, p.yukler["civata"].get("sinif"), p.yukler["civata"].get("dis_disarida")), *([alin(*bir, M, p.yukler["civata"].get("sinif"))] if bir else []), *([baglanti(*bag, M)] if bag else []), *([detay(*det, M, p.yukler["deprem"])] if det and s.deprem else []), *([taban(*tab, M, p.yukler.get("taban"))] if tab else []), otele(s, M)]


def mesnet(s, M):
    t = Tablo("Mesnet tepkileri", ["Kolon", "Profil", "X m", "Y m", "Basınç kN", "Çekme kN", "Kesme kN", "Moment kNm"], not_="Birleşimlerin en büyük değerleri; aynı anda olmayabilirler.")
    yer = {n: c for c in sorted(M.cubuklar.values(), key=lambda c: c.tur == "kolon") for _, n in c.dugum if n in s.R}
    for n, v in sorted(an.mesnet_zarfi(s).items(), key=lambda q: -q[1]["basinc"][0]):
        c, x = yer.get(n), M.dugumler[n]
        t.satir.append((0.0, c.id if c else "", [c.ad if c else "Mesnet", c.profil if c else "", yaz(x[0] / 1000), yaz(x[1] / 1000), *(yaz(v[a][0], 1) for a in ("basinc", "cekme", "V", "M"))]))
    return t


def yukler(p):
    y, kg = p.yukler, lambda v: "–" if v is None else f"{v / an.KG:.0f} kg/m²"
    o = []
    if any(b.tur == "cati" for b in p.bolgeler):
        c = y["cati"]
        o += [("Çatı kaplama ağırlığı", kg(c["g"])), ("Kar", kg(c["s"])), ("Çatı hareketli yükü", kg(c["qr"])), ("Kaplama aşığı yanal tutuyor", "Evet" if c.get("tutulu") else "Hayır"), ("Kaplama makası yandan tutuyor", "Evet" if c.get("panel") else "Hayır")]
        if c.get("cd"):
            o.append(("Kaplamanın dönme rijitliği", f"{yaz(c['cd'], 0)} Nm/m/rad"))
    for b in p.bolgeler:
        if b.tur == "kat":
            k = y["kat"].get(b.ad, {})
            o += [(f"{b.baslik}: döşeme ağırlığı", kg(k.get("g"))), (f"{b.baslik}: hareketli yük", kg(k.get("q")) + (" (projeden değil, taşıma sınırı olarak bulundu)" if k.get("geri") else ""))]
            q = k.get("kompozit") or {}
            if q.get("var"):
                o.append((f"{b.baslik}: stud'lu döşeme", f"kalınlık {yaz(q['h'], 0)} mm, hadve {yaz(q['hr'], 0)} mm, C{yaz(q['fck'], 0)}, stud Ø{yaz(q['d'], 0)}x{yaz(q['hs'], 0)}, {yaz(q['ara'], 0)} mm arayla {q['sira']} sıra"
                          + (", yapımda dikmeli" if q["dikme"] else ", yapımda dikmesiz") + (", onaylı projedeki gibi sayıldı" if q.get("onayli") else "")))
    r, d = y["ruzgar"], y["deprem"]
    o.append(("Rüzgâr", f"{yaz(r['vb'], 1)} m/s, arazi {r['arazi']}" if r["var"] else "Hesaba katılmadı"))
    o.append(("Deprem", f"SS {yaz(d['ss'], 3)}, S1 {yaz(d['s1'], 3)}, zemin {d['zemin']}, R {yaz(d['Rx'], 1)} / {yaz(d['Ry'], 1)}, D {yaz(d['Dx'], 1)} / {yaz(d['Dy'], 1)}, I {yaz(d['I'], 1)}, n {yaz(d['n'], 2)}" if d["var"] else "Hesaba katılmadı"))
    if y.get("capraz", {}).get("cekme"):
        o.append(("X çaprazlar", "Yalnız çekmeye çalışır"))
    if y["ek"]:
        o.append(("Elle eklenen yük", f"{len(y['ek'])} adet"))
    return o


def uyari_D(T):
    """D ile buyutulmus depremde siniri asan kolon/kiris/makas sayisi ve en buyuk oran."""
    v = [x.D for x in T.values() if x.oran is not None and x.D > 1 and x.oran <= 1]
    en = max((x.D for x in T.values()), default=0.0)
    return len(v), en


def html_rapor(p, s, T, L, resimler=(), surum=""):
    e = lambda m: html.escape(str(m))
    ad = p.ham.info["name"].removesuffix(".db1")

    def tablo(t):
        m = f"<h2>{e(t.ad)}</h2>"
        if t.satir:
            m += "<table border='1' cellspacing='0' cellpadding='3' width='100%'><thead><tr bgcolor='#dfe5ee'>" + "".join(f"<th>{e(k)}</th>" for k in t.kolon) + "</tr></thead>"
            for o, _, h in t.satir:
                r = " bgcolor='#f6c9c6'" if o > 1 else ""
                m += f"<tr{r}>" + "".join(f"<td>{e(k)}</td>" for k in h) + "</tr>"
            m += "</table>"
        return m + (f"<p class='n'>{e(t.not_)}</p>" if t.not_ else "")
    n, en = uyari_D(T)
    d = s.deprem
    m = [f"<h1>{e(ad)} – statik ön hesap</h1><p>{date.today():%d.%m.%Y}, FerroStatik {e(surum)}</p>",
         "<p><b>Bu belge ön hesaptır. Resmi statik hesabın yerine geçmez; hesap ve onay statik sorumlusuna aittir.</b></p>",
         "".join(f"<p><img src='{r}' width='640'></p>" for r in resimler),
         "<h2>Girilen yükler</h2><table border='1' cellspacing='0' cellpadding='3' width='100%'>" + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in yukler(p)) + "</table>",
         "<h2>Denge</h2><p>Verilen yük ile mesnet tepkisi arasındaki fark: %" + f"{s.denge * 100:.4f}</p>"]
    if d:
        m.append("<p>" + "<br>".join(f"Deprem {a}: periyot {yaz(q['Tp'], 3)} s, taban kesme kuvveti {yaz(q['beta'] * q['Vt'], 0)} kN" for a, q in zip("XY", d["yon"])) + "</p>")
    m += [tablo(t) for t in L]
    if n:
        m.append(f"<p><b>Dikkat:</b> {n} kolon, kiriş veya makas normal depremde sınırın altında, D ile büyütülmüş depremde üstünde (en büyük oran {yaz(en)}). TBDY 9.7.2; yalnız düşey çapraz bağlanan çerçevelerin kolon ve kirişlerinde bakılır.</p>")
    m.append("<h2>Kabuller ve bakılmayanlar</h2><ul>" + "".join(f"<li>{e(v)}</li>" for v in s.varsayim) + "</ul>")
    return ("<html><head><style>body{font-family:'Segoe UI';font-size:8pt} h1{font-size:15pt} h2{font-size:11pt;margin-top:14px} td,th{font-size:7pt} .n{color:#555;font-size:7pt}</style></head><body>" + "".join(m) + "</body></html>")


def csv_yaz(yol, L):
    """Turkce Excel'in dogrudan actigi bicim: noktali virgul, ondalik virgul."""
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        for t in L:
            w.writerow([t.ad])
            w.writerow(t.kolon)
            w.writerows([("'" + k if k[:1] in "=+@" else k) for k in h] for _, _, h in t.satir)
            w.writerow([])
