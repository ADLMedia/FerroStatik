"""Acik Tekla modellerini bulur, kopruyu calistirir. Tekla'ya yazmaz; yalniz ekrandaki secimi degistirebilir."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KOK = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))   # derlenmis programda paket klasoru
TEKLA = Path(r"C:\Program Files\Tekla Structures")
PS = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
GIZLI = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kopru(surum: str) -> Path:
    return KOK / "bridge" / "bin" / surum / "StatikBridge.exe"


def _bin(surum: str) -> Path:
    b = TEKLA / surum / "bin"
    return b if b.exists() else TEKLA / surum / "nt" / "bin" / "plugins"


def _calistir(surum, kanal, *arg, sure=20, girdi=None):
    ort = dict(os.environ, SESSIONNAME=kanal)
    return subprocess.run([str(kopru(surum)), *arg, "--bin", str(_bin(surum))], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=sure, env=ort, creationflags=GIZLI, input=girdi)


def _json(metin):
    for s in reversed(metin.strip().splitlines()):
        if s.startswith("{"):
            return json.loads(s)
    return {}


def _surecler():
    """(pid, surum, pencere basligindaki model yolu)"""
    kom = ("[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false; "
           "Get-Process TeklaStructures -ErrorAction SilentlyContinue | ForEach-Object { \"$($_.Id)|$($_.Path)|$($_.MainWindowTitle)\" }")
    r = subprocess.run([PS, "-NoProfile", "-Command", kom], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, creationflags=GIZLI)
    for s in r.stdout.splitlines():
        pid, yol, baslik = (s.split("|", 2) + ["", ""])[:3]
        m = re.search(r"Tekla Structures\\(\d+\.\d)\\", yol)
        if pid.strip().isdigit() and m:
            yield int(pid), m.group(1), baslik_yolu(baslik)


def baslik_yolu(b):
    """'Tekla Structures - C:\\Modeller\\X  - View 1 - 3d' -> 'C:\\Modeller\\X'"""
    m = re.search(r"([A-Za-z]:\\.+?|\\\\.+?)(?:\s{2,}-\s|$)", b)
    return m.group(1).strip() if m else ""


def oturumlar():
    """[{ad, yol, surum, kanal}] - ayni surumden birden fazla Tekla aciksa her kanal ayri denenir.

    Acik gorunup baglanti vermeyen modeller kanal=None ile listeye eklenir; kullanici nedenini gorsun.
    """
    is_, surec = [], list(_surecler())
    for pid, v, _ in surec:
        if kopru(v).exists():
            is_ += [(v, "Console"), (v, f"Console-{pid}")]
    is_ = list(dict.fromkeys(is_))

    def dene(x):
        try:
            return x, _json(_calistir(x[0], x[1], "info").stdout)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            return x, {}
    out = {}
    with ThreadPoolExecutor(4) as ex:
        for (v, k), d in ex.map(dene, is_):
            if d.get("connected") and d.get("name"):
                out.setdefault(d["path"], {"ad": d["name"], "yol": d["path"], "surum": v, "kanal": k})
    bulunan = {os.path.normcase(os.path.normpath(y)) for y in out}
    for _, v, y in surec:
        if y and os.path.normcase(os.path.normpath(y)) not in bulunan:
            out.setdefault(y, {"ad": y.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1], "yol": y, "surum": v, "kanal": None})
    return list(out.values())


def cek(oturum: dict, dosya: Path):
    """Modeli dosyaya ceker. Cekmeden once ve sonra dogru model oldugu denetlenir."""
    d = _json(_calistir(oturum["surum"], oturum["kanal"], "info").stdout)
    if d.get("path") != oturum["yol"]:
        raise RuntimeError("Tekla'da açık model değişmiş. Listeyi yenileyip tekrar deneyin.")
    r = _calistir(oturum["surum"], oturum["kanal"], "extract", str(dosya), sure=1200)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout or "Bilinmeyen hata").strip()[-600:])
    with open(dosya, encoding="utf-8") as f:
        if json.loads(f.readline()).get("path") != oturum["yol"]:
            raise RuntimeError("Çekilen model seçilen model değil; işlem iptal edildi.")
    return _json(r.stdout)


def sec(oturum: dict, kimlikler):
    """Parcalari Tekla ekraninda secili yapar (modeli degistirmez)."""
    d = _json(_calistir(oturum["surum"], oturum["kanal"], "info").stdout)
    if d.get("path") != oturum["yol"]:
        raise RuntimeError("Bu model Tekla'da açık değil.")
    r = _calistir(oturum["surum"], oturum["kanal"], "select", ",".join(list(kimlikler)[:200]))
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:])
