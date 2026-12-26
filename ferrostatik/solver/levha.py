"""Levha sonlu elemanlari. N, mm.

Egilme: DKT ucgeni (Batoz 1980; ince levha), dugumde w, w,x, w,y. Duzlem ici: 6 dugumlu ucgen. Ikisinde de von Mises akmasi:
egilmede moment (mp = fy t2 / 4) uzerinden, ayni geri donus islemiyle (Simo-Taylor duzlem gerilme) ve kucuk bir pekleseme ile.
Yaylar tek yonlu ve ust sinirlidir (civata, ankraj, temas, beton). Yuk katsayisi adim adim artirilir.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.linalg import eigsh, splu

E, NU = 2e5, 0.3
PEK = 1e-3                                                   # pekleseme / E
GEVSEK = 2.0                                                 # Newton adiminda kabul edilen en buyuk artik buyumesi
EPS_SINIR = 0.05                                             # TS EN 1993-1-5 Ek C.8: en buyuk plastik birim uzama
_L = np.array([[2 / 3, 1 / 6, 1 / 6], [1 / 6, 2 / 3, 1 / 6], [1 / 6, 1 / 6, 2 / 3]])
_KEN = ((0, 1), (1, 2), (2, 0))


class Yakinsamadi(Exception):
    pass


def _t6(X, tri):
    """Alan ve T6 sekil fonksiyonu turevleri: A (m,), D (m, 3 gauss, 6, 2). Orta dugumler 12, 23, 31 kenarlarinda."""
    p = X[tri]
    b = np.stack([p[:, 1, 1] - p[:, 2, 1], p[:, 2, 1] - p[:, 0, 1], p[:, 0, 1] - p[:, 1, 1]], 1)
    c = np.stack([p[:, 2, 0] - p[:, 1, 0], p[:, 0, 0] - p[:, 2, 0], p[:, 1, 0] - p[:, 0, 0]], 1)
    A = (b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]) / 2
    dL = np.stack([b, c], 2) / (2 * A)[:, None, None]        # (m, 3, 2)
    D = np.zeros((len(tri), 3, 6, 2))
    for g, L in enumerate(_L):
        for i in range(3):
            D[:, g, i] = (4 * L[i] - 1) * dL[:, i]
        for k, (i, j) in enumerate(_KEN):
            D[:, g, 3 + k] = 4 * (L[i] * dL[:, j] + L[j] * dL[:, i])
    return A, D


def _B(D):
    m = len(D)
    B = np.zeros((m, 3, 3, 12))
    B[:, :, 0, 0::2] = B[:, :, 2, 1::2] = D[..., 0]
    B[:, :, 1, 1::2] = B[:, :, 2, 0::2] = D[..., 1]
    return B


def egilme_B(X, tri):
    """Egrilik operatoru (m, 3, 3, 9)."""
    A, D = _t6(X, tri)
    G = np.zeros((len(tri), 12, 9))
    for i in range(3):
        G[:, 2 * i, 3 * i + 1] = G[:, 2 * i + 1, 3 * i + 2] = -1.0
    for k, (i, j) in enumerate(_KEN):
        d = X[tri[:, j]] - X[tri[:, i]]
        l = np.linalg.norm(d, axis=1)
        c, s = (d / l[:, None]).T
        for e, (ts, tn) in enumerate(((c, -s), (s, c))):      # beta = beta_s * teget + beta_n * normal
            r = 6 + 2 * k + e
            G[:, r, 3 * i] += 1.5 / l * ts
            G[:, r, 3 * j] -= 1.5 / l * ts
            for q in (i, j):
                G[:, r, 3 * q + 1] += 0.25 * c * ts + 0.5 * s * tn
                G[:, r, 3 * q + 2] += 0.25 * s * ts - 0.5 * c * tn
    return A, np.einsum("mgij,mjk->mgik", _B(D), G)


def donus(sd, ap, E_, fy):
    """Duzlem gerilmede J2 geri donusu. sd: deneme gerilmesi (..., 3); donus: (gerilme, plastik uzama, teget (..., 3, 3))."""
    H, Gm = PEK * E_, E_ / 2 / (1 + NU)
    C = E_ / (1 - NU**2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])
    a, b = (sd[..., 0] + sd[..., 1]) ** 2 / 6, (sd[..., 1] - sd[..., 0]) ** 2 / 2 + 2 * sd[..., 2] ** 2
    k1, k2, r23 = E_ / (3 * (1 - NU)), 2 * Gm, np.sqrt(2 / 3)
    pl = np.sqrt(a + b) > r23 * (fy + H * ap) * (1 + 1e-10)
    g = np.zeros_like(a)

    def f(g):
        n1, n2 = 1 + k1 * g, 1 + k2 * g
        p = np.sqrt(a / n1**2 + b / n2**2)
        dp = -(a * k1 / n1**3 + b * k2 / n2**3) / np.maximum(p, 1e-30)
        R = r23 * (fy + H * (ap + r23 * g * p))
        return p - R, dp - r23 * H * r23 * (p + g * dp)
    if pl.any():
        for _ in range(60):
            v, d = f(g)
            dg = np.where(pl, -v / np.where(pl, d, -1.0), 0.0)
            g = np.maximum(g + dg, 0.0)
            if np.abs(v[pl]).max() < 1e-9 * np.max(fy):
                break
    n1, n2 = 1 + k1 * g, 1 + k2 * g
    top, fark = (sd[..., 0] + sd[..., 1]) / n1, (sd[..., 0] - sd[..., 1]) / n2
    s = np.stack([(top + fark) / 2, (top - fark) / 2, sd[..., 2] / n2], -1)
    p = np.sqrt(a / n1**2 + b / n2**2)
    ap2 = ap + r23 * g * p
    # teget: Xi - N N^T
    q1, q2 = E_ / (1 - NU) / n1, 2 * Gm / n2
    Xi = np.zeros(s.shape + (3,))
    Xi[..., 0, 0] = Xi[..., 1, 1] = (q1 + q2) / 2
    Xi[..., 0, 1] = Xi[..., 1, 0] = (q1 - q2) / 2
    Xi[..., 2, 2] = q2 / 2
    P = np.array([[2, -1, 0], [-1, 2, 0], [0, 0, 6]]) / 3
    Ps = s @ P
    XP = np.einsum("...ij,...j->...i", Xi, Ps)
    be = 2 / 3 * H * p**2 / np.maximum(1 - 2 / 3 * H * g, 1e-6)
    pay = np.where(pl, 1 / np.maximum(np.einsum("...i,...i->...", Ps, XP) + be, 1e-30), 0.0)
    return s, ap2, Xi - pay[..., None, None] * XP[..., :, None] * XP[..., None, :]


class Yay:
    """f(d) = k d; cekmede ust, basincta alt siniri olan, sinirdan sonra cok az pekleen yaylar. S: (yay, serbestlik)."""

    def __init__(self, S, k, cekme, basinc, tur):
        n = S.shape[0]
        self.S, self.tur = csr_matrix(S), tur
        self.k, self.c, self.b = (np.broadcast_to(np.asarray(v, float), (n,)) for v in (k, cekme, basinc))

    def kuvvet(self, u):
        d = self.S @ u
        f = self.k * d
        ust, alt = f > self.c, f < -self.b
        kt = np.where(ust, np.where(self.c > 0, PEK, 0) * self.k, np.where(alt, np.where(self.b > 0, PEK, 0) * self.k, self.k))
        f = np.where(ust, self.c + kt * (d - self.c / self.k), np.where(alt, -self.b + kt * (d + self.b / self.k), f))
        return f, kt, d


class Model:
    """Ortak dugum numaralari ile bir ya da daha cok levha ve yaylar. T: serbestlik donusumu (u = T q)."""

    def __init__(self, ndof):
        self.n, self.parca, self.yay = ndof, [], []

    def egilme(self, X, tri, t, fy, kay=0):
        """kay: bu levhanin ilk dugumunun serbestlik kaymasi."""
        A, B = egilme_B(X, tri)
        d = (3 * tri[:, :, None] + np.arange(3)).reshape(len(tri), 9) + kay
        w = A[:, None] / 3 * (t * t / 4)                     # normallestirilmis gerilme s* = 4 m / t2, E* = E t / 3
        self.parca.append({"X": X, "tri": tri, "t": t, "fy": fy, "B": B, "d": d, "w": np.broadcast_to(w, (len(tri), 3)), "E": E * t / 3, "uz": t / 2, "tur": "egilme"})
        return self.parca[-1]

    def duzlem(self, X, tri6, t, fy):
        A, D = _t6(X, tri6[:, :3])
        d = (2 * tri6[:, :, None] + np.arange(2)).reshape(len(tri6), 12)
        self.parca.append({"X": X, "tri": tri6, "t": t, "fy": fy, "B": _B(D), "d": d, "w": np.broadcast_to(A[:, None] / 3 * t, (len(tri6), 3)), "E": E, "uz": 1.0, "tur": "duzlem", "A": A})
        return self.parca[-1]

    def bagla(self, T):
        self.T = csr_matrix(T)
        for p in self.parca:
            p["eps"], p["epl"], p["ap"] = np.zeros(p["w"].shape + (3,)), np.zeros(p["w"].shape + (3,)), np.zeros(p["w"].shape)
            m = p["d"].shape[1]
            p["ort"] = _ortala(p["X"], p["tri"][:, :3], p["t"])
            p["ij"] = np.repeat(p["d"], m, 1).ravel(), np.tile(p["d"], (1, m)).ravel()

    def _ic(self, u, teget=True):
        F, I, J, V, yeni = np.zeros(self.n), [], [], [], []
        for p in self.parca:
            C = p["E"] / (1 - NU**2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])
            e = np.einsum("mgij,mj->mgi", p["B"], u[p["d"]])
            # plastik uzama egilmede yuzeydekidir: egrilik x t/2; pekleseme de ona gore olceklenir
            s, ap, Ct = donus((e - p["epl"]) @ C, p["ap"] / p["uz"], p["E"], p["fy"])
            ap = ap * p["uz"]
            F += np.bincount(p["d"].ravel(), np.einsum("mg,mgij,mgi->mj", p["w"], p["B"], s, optimize=True).ravel(), self.n)
            if teget:
                m, g, i, a = p["B"].shape
                BD = (Ct * p["w"][..., None, None] @ p["B"]).reshape(m, g * i, a)
                I.append(p["ij"][0]), J.append(p["ij"][1]), V.append((p["B"].reshape(m, g * i, a).transpose(0, 2, 1) @ BD).ravel())
            yeni.append((e, e - s @ np.linalg.inv(C), ap, s))
        K = coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), (self.n, self.n)).tocsr() if teget else None
        for y in self.yay:
            f, kt, _ = y.kuvvet(u)
            F += y.S.T @ f
            if teget:
                K = K + y.S.T @ diags(kt) @ y.S
        return F, K, yeni

    def adim(self, q, P):
        """Verilen dis yukte denge (indirgenmis P)."""
        T = self.T
        tol = 1e-5 * max(np.abs(P).max(), 1.0)
        F, K, yeni = self._ic(T @ q)
        r = P - T.T @ F
        for self.tekrar in range(25):
            dq = splu((T.T @ K @ T).tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True}).solve(r)
            a, n0 = 1.0, np.linalg.norm(r)
            while True:                                       # temas acilip kapanirken artik gecici buyuyebilir
                r2 = P - T.T @ self._ic(T @ (q + a * dq), False)[0]
                if np.linalg.norm(r2) < GEVSEK * n0 or a < 0.2:
                    break
                a /= 2
            _, K, yeni = self._ic(T @ (q + a * dq))
            q, r = q + a * dq, r2
            if not np.isfinite(r).all() or np.abs(q).max() > 1e4:
                break
            if np.abs(r).max() < tol:
                return q, yeni
        raise Yakinsamadi

    def ilerlet(self, P, sinir, en=3.0, dl=0.5, ince=0.03):
        """Yuk katsayisini 'sinir' asilana dek artirir. sinir(u, model) -> (oran, ad), 1 = sinirda. Donus: (katsayi, ad, u(1), u(son))."""
        q, lam, u1 = np.zeros(self.T.shape[1]), 0.0, None
        ad, son = "", None
        while lam < en - 1e-9:
            y = min(lam + dl, en)
            if lam < 1 - 1e-9 < y:
                y = 1.0
            try:
                q2, yeni = self.adim(q, y * P)
            except (Yakinsamadi, RuntimeError):
                if dl < ince * max(y, 0.2):
                    ad = ad or "Denge bulunamadı"
                    break
                dl /= 2
                continue
            zor = self.tekrar > 7
            es = [(p["epl"], p["ap"], p.get("s")) for p in self.parca]
            for p, (e, pl, ap, s) in zip(self.parca, yeni):
                p["epl"], p["ap"], p["s"] = pl, ap, s
            o, ad = sinir(self.T @ q2, self)
            if o > 1 and dl > ince * max(y, 0.2):             # siniri kucuk adimla yakala
                for p, v in zip(self.parca, es):
                    p["epl"], p["ap"], p["s"] = v
                dl /= 2
                continue
            q, lam = q2, y
            if not zor and o < 0.2:
                dl *= 1.6
            son = self.T @ q
            if abs(lam - 1) < 1e-9:
                u1 = son, [(p["s"], p["ap"]) for p in self.parca]
            if o > 1:
                break
        else:
            ad = ""
        return lam, ad, u1, son


def _ortala(X, tri, r):
    """Eleman degerlerini r yaricapinda alan agirlikli ortalayan matris: sivri koselerdeki tekil uzama agin sikligina baglidir,
    levha kuraminin ayirt edemedigi kalinlik mertebesindeki bolgede ortalamasi alinir."""
    from scipy.spatial import cKDTree
    p = X[tri]
    A = np.abs((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])) / 2
    k = cKDTree(p.mean(1))
    S = k.sparse_distance_matrix(k, r, output_type="coo_matrix")
    i, j = np.r_[S.row, np.arange(len(tri))], np.r_[S.col, np.arange(len(tri))]
    i, j = np.unique(np.stack([i, j]), axis=1)
    W = coo_matrix((A[j], (i, j)), (len(tri),) * 2).tocsr()
    return diags(1 / np.asarray(W.sum(1)).ravel()) @ W


def uzama(p, ap=None):
    """Eleman basina ortalanmis plastik uzama."""
    return p["ort"] @ (p["ap"] if ap is None else ap).mean(1)


def plastik(m):
    return max(float(uzama(p).max()) for p in m.parca)


def orta_dugum(X, tri):
    """T3 agindan T6: (X6, tri6)."""
    k = np.sort(np.concatenate([tri[:, [i, j]] for i, j in _KEN]), 1)
    u, ters = np.unique(k, axis=0, return_inverse=True)
    return np.r_[X, (X[u[:, 0]] + X[u[:, 1]]) / 2], np.c_[tri, len(X) + ters.reshape(3, -1).T]


def eksen(noktalar, h, alt, ust):
    """Verilen noktalardan gecen, araligi h'yi asmayan 1B bolme."""
    v = np.unique(np.round([alt, *[p for p in noktalar if alt < p < ust], ust], 3))
    s = [v[0]]
    for p in v[1:]:
        if p - s[-1] > 0.25 * h or p == v[-1]:
            s.append(p)
    if len(s) > 2 and s[-1] - s[-2] < 0.25 * h:
        s.pop(-2)
    return np.concatenate([np.linspace(a, b, max(int(np.ceil((b - a) / h)), 1), endpoint=False) for a, b in zip(s, s[1:])] + [[s[-1]]])


