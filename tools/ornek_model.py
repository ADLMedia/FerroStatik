"""Ornek hangar modeli uretir (gercek proje degil): 18 x 30 m, 5 aciklik. Tekla olmadan denemek ve paketi sinamak icin.

    python tools/ornek_model.py   ->  sample_data/ornek_hangar.fstatik
"""
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
from ferrostatik import __version__  # noqa: E402
from ferrostatik.model import paylas, proje  # noqa: E402

I = {"HEA300": (290, 300, 8.5, 14.0, 27, 11250, 1.826e8, 6.310e7), "IPE180": (180, 91, 5.3, 8.0, 9, 2395, 1.317e7, 1.009e6),
     "HEA160": (152, 160, 6.0, 9.0, 15, 3880, 1.673e7, 6.156e6)}
KUTU = {"RHS80*80*4": (80, 4), "RHS100*100*4": (100, 4)}
EN, ADIM, N, SACAK, EGIM = 18000.0, 6000.0, 5, 6000.0, math.tan(math.radians(8))


class Model:
    def __init__(self):
        self.r = [{"k": "info", "name": "ornek_hangar.db1", "path": "", "version": "örnek", "origin": [0, 0, 0], "xaxis": [1, 0, 0], "yaxis": [0, 1, 0]},
                  {"k": "sec", "p": "PL", "type": "B"}, {"k": "sec", "p": "D24", "type": "RU", "HEIGHT": 24, "WIDTH": 24}]
        for p, (h, b, tw, tf, r, A, Iy, Iz) in I.items():
            self.r.append({"k": "sec", "p": p, "type": "I", "HEIGHT": h, "WIDTH": b, "P_WEB_THICKNESS": tw, "P_FLANGE_THICKNESS": tf, "P_ROUNDING_RADIUS_1": r,
                           "P_CROSS_SECTION_AREA": A, "P_MOMENT_OF_INERTIA_X": Iy, "P_MOMENT_OF_INERTIA_Y": Iz})
        for p, (h, t) in KUTU.items():
            self.r.append({"k": "sec", "p": p, "type": "M", "HEIGHT": h, "WIDTH": h, "P_PLATE_THICKNESS": t})
        self.n = 0

    def _kati(self, a, b, z, kes, delik=None):
        x = (b - a) / np.linalg.norm(b - a)
        z = z - (z @ x) * x
        z /= np.linalg.norm(z)
        y = np.cross(z, x)
        uc = lambda q, k: [(k + u * y + v * z).tolist() for u, v in q]
        f = []
        for k in (a, b):
            f.append([uc(q, k) for q in ([kes, delik] if delik else [kes])])
        for q in ([kes, delik] if delik else [kes]):
            for i in range(len(q)):
                p, r = q[i], q[(i + 1) % len(q)]
                f.append([[*uc([p, r], a), *uc([r, p], b)]])
        return f, z

    def parca(self, i, ad, p, a, b, z, kes, delik=None, ana=None, eksen=True, A=0.0):
        a, b, z = (np.array(v, float) for v in (a, b, z))
        f, z = self._kati(a, b, z, kes, delik)
        v = np.array([q for y in f for h in y for q in h])
        L = float(np.linalg.norm(b - a))
        self.n += 1
        self.r.append({"k": "part", "id": i, "t": "Beam", "n": ad, "p": p, "m": "S235JR", "c": "1", "cl": [a.tolist(), b.tolist()] if eksen else [], "ax": ((b - a) / L).tolist(), "ay": z.tolist(),
                       "len": L if eksen else 0, "w": A * L * 7.85e-6, "min": v.min(0).tolist(), "max": v.max(0).tolist(), "main": ana or i, "fc": "", "f": f})

    def cubuk(self, i, ad, p, a, b, z):
        if p in I:
            h, g, tw, tf, *_ = I[p]
            A = I[p][5]
            s = [(-g / 2, -h / 2), (g / 2, -h / 2), (g / 2, -h / 2 + tf), (tw / 2, -h / 2 + tf), (tw / 2, h / 2 - tf), (g / 2, h / 2 - tf)]
            kes, delik = s + [(-u, -v) for u, v in s], None
        else:
            h, t = KUTU[p]
            k = lambda q: [(-q, -q), (q, -q), (q, q), (-q, q)]
            kes, delik, A = k(h / 2), k(h / 2 - t), h * h - (h - 2 * t) ** 2
        self.parca(i, ad, p, a, b, z, kes, delik, A=A)

    def levha(self, i, ad, o, n, z, en, boy, t, ana):
        o, n = np.array(o, float), np.array(n, float)
        self.parca(i, ad, "PL", o - n * t / 2, o + n * t / 2, z, [(-en / 2, -boy / 2), (en / 2, -boy / 2), (en / 2, boy / 2), (-en / 2, boy / 2)], ana=ana, eksen=False, A=en * boy)

    def kaynak(self, a, b):
        self.r.append({"k": "weld", "a": a, "b": b, "s1": 6, "s2": 6})

    def civata(self, i, parca, yer, yon, d=20, std="8.8", gercek=True):
        self.r.append({"k": "bolt", "id": i, "std": std, "d": d, "real": gercek, "parts": parca, "pos": [list(map(float, p)) for p in yer], "dir": list(map(float, yon)), "fc": ""})

    def kolon(self, i, ad, p, x, y, ust, z):
        self.cubuk(i, ad, p, (x, y, 0), (x, y, ust), z)
        h = I[p][0]
        self.levha("t" + i, "TABAN PL", (x, y, -12.5), (0, 0, 1), z, 360, h + 200, 25, i)
        self.kaynak(i, "t" + i)
        z = np.array(z, float)
        e = np.cross([0, 0, 1], z)
        yer = [np.array([x, y, 0]) + s * z * (h / 2 + 55) + u * e * 110 for s in (1, -1) for u in (1, -1)]
        for k, q in enumerate(yer):
            self.parca(f"a{i}{k}", "ANKRAJ", "D24", q - [0, 0, 600], q + [0, 0, 70], z, [(12 * math.cos(w), 12 * math.sin(w)) for w in np.linspace(0, 2 * math.pi, 9)[:-1]], eksen=True, A=452)
        self.civata("b" + i, ["t" + i] + [f"a{i}{k}" for k in range(4)], yer, (0, 0, 1), 24, "ANKRAJ", False)


