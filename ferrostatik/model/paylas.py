"""Projeyi tek dosyada (.fstatik, zip) paylasma: model + secimler + yukler. Bilgisayar yollari dosyaya yazilmaz."""
from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from pathlib import Path

from . import proje as pr

UZANTI = ".fstatik"                                         # .ferro FerroCore'un uzantisi; eski dosyalar yine acilir
BILGI = "ferrostatik.json"
DOSYA = ("model.jsonl", "kararlar.json", "yukler.json")
EN_BUYUK = 2_000_000_000


def kaydet(p, yol, surum=""):
    """Once gecici dosyaya yazar; yarida kalirsa eski dosya bozulmaz."""
    yol = Path(yol)
    g = yol.with_name(yol.name + ".tmp")
    try:
        with zipfile.ZipFile(g, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(BILGI, json.dumps({"tur": "FerroStatik", "bicim": 1, "surum": surum, "ad": p.ham.info["name"]}, ensure_ascii=False))
            with open(p.dizin / "model.jsonl", encoding="utf-8") as f, z.open("model.jsonl", "w", force_zip64=True) as h:
                for s in f:
                    if '"info"' in s[:40]:
                        d = json.loads(s)
                        d["path"] = ""                       # gonderenin klasor adlari gitmesin
                        s = json.dumps(d, ensure_ascii=False) + "\n"
                    h.write(s.encode("utf-8"))
            z.writestr("kararlar.json", json.dumps(p.kararlar, ensure_ascii=False))
            z.writestr("yukler.json", json.dumps(p.yukler, ensure_ascii=False))
        os.replace(g, yol)
    finally:
        g.unlink(missing_ok=True)


def ac(yol, depo=None) -> Path:
    """Dosyayi yeni bir proje klasorune acar; var olan projenin ustune asla yazmaz."""
    depo = Path(depo or pr.DEPO)
    try:
        z = zipfile.ZipFile(yol)
    except zipfile.BadZipFile as x:
        raise ValueError("Bu bir FerroStatik proje dosyası değil ya da dosya bozuk.") from x
    with z:
        ad = z.namelist()
        if BILGI not in ad or any(a not in ad for a in DOSYA):
            raise ValueError("Bu bir FerroStatik proje dosyası değil.")
        if sum(z.getinfo(a).file_size for a in (BILGI, *DOSYA)) > EN_BUYUK:
            raise ValueError("Dosya beklenenden çok büyük; açılmadı.")
        b = json.loads(z.read(BILGI))
        if b.get("bicim") != 1:
            raise ValueError("Bu dosya daha yeni bir FerroStatik ile kaydedilmiş. Programı güncelleyin.")
        kok = re.sub(r"[^\w-]+", "_", str(b.get("ad", "Proje")).removesuffix(".db1"))[:40]
        n = 1
        while True:
            d = depo / f"{kok} (paylaşılan {n})_dosya"
            try:
                d.mkdir(parents=True)
                break
            except FileExistsError:
                n += 1
        try:
            for a in DOSYA:                                  # yalniz bilinen adlar cikarilir
                with z.open(a) as f, open(d / a, "wb") as h:
                    shutil.copyfileobj(f, h)
            pr.Proje(d)                                      # okunabiliyor mu
        except Exception as x:
            shutil.rmtree(d, ignore_errors=True)             # az once burada acilan klasor
            raise ValueError("Proje dosyası okunamadı; bozuk olabilir.") from x
    return d
