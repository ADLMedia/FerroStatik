"""AFAD Turkiye Deprem Tehlike Haritasi'ndan SS ve S1: koordinatla siteden ya da indirilmis PDF rapordan.

Programin internete cikan tek dosyasi budur; yalniz kullanici dugmeye basinca calisir ve yalniz koordinati gonderir.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

SITE = "https://tdth.afad.gov.tr/"

_SAYI = r"\s*[=:]\s*(\d+[.,]\d+)"


class Okunamadi(ValueError):
    pass


def _tek(ad, L):
    v = {float(x.replace(",", ".")) for x in L}
    if len(v) != 1:
        raise Okunamadi(f"{ad} değeri raporda " + ("bulunamadı." if not v else "birden fazla ve farklı."))
    return v.pop()


def oku(metin):
    """{"duzey": 2, "ss", "s1", "zemin"}. Emin olunamayan rapor reddedilir."""
    d = set(re.findall(r"DD\s*[-–]\s*([1-4])", metin))
    if len(d) != 1:
        raise Okunamadi("Raporun deprem düzeyi (DD-2 gibi) " + ("bulunamadı." if not d else "tek değil; her düzey için ayrı rapor indirin."))
    ss = _tek("SS", re.findall(r"(?<![A-Za-z0-9])S\s*[sS]" + _SAYI, metin))
    s1 = _tek("S1", re.findall(r"(?<![A-Za-z0-9])S\s*1" + _SAYI, metin))
    if not 0 < s1 < ss < 5:
        raise Okunamadi(f"Okunan değerler tutarsız: SS {ss}, S1 {s1}.")
    z = set(re.findall(r"(?<![A-Za-z])Z[A-F](?![A-Za-z])", metin))
    return {"duzey": int(d.pop()), "ss": ss, "s1": s1, "zemin": z.pop() if len(z) == 1 else None}


def koordinat(metin):
    """'36.7867, 31.4433' (enlem, boylam; Google Haritalar sirasi) -> (enlem, boylam)."""
    v = re.fullmatch(r"\s*(\d{2}[.,]\d+)\s*°?\s*[,;\s]\s*(\d{2}[.,]\d+)\s*°?\s*", metin)
    if not v:
        raise Okunamadi("Koordinatı 39.9208, 32.8541 biçiminde yazın: önce enlem, sonra boylam.")
    e, b = (float(x.replace(",", ".")) for x in v.groups())
    if not (35.5 <= e <= 42.5 and 25.5 <= b <= 45):
        raise Okunamadi("Bu nokta Türkiye dışında. Önce enlem (36–42), sonra boylam (26–45) yazılır.")
    return e, b


def _getir(yol, **p):
    r = urllib.request.Request(SITE + "api/" + yol + "?" + urllib.parse.urlencode(p), headers={"Accept": "application/json", "User-Agent": "FerroStatik"})
    try:
        with urllib.request.urlopen(r, timeout=20) as y:
            m = y.read(2_000_000)
    except urllib.error.HTTPError as x:
        raise Okunamadi(f"AFAD sitesi isteği kabul etmedi ({x.code}).") from None
    except OSError:
        raise Okunamadi("AFAD sitesine ulaşılamadı. İnternet bağlantısına ve güvenlik duvarına bakın.") from None
    try:
        return json.loads(m)
    except ValueError:
        raise Okunamadi("AFAD sitesi bu isteği geri çevirdi. Koordinat denizde olabilir; doğruysa biraz sonra yeniden deneyin.") from None


def sorgula(enlem, boylam, getir=_getir):
    """{2: {ss, s1}, 3: {ss, s1}}: DD-2 ve DD-3 degerleri. Beklenmeyen yanitta deger dondurmez."""
    out = {}
    for k in (2, 3):
        y = getir("spectrum", lon=boylam, lat=enlem, soil="ZC", level=f"DD-{k}")   # SS ve S1 zemin sinifindan bagimsizdir
        try:
            ss, s1 = round(float(y["ss"]), 3), round(float(y["s1"]), 3)
            tamam = str(y["level"]).replace("-", "") == f"DD{k}" and 0 < s1 < ss < 5
        except (KeyError, TypeError, ValueError):
            tamam = False
        if not tamam:
            raise Okunamadi("AFAD sitesi bu nokta için değer vermedi. Nokta denizde olabilir ya da site değişmiş olabilir.")
        out[k] = {"ss": ss, "s1": s1}
    if out[3]["ss"] >= out[2]["ss"] or out[3]["s1"] >= out[2]["s1"]:
        raise Okunamadi("AFAD sitesinden gelen değerler tutarsız.")
    return out


def pdf_metni(yol):
    from PySide6.QtPdf import QPdfDocument
    d = QPdfDocument(None)
    try:
        if d.load(str(yol)) != QPdfDocument.Error.None_:
            raise Okunamadi("PDF açılamadı.")
        m = "\n".join(d.getAllText(i).text() for i in range(d.pageCount()))
    finally:
        d.close()                                            # hatada da dosya kilitli kalmasin
    if not m.strip():
        raise Okunamadi("PDF'te yazı yok; taranmış resim olabilir.")
    return m