def izgara(xs, ys):
    """Dikdortgen gozlerden ucgen ag; kosegenler sirayla doner."""
    X = np.stack(np.meshgrid(xs, ys, indexing="ij"), -1).reshape(-1, 2)
    i, j = (v.ravel() for v in np.meshgrid(np.arange(len(xs) - 1), np.arange(len(ys) - 1), indexing="ij"))
    n = lambda a, b: a * len(ys) + b
    a, b, c, d = n(i, j), n(i + 1, j), n(i + 1, j + 1), n(i, j + 1)
    tek = ((i + j) % 2).astype(bool)
    return X, np.r_[np.c_[a, b, np.where(tek, d, c)], np.c_[np.where(tek, b, a), c, d]]


def icinde(P, C):
    """Noktalar cokgenin icinde mi? (isin yontemi)"""
    x, y = P.T
    out = np.zeros(len(P), bool)
    for (x0, y0), (x1, y1) in zip(C, np.roll(C, -1, 0)):
        if y0 != y1:
            out ^= ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) / (y1 - y0) * (x1 - x0))
    return out


def cokgen(C, h, ek=()):
    """Cokgen icin ucgen ag. ek: agda dugum olmasi istenen noktalar."""
    from scipy.spatial import Delaunay
    C = np.asarray(C, float)
    ken = np.concatenate([a + (b - a) * np.linspace(0, 1, max(int(np.ceil(np.linalg.norm(b - a) / h)), 1), endpoint=False)[:, None] for a, b in zip(C, np.roll(C, -1, 0)) if np.linalg.norm(b - a) > 1e-6])
    x, y = (np.arange(C[:, k].min(), C[:, k].max() + h, s) for k, s in ((0, h), (1, h * 0.866)))
    G = np.stack(np.meshgrid(x, y, indexing="ij"), -1)
    G[:, 1::2, 0] += h / 2
    G = G.reshape(-1, 2)
    G = G[icinde(G, C)]
    ek = np.asarray(ek, float).reshape(-1, 2)
    uzak = lambda P, Q, d: P if not len(Q) or not len(P) else P[np.min(np.linalg.norm(P[:, None] - Q[None], axis=2), 1) > d]
    if len(ek):
        ek = uzak(ek, ken, 0.3 * h)
        s = []
        for p in ek:
            if all(np.linalg.norm(p - v) > 0.3 * h for v in s):
                s.append(p)
        ek = np.array(s).reshape(-1, 2)
    G = uzak(uzak(G, ken, 0.6 * h), ek, 0.6 * h)
    X = np.r_[ken, ek, G]
    t = Delaunay(X).simplices
    p = X[t]
    A = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])
    t = np.where((A < 0)[:, None], t[:, ::-1], t)
    t = t[(np.abs(A) > 1e-3 * h * h) & icinde(p.mean(1), C)]
    kul = np.unique(t)
    yeni = np.full(len(X), -1)
    yeni[kul] = np.arange(len(kul))
    return X[kul], yeni[t]


