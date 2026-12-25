"""AFAD Turkiye Deprem Tehlike Haritasi raporundan SS ve S1 okuma. Aga baglanmaz; kullanicinin indirdigi PDF okunur."""
from __future__ import annotations

import re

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