def uret():
    m = Model()
    kh, rh, ph = I["HEA300"][0], I["HEA300"][0], I["IPE180"][0]
    c = math.cos(math.atan(EGIM))
    cati = lambda x: SACAK + EGIM * min(x, EN - x)           # makas ekseni kotu
    for j in range(N + 1):
        y = j * ADIM
        for s, x in (("L", 0.0), ("R", EN)):
            m.kolon(f"K{s}{j}", "KOLON", "HEA300", x, y, SACAK + 230, (1, 0, 0))
            sg = 1 if s == "L" else -1
            ex = np.array([sg * c, 0, EGIM * c])
            nz = np.array([-sg * EGIM * c, 0, c])
            a = np.array([x + sg * (kh / 2 + 20), y, cati(kh / 2 + 20)])
            b = np.array([EN / 2 - sg * 20, y, cati(EN / 2 - 20)])
            m.cubuk(f"M{s}{j}", "MAKAS", "HEA300", a, b, nz)
            m.levha(f"P{s}{j}", "KAFA PL", a - ex * 0 - [sg * 10, 0, 0], (1, 0, 0), (0, 0, 1), 200, rh + 160, 20, f"M{s}{j}")
            m.kaynak(f"M{s}{j}", f"P{s}{j}")
            m.civata(f"C{s}{j}", [f"K{s}{j}", f"P{s}{j}"], [(x + sg * kh / 2, y + u, a[2] + v) for u in (-55, 55) for v in (-220, -110, 110, 220)], (1, 0, 0))
            m.levha(f"T{s}{j}", "KAFA PL", b + [sg * 10, 0, 0], (1, 0, 0), (0, 0, 1), 200, rh + 120, 20, f"M{s}{j}")
            m.kaynak(f"M{s}{j}", f"T{s}{j}")
        m.civata(f"CT{j}", [f"TL{j}", f"TR{j}"], [(EN / 2, y + u, cati(EN / 2) + v) for u in (-55, 55) for v in (-200, -110, 110, 200)], (1, 0, 0))
    # asiklar, sacak kirisi
    for j in range(N):
        y0, y1 = j * ADIM, (j + 1) * ADIM
        for s in ("L", "R"):
            sg = 1 if s == "L" else -1
            nz = np.array([-sg * EGIM * c, 0, c])
            for k, d in enumerate((300, 1800, 3300, 4800, 6300, 7800, 8850)):
                x = d if s == "L" else EN - d
                p = np.array([x, 0, cati(d)]) + nz * (rh + ph) / 2
                i = f"A{s}{k}{j}"
                m.cubuk(i, "ASIK", "IPE180", p + [0, y0 + 2, 0], p + [0, y1 - 2, 0], nz)
                m.kaynak(i, f"M{s}{j}")
                m.kaynak(i, f"M{s}{j + 1}")
            x = 0.0 if s == "L" else EN
            i = f"S{s}{j}"
            m.cubuk(i, "SACAK KIRISI", "HEA160", (x, y0 + 4, SACAK - 350), (x, y1 - 4, SACAK - 350), (0, 0, 1))
            m.kaynak(i, f"K{s}{j}")
            m.kaynak(i, f"K{s}{j + 1}")
    # caprazlar: uc acikliklar, dusey ve cati
    for j in (0, N - 1):
        y0, y1 = j * ADIM, (j + 1) * ADIM
        for s, x in (("L", 0.0), ("R", EN)):
            for q, (za, zb) in enumerate(((400, SACAK - 600), (SACAK - 600, 400))):
                i = f"D{s}{j}{q}"
                m.cubuk(i, "DUSEY CAPRAZ", "RHS100*100*4", (x + (q * 2 - 1) * 52, y0 + 60, za), (x + (q * 2 - 1) * 52, y1 - 60, zb), (1, 0, 0))
                m.kaynak(i, f"K{s}{j}")
                m.kaynak(i, f"K{s}{j + 1}")
            m.kaynak(f"D{s}{j}0", f"D{s}{j}1")
            for t, (da, db) in enumerate(((300, 4800), (4800, 8800))):
                for q, (u, v) in enumerate(((da, db), (db, da))):
                    i = f"E{s}{j}{t}{q}"
                    w = lambda d: d if s == "L" else EN - d
                    m.cubuk(i, "CATI CAPRAZ", "RHS80*80*4", (w(u), y0 + 60, cati(u) + (q * 2 - 1) * 42), (w(v), y1 - 60, cati(v) + (q * 2 - 1) * 42), (0, 0, 1))
                    m.kaynak(i, f"M{s}{j}")
                    m.kaynak(i, f"M{s}{j + 1}")
                m.kaynak(f"E{s}{j}{t}0", f"E{s}{j}{t}1")
    return m


