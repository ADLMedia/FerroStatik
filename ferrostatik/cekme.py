"""Yalniz cekmeye calisan X caprazlar. Statik birlesimlerde basinc alan capraz tek tek devreden cikarilir (birlesim basina yineleme).
Isareti bilinmeyen yukte (deprem, fiktif yuk) her X'in bir caprazi calisir: iki durum ayri cozulur, buyuk olan alinir."""
from __future__ import annotations

import numpy as np

from .solver.cerceve import E_

KALAN = 1e-3                                                 # kapali caprazda birakilan eksenel rijitlik orani (oynaklik olmasin)


def _dogrular(L):
    """Ayni dogru uzerindeki capraz parcalari (ortada bolunmus capraz) tek cizgi: [([cubuk], uc, uc)]."""
    out = []
    for c in sorted(L, key=lambda c: -c.L):
        for d in out:
            a, b = d[1], d[2]
            u = (b - a) / np.linalg.norm(b - a)
            p, q = sorted(((c.a - a) @ u, (c.b - a) @ u))
            boy = np.linalg.norm(b - a)
            if abs(u @ c.yon) > 0.995 and max(np.linalg.norm(x - a - u * ((x - a) @ u)) for x in (c.a, c.b)) < 150 and max(p - boy, -q) < 300:
                d[0].append(c.id)
                d[1], d[2] = a + u * min(p, 0.0), a + u * max(q, boy)
                break
        else:
            out.append([[c.id], c.a, c.b])
    return out


def x_caprazlar(M, ad):
    """{cubuk: +1 | -1}: ortalarinda kesisen caprazlar; isaret, hangi yone otelemede birlikte cekme aldiklarini gosterir."""
    D = _dogrular([c for c in M.cubuklar.values() if c.id not in M.bagsiz and c.L > 400 and (c.tur == "capraz" or ad.search(c.ad))])
    out = {}
    for i, (A, a, b) in enumerate(D):
        for B, c, d in D[i + 1:]:
            u, v, w = b - a, d - c, a - c
            uu, vv, uv = u @ u, v @ v, u @ v
            n = uu * vv - uv**2
            if n < 0.07 * uu * vv:                           # 15 dereceden az
                continue
            s, t = (uv * (v @ w) - vv * (u @ w)) / n, (uu * (v @ w) - uv * (u @ w)) / n
            if not (0.2 < s < 0.8 and 0.2 < t < 0.8) or np.linalg.norm(w + s * u - t * v) > 400:
                continue
            onceki = [out[x] for x in A if x in out] + [-out[x] for x in B if x in out]
            z = onceki[0] if onceki else _isaret(u)
            out.update(dict.fromkeys(A, z))
            out.update(dict.fromkeys(B, -z))
    return out


def _isaret(u):
    k = int(np.abs(u[:2]).argmax())
    return 1 if (u[2] * u[k] if abs(u[2]) > 0.3 * np.linalg.norm(u) else u[0] * u[1]) >= 0 else -1


class Cekme:
    def __init__(self, C, isaret):
        self.C, self.isaret = C, isaret
        self.el = np.array([q for q, (i, _, _) in enumerate(C.meta) if i in isaret], int)

    def durumlar(self):
        """Kapali eleman maskeleri: her X'in bir caprazi."""
        for z in (1, -1):
            m = np.zeros(len(self.C.el), bool)
            m[[q for q in self.el if self.isaret[self.C.meta[q][0]] == z]] = True
            yield m

    def coz(self, F, f=1.0):
        """(yer degistirme, tepki, kapatilan kuvvet (eleman, durum)). C.hazirla(P, f) sonrasi cagrilir."""
        C, el = self.C, self.el
        F = np.asarray(F, float).reshape(6 * len(C.X), -1)
        u, R = C.coz(F)
        kap = np.zeros((len(C.el), F.shape[1]))
        if not len(el):
            return u, R, kap
        b = np.zeros((len(F), len(el)))
        for j, q in enumerate(el):
            b[C.dof[q, :3], j], b[C.dof[q, 6:9], j] = -C.R3[q, 0], C.R3[q, 0]
        k = (1 - KALAN) * f * E_ * np.array([C.el[q][2].A for q in el]) / C.L[el]
        Z = C.coz(b)[0]
        G = b.T @ Z
        d0 = b.T @ u
        for j in range(F.shape[1]):
            S, gor = d0[:, j] < 0, set()
            for _ in range(400):
                n = np.flatnonzero(S)
                x = k[n] * np.linalg.solve(np.eye(len(n)) - G[np.ix_(n, n)] * k[n], d0[n, j])
                d = d0[:, j] + G[:, n] @ x
                yeni = d < 0
                if (yeni == S).all():
                    break
                gor.add(S.tobytes())
                if yeni.tobytes() in gor:                    # gidip gelirse yalniz en aykiri olani degistir
                    t = np.flatnonzero(yeni != S)
                    yeni = S.copy()
                    t = t[np.abs(d[t]).argmax()]
                    yeni[t] = ~yeni[t]
                S = yeni
            else:
                raise RuntimeError("Yalnız çekmeye çalışan çaprazlarda çözüm bulunamadı. Çapraz seçeneğini kapatıp modeli kontrol edin.")
            kap[el[n], j] = x
            u[:, j] += Z[:, n] @ x
        return u, C.K @ u - F - b @ kap[el], kap

    def kuvvet(self, u, kap, W=None):
        f = self.C.kuvvet(u, W)
        f[:, 0] += kap
        f[:, 6] -= kap
        return f


def birlestir(a, b):
    """Iki deprem sonucunun zarfi."""
    a["f"] = [np.maximum(x, y) for x, y in zip(a["f"], b["f"])]
    a["u"] = [np.maximum(x, y) for x, y in zip(a["u"], b["u"])]
    a["R"] = {n: np.maximum(r, b["R"][n]) for n, r in a["R"].items()}
    a["otele"] = [(*x[:3], max(x[3], y[3]), max(x[4], y[4])) for x, y in zip(a["otele"], b["otele"])]
    a["yon"] = [max(x, y, key=lambda v: v["Vt"] * v["beta"]) for x, y in zip(a["yon"], b["yon"])]
    if "lam" in a:
        a["lam"] = max(a["lam"], b["lam"])
    return a
