"""Cekilen model + kullanici kararlari. Kararlar Tekla kimligiyle (GUID) saklanir, yeniden cekmede korunur."""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from . import profil
from ..solver.kesit import tamamla
from .kur import kur
from .oku import oku
from .ucgen import kati

# AppData degil: Magaza Python'u orayi baska yere yonlendirir, kopru programi dosyayi goremez
DEPO = Path.home() / "FerroStatikProjeler"
SURUM = 1


def klasor(yol: str, depo: Path | None = None) -> Path:
    """Ayni adli iki model karismasin diye klasor adinda yolun ozeti de var."""
    ad = re.sub(r"[^\w-]+", "_", Path(yol).name)[:40]
    return (depo or DEPO) / f"{ad}_{hashlib.sha1(yol.lower().encode()).hexdigest()[:8]}"


class Proje:
    def __init__(self, dizin: Path):
        self.dizin = Path(dizin)
        self.ham = oku(self.dizin / "model.jsonl")
        self._kesitler = copy.deepcopy(self.ham.secs)        # Tekla'dan geldigi gibi; hesap eksikleri tamamlar, profil denemesi yenisini ekler
        self.kararlar = {"surum": SURUM, "uc": {}, "mesnet": {}, "tamam": [], "boy": {}, "profil": {}}
        d = self.dizin / "kararlar.json"
        if d.exists():
            self.kararlar.update(json.loads(d.read_text(encoding="utf-8")))
        from ..analiz import bos_yuk
        self.yukler = bos_yuk()
        d = self.dizin / "yukler.json"
        if d.exists():
            for k, v in json.loads(d.read_text(encoding="utf-8")).items():
                self.yukler[k] = {**self.yukler[k], **v} if isinstance(v, dict) else v
        self.kur()

    @property
    def bolgeler(self):
        if self._bolge is None:
            from ..loads.alan import bolgeler
            self._bolge = bolgeler(self.model, self.ham)
        return self._bolge

    def kur(self):
        self.ham.secs = copy.deepcopy(self._kesitler)
        self.model = kur(self.ham)
        self._profiller()
        self._bolge = None
        self.oneri = {c.id: list(c.uc) for c in self.model.cubuklar.values()}
        self.eski_karar = []                                 # silinmis parcalara ait kararlar
        for i, v in self.kararlar["uc"].items():
            c = self.model.cubuklar.get(i)
            if not c:
                self.eski_karar.append(i)
                continue
            for k in (0, 1):
                if v[k] and c.uc[k] in ("rijit", "mafsal"):
                    c.uc[k], c.uc_neden[k] = v[k], "Sizin seçiminiz"
        for i, t in self.kararlar["mesnet"].items():
            n = self.mesnet_dugumu(i)
            if n is not None:
                self.model.mesnetler[n] = t

    def _profiller(self):
        D = {i: a for i, a in self.kararlar["profil"].items() if i in self.model.cubuklar}
        if not D:
            return
        tamamla(self.ham, self.model.cubuklar)               # eski profilin degerleri, butun ornekleri degismeden once okunur
        for i, ad in D.items():
            c, s = self.model.cubuklar[i], profil.coz(ad, self.ham)
            if s and s["p"] != c.profil and s["type"] == self.ham.secs[c.profil]["type"]:
                self.ham.secs.setdefault(s["p"], s)
                c.tekla, c.profil = c.profil, s["p"]

    def profil_sec(self, L, ad):
        """L: cubuklar; ad: denenecek profil, None: Tekla'daki profile don."""
        for i in L:
            if ad is None or ad == self.model.cubuklar[i].asil:
                self.kararlar["profil"].pop(i, None)
            else:
                self.kararlar["profil"][i] = ad
        self._bitir()

    def mesnet_dugumu(self, i):
        c = self.model.cubuklar.get(i)
        return next((n for _, n in c.dugum if n in self.model.mesnetler), None) if c else None

    def uc_sec(self, i, k, tip):
        """i: cubuk ya da cubuk listesi."""
        for i in [i] if isinstance(i, str) else i:
            v = self.kararlar["uc"].setdefault(i, [None, None])
            v[k] = tip if tip != self.oneri[i][k] else None
            if v == [None, None]:
                del self.kararlar["uc"][i]
        self._bitir()

    def mesnet_sec(self, i, tip):
        for i in [i] if isinstance(i, str) else i:
            self.kararlar["mesnet"][i] = tip
        self._bitir()

    def boy_sec(self, i, k, mm):
        """Elle burkulma boyu; k: y | z | b. Bos (None): program bulur. Modeli degistirmez."""
        v = self.kararlar["boy"].setdefault(i, {})
        v[k] = mm
        if not any(v.values()):
            del self.kararlar["boy"][i]
        self._yaz()

    @staticmethod
    def anahtar(s):
        return s.tur + "|" + ",".join(sorted(s.parcalar)[:5]) + f"|{len(s.parcalar)}" + "|" + ",".join(f"{v / 50:.0f}" for v in s.yer)

    def tamam_mi(self, s):
        return self.anahtar(s) in self.kararlar["tamam"]

    def tamamla(self, s, evet):
        k = self.anahtar(s)
        if evet and k not in self.kararlar["tamam"]:
            self.kararlar["tamam"].append(k)
        elif not evet and k in self.kararlar["tamam"]:
            self.kararlar["tamam"].remove(k)
        self._yaz()

    def _bitir(self):
        self._yaz()
        self.kur()

    def _yaz(self):
        self._dosya("kararlar.json", self.kararlar)

    def yuk_yaz(self):
        self._dosya("yukler.json", self.yukler)

    def _dosya(self, ad, veri):
        g = self.dizin / (ad + ".tmp")
        g.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
        g.replace(self.dizin / ad)

    def ucgenler(self):
        """(V, N, S, kimlikler) - ilk seferde hesaplanir, sonra dosyadan okunur."""
        kaynak, on = self.dizin / "model.jsonl", self.dizin / "gorunum.npz"
        ids = [i for i, r in self.ham.parts.items() if self.ham.secs.get(r["p"], {}).get("type") != "Z"]
        im = f"{kaynak.stat().st_mtime_ns}|{len(ids)}|1"
        if on.exists():
            try:
                with np.load(on) as z:
                    if str(z["im"]) == im:
                        return z["V"], z["N"], z["S"], ids
            except (OSError, ValueError, KeyError):
                pass
        V, N, S = kati(self.ham, ids)
        np.savez(on, V=V, N=N, S=S, im=np.array(im))
        return V, N, S, ids