def yaz(yol):
    m = uret()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "model.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in m.r + [{"k": "end", "parts": m.n, "skipped": 0}]) + "\n", encoding="utf-8")
        p = proje.Proje(d)
        kg = 9.81e-3
        p.yukler["cati"].update(g=25 * kg, s=75 * kg, qr=0.0, tutulu=True)
        p.yukler["ruzgar"].update(vb=28.0, arazi="II – Tarla, seyrek engel")
        p.yukler["deprem"].update(ss=0.60, s1=0.18, zemin="ZC", Rx=4.0, Ry=3.0, Dx=2.5, Dy=2.0, I=1.0, n=0.3)
        for b in p.bolgeler:
            if b.tur == "kat":
                p.yukler["kat"][b.ad] = {"g": 0.0, "q": 0.0, "diyafram": False}
        p.yuk_yaz()
        paylas.kaydet(p, yol, __version__)
        return p


if __name__ == "__main__":
    y = KOK / "sample_data" / "ornek_hangar.fstatik"
    p = yaz(y)
    print(p.model.ozet(), *[(b.tur, b.baslik, round(b.alan)) for b in p.bolgeler], *[(s.seviye, s.tur, s.metin) for s in p.model.sorunlar], sep="\n")
    print(y, y.stat().st_size)