def burkulma(X, tri, t, s, T):
    """Elastik burkulma carpani. s: (eleman, 3) duzlem ici gerilme; T: egilme serbestliklerinin donusumu. Burkulma yoksa inf."""
    en = (s[:, 0] + s[:, 1]) / 2 - np.hypot((s[:, 0] - s[:, 1]) / 2, s[:, 2])   # en kucuk asal gerilme
    if en.min() > -1e-3 * max(float(np.abs(s).max()), 1e-9):
        return np.inf
    A, B = egilme_B(X, tri)
    C = E * t**3 / 12 / (1 - NU**2) * np.array([[1, NU, 0], [NU, 1, 0], [0, 0, (1 - NU) / 2]])
    K = np.einsum("m,mgia,ij,mgjb->mab", A / 3, B, C, B, optimize=True)
    p = X[tri]
    b = np.stack([p[:, 1, 1] - p[:, 2, 1], p[:, 2, 1] - p[:, 0, 1], p[:, 0, 1] - p[:, 1, 1]], 1)
    c = np.stack([p[:, 2, 0] - p[:, 1, 0], p[:, 0, 0] - p[:, 2, 0], p[:, 1, 0] - p[:, 0, 0]], 1)
    dN = np.stack([b, c], 1) / (2 * A)[:, None, None]
    S = np.stack([np.stack([s[:, 0], s[:, 2]], 1), np.stack([s[:, 2], s[:, 1]], 1)], 1)
    Kg = np.einsum("m,mia,mij,mjb->mab", A * t, dN, S, dN)
    d = (3 * tri[:, :, None] + np.arange(3)).reshape(len(tri), 9)
    n, kur = 3 * len(X), lambda V, d: coo_matrix((V.ravel(), (np.repeat(d, d.shape[1], 1).ravel(), np.tile(d, (1, d.shape[1])).ravel())), (n, n)).tocsr()
    T = csr_matrix(T)
    K, Kg = (T.T @ kur(K, d) @ T).tocsc(), (T.T @ kur(Kg, 3 * tri) @ T).tocsc()
    v = eigsh(-Kg, k=1, M=K, which="LA", return_eigenvectors=False)   # -Kg x = (1/lam) K x
    return 1 / float(v[0]) if v[0] > 1e-12 else np.inf
