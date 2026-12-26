"""Kopru ciktisini (jsonl) okur. Uzunluklar mm."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..codes import ince


@dataclass
class Ham:
    info: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)
    secs: dict = field(default_factory=dict)
    bolts: list = field(default_factory=list)
    welds: list = field(default_factory=list)
    comps: dict = field(default_factory=dict)
    grids: list = field(default_factory=list)


def oku(yol) -> Ham:
    h, son = Ham(), None
    with Path(yol).open(encoding="utf-8") as f:
        for satir in f:
            r = json.loads(satir)
            k = r["k"]
            if k == "part":
                h.parts[r["id"]] = r
            elif k == "sec":
                h.secs[r["p"]] = r
            elif k == "bolt":
                h.bolts.append(r)
            elif k == "weld":
                h.welds.append(r)
            elif k == "comp":
                h.comps[r["id"]] = r
            elif k == "grid":
                h.grids.append(r)
            elif k == "info":
                h.info = r
            elif k == "end":
                son = r
    if son is None or son["parts"] != len(h.parts):
        raise ValueError("Çekme dosyası eksik (sonu yok ya da parça sayısı tutmuyor); modeli yeniden çekin.")
    h.info["skipped"] = son["skipped"]
    if h.info.get("origin", [0, 0, 0]) != [0, 0, 0] or h.info.get("xaxis", [1, 0, 0]) != [1, 0, 0] or h.info.get("yaxis", [0, 1, 0]) != [0, 1, 0]:
        _global(h)
    ince.tamamla(h)
    return h


def _global(h: Ham):
    """Tekla'da calisma duzlemi kaydirilmissa her seyi genel eksene tasir."""
    import numpy as np
    o, x, y = (np.array(h.info[k], float) for k in ("origin", "xaxis", "yaxis"))
    m = np.array([x, y, np.cross(x, y)])
    p = lambda v: (np.asarray(v, float).reshape(-1, 3) @ m + o).tolist()
    d = lambda v: (np.asarray(v, float) @ m).tolist()
    for r in h.parts.values():
        r["cl"] = p(r["cl"]) if r["cl"] else []
        r["ax"], r["ay"] = d(r["ax"]), d(r["ay"])
        r["f"] = [[p(l) for l in f] for f in r["f"]]
        v = np.array([q for f in r["f"] for l in f for q in l]) if r["f"] else np.array(p([r["min"], r["max"]]))
        r["min"], r["max"] = v.min(0).tolist(), v.max(0).tolist()
    for b in h.bolts:
        b["pos"], b["dir"] = p(b["pos"]), d(b["dir"])
