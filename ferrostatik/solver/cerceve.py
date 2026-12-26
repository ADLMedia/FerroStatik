"""3B cubuk cozucu (seyrek dogrudan). Birim: N, mm, ton/1000 (kutle: N*s2/mm). Eleman yerel eksenleri: x eksen, z kesit yuksekligi, y = z x x."""
from __future__ import annotations

import numpy as np
import scipy.linalg as la
import scipy.sparse as sp
import scipy.sparse.linalg as sl

E_, G_ = 200000.0, 77200.0                                   # CYTHYE simgeler listesi; dayanim formulleriyle ayni


class Oynak(RuntimeError):
    def __init__(self, dugum):
        super().__init__("Taşıyıcı sistem oynak: bu noktada çubuklar serbestçe dönüyor ya da kayıyor.")
        self.dugum = dugum


def eksenler(D, Y):
    """Butun elemanlar bir arada: boylar ve yerel eksenler (eleman, 3, 3)."""
    L = np.linalg.norm(D, axis=1)
    x = D / L[:, None]
    z = Y - np.einsum("ei,ei->e", Y, x)[:, None] * x
    kotu = np.linalg.norm(z, axis=1) < 1e-3
    if kotu.any():
        z[kotu] = np.cross(x[kotu], np.where(np.abs(x[kotu, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    z /= np.linalg.norm(z, axis=1)[:, None]
    return L, np.stack([x, np.cross(z, x), z], 1)


def rijitlikler(A, Iy, Iz, It, L, P, f=1.0):
    """Yerel rijitlik matrisleri (eleman, 12, 12). P: eksenel kuvvet (cekme +), ikinci mertebe etkisi. f: rijitlik carpani."""
    k = np.zeros((len(L), 12, 12))
    for i, j, v in ((0, 6, f * E_ * A / L), (3, 9, f * G_ * It / L)):
        k[:, i, i] += v; k[:, j, j] += v; k[:, i, j] -= v; k[:, j, i] -= v
    for I, ix, s in ((Iz, (1, 5, 7, 11), 1), (Iy, (2, 4, 8, 10), -1)):
        a, b, c = 12 * E_ * I / L**3 * f + 1.2 * P / L, s * (6 * E_ * I / L**2 * f + P / 10), 2 * E_ * I / L * f
        u, v = 2 * c + 2 * P * L / 15, c - P * L / 30
        m = np.array([[a, b, -a, b], [b, u, -b, v], [-a, -b, a, -b], [b, v, -b, u]])
        k[:, np.array(ix)[:, None], np.array(ix)] += m.transpose(2, 0, 1)
    return k


class Cerceve:
    def __init__(self, X):
        self.X = np.asarray(X, float)
        self.el = []                 # (i, j, kesit, yukseklik, serbest)
        self.sabit = set()
        self.kol = []
        self.diyafram = []           # [dugum listesi]
        self._hazir = False

    def eleman(self, i, j, k, yukseklik, serbest=()):
        """serbest: yerel mafsal serbestlikleri (3..5 i ucu, 9..11 j ucu)."""
        self.el.append((i, j, k, np.asarray(yukseklik, float), tuple(serbest)))
        self._hazir = False

    def mesnet(self, n, dof=range(6)):
        self.sabit |= {6 * n + d for d in dof}
        self._hazir = False

    def hazirla(self, P=None, f=1.0, kapali=None):
        """Rijitligi kurar ve carpanlara ayirir. P: eleman eksenel kuvvetleri (cekme +). kapali: eksenel rijitligi sayilmayan elemanlar (maske)."""
        n, m = len(self.X), len(self.el)
        i, j = (np.array([e[u] for e in self.el], int) for u in (0, 1))
        L, self.R3 = eksenler(self.X[j] - self.X[i], np.array([e[3] for e in self.el], float))
        self.L = L
        self.dof = np.c_[6 * i[:, None] + np.arange(6), 6 * j[:, None] + np.arange(6)]
        self.T = np.zeros((m, 12, 12))
        for u in range(0, 12, 3):
            self.T[:, u:u + 3, u:u + 3] = self.R3
        A, Iy, Iz, It = np.array([(e[2].A, e[2].Iy, e[2].Iz, e[2].It) for e in self.el], float).T
        if kapali is not None:
            A = np.where(kapali, 1e-3 * A, A)
        kl = rijitlikler(A, Iy, Iz, It, L, np.zeros(m) if P is None else np.asarray(P, float), f)
        w = np.zeros((m, 12, 3))                             # yerel yayili yuk -> dugum yukleri
        for a, b in ((0, 0), (6, 0), (1, 1), (7, 1), (2, 2), (8, 2)):
            w[:, a, b] = L / 2
        w[:, 5, 1] = w[:, 10, 2] = L * L / 12
        w[:, 11, 1] = w[:, 4, 2] = -L * L / 12
        grup = {}
        for q, e in enumerate(self.el):
            if e[4]:
                grup.setdefault(e[4], []).append(q)
        for r, g in grup.items():                            # mafsalli uclar: serbestlik elenir
            r, o, g = np.array(r), np.array([q for q in range(12) if q not in r]), np.array(g)
            al = lambda M, a, b: M[g[:, None, None], a[:, None], b]
            S = np.linalg.solve(al(kl, r, r), np.concatenate([al(kl, r, o), w[g[:, None], r]], 2))
            kr = al(kl, o, r)
            kk, ww = np.zeros((len(g), 12, 12)), np.zeros((len(g), 12, 3))
            kk[:, o[:, None], o] = al(kl, o, o) - kr @ S[:, :, :len(o)]
            ww[:, o] = w[g[:, None], o] - kr @ S[:, :, len(o):]
            kl[g], w[g] = kk, ww
        self.KT, self.PW = kl @ self.T, w @ self.R3
        Kg = np.einsum("eki,ekj->eij", self.T, self.KT)
        self.K = sp.csc_matrix((Kg.ravel(), (np.repeat(self.dof, 12, 1).ravel(), np.tile(self.dof, (1, 12)).ravel())), (6 * n, 6 * n))
        self.B = self._donusum(n)
        Kr = (self.B.T @ self.K @ self.B).tocsc()
        if not Kr.shape[0]:                                  # butun uclar tutulu
            self.olcek, self._lu, self.pivot, self._hazir = np.zeros(0), None, (1.0, 1.0), True
            return
        # kosegene gore olcekle: birim (mm, radyan, diyafram kolu) farklari kararlilik esigini bozmasin
        s = np.sqrt(np.maximum(np.abs(Kr.diagonal()), 1e-300))
        self.olcek = 1 / s
        Ks = (sp.diags(self.olcek) @ Kr @ sp.diags(self.olcek)).tocsc()
        op = dict(diag_pivot_thresh=0.0, options=dict(SymmetricMode=True), permc_spec="MMD_AT_PLUS_A")
        try:
            self._lu = sl.splu(Ks, **op)
            d = self._lu.U.diagonal()
            kotu = d.min() <= 1e-11
        except RuntimeError:
            kotu = True
        if kotu:                                             # oynak yeri bulmak icin cok kucuk yay ekle
            y = sl.splu((Ks + 1e-9 * sp.identity(Ks.shape[0])).tocsc(), **op)
            v = np.abs(self.B @ (self.olcek * y.solve(np.random.default_rng(1).standard_normal(Kr.shape[0])))).reshape(-1, 6)
            raise Oynak(int(np.argmax(v[:, :3].max(1) + 1000 * v[:, 3:].max(1))))
        self.pivot = (float(d.min()), float(d.max()))
        self._hazir = True

    def _cz(self, b):
        if self._lu is None:
            return np.zeros_like(b)
        o = self.olcek if b.ndim == 1 else self.olcek[:, None]
        return o * self._lu.solve(o * np.asarray(b))

    def yuk(self, W=None, F=None):
        """Yayili yuk W (eleman, 3) genel eksende N/mm + tekil F -> dugum yuk vektoru."""
        if not self._hazir:
            self.hazirla()
        out = np.zeros(6 * len(self.X)) if F is None else np.array(F, float).ravel()
        if W is not None:
            p = np.einsum("eki,ekj,ej->ei", self.T, self.PW, W)
            np.add.at(out, self.dof, p)
        return out

    def coz(self, F):
        """F: (6n,) ya da (6n, durum). Donus: yer degistirme, mesnet/kol tepkisi."""
        if not self._hazir:
            self.hazirla()
        F = np.asarray(F, float).reshape(6 * len(self.X), -1)
        u = self.B @ self._cz(np.asarray(self.B.T @ F))
        return u, self.K @ u - F

    def kuvvet(self, u, W=None):
        """Eleman uc kuvvetleri, yerel (eleman, 12) ya da (eleman, 12, durum)."""
        f = np.einsum("eij,ej...->ei...", self.KT, u[self.dof])
        return f if W is None else f - np.einsum("eij,ej...->ei...", self.PW, W)

    def mesnet_tepkisi(self, R):
        """Her mesnet dugumunde (rijit kollariyla birlikte) toplam tepki: {dugum: (6, durum)}."""
        out = {}
        g = {}
        for q in range(len(self.X)):
            g.setdefault(self._bul(q), []).append(q)
        for m in sorted({d // 6 for d in self.sabit}):
            t = np.zeros((6, R.shape[1]))
            for q in g[self._bul(m)]:
                f, mo = R[6 * q:6 * q + 3], R[6 * q + 3:6 * q + 6]
                t[:3] += f
                t[3:] += mo + np.cross(self.X[q] - self.X[m], f, axisb=0, axisc=0)
            out[m] = t
        return out

    def _bul(self, a):
        while self._ust[a] != a:
            a = self._ust[a]
        return a

    def _donusum(self, n):
        # kol gruplari: her grupta bir ana dugum; mesnetli, yoksa diyaframdaki dugum ana olur
        ust = self._ust = list(range(n))
        ms = {d // 6 for d in self.sabit}
        dy = {q for g in self.diyafram for q in g}            # doseme kendi dugumunden baglansin: grubun ana dugumu o olur
        for a, b in self.kol:
            a, b = self._bul(a), self._bul(b)
            if a != b:
                if a in ms and b in ms:
                    raise ValueError("Bir rijit düğüm grubunda iki mesnet var; mesnet seçimini kontrol edin.")
                if b in ms or b in dy and a not in ms | dy:
                    a, b = b, a
                ust[b] = a

        def bagla(ciftler, tam):
            """bagimli dugum -> ana dugum; tam: 6 serbestlik, degilse yalniz ux, uy, rz (diyafram)."""
            r, c, v = [], [], []
            for q in range(n):
                m = ciftler.get(q, q)
                x, y, z = self.X[q] - self.X[m]
                for d in range(6):
                    if m != q and not tam and d in (2, 3, 4):
                        r.append(6 * q + d); c.append(6 * q + d); v.append(1.0)
                        continue
                    t = [(d, 1.0)]
                    if m != q and d < 3:
                        t += {0: [(4, z if tam else 0), (5, -y)], 1: [(3, -z if tam else 0), (5, x)], 2: [(3, y), (4, -x)]}[d]
                    for g, w in t:
                        if w:
                            r.append(6 * q + d); c.append(6 * m + g); v.append(w)
            return sp.csc_matrix((v, (r, c)), (6 * n, 6 * n))
        B = bagla({q: self._bul(q) for q in range(n)}, True)
        serbest = np.array([ust[a // 6] == a // 6 and a not in self.sabit for a in range(6 * n)])
        kullanildi = set()
        for dl in self.diyafram:
            g = sorted({self._bul(q) for q in dl} - ms - kullanildi)
            kullanildi |= set(g)
            if len(g) > 1:
                B = B @ bagla({q: g[0] for q in g}, False)
                for q in g[1:]:
                    serbest[[6 * q, 6 * q + 1, 6 * q + 5]] = False
        return B[:, np.flatnonzero(serbest)].tocsc()

    def modlar(self, m, hedef=0.95, enfazla=240, enaz=120):
        """Yuke bagli Ritz vektorleriyle modlar (yalniz yatay kutle, TBDY 4.5.9.1). m: dugum kutlesi.

        enaz: kutle katilimi %95'i daha 20-40 modda gecer ama ic kuvvetler o zaman %7'ye kadar sapar; 120'de fark %0.1 altinda (400 modla denendi).
        Yerel titresimlerle (asik vb.) ugrasmadan yatay kutleyi toplar. Donus: T, mod sekli, katilim carpani (2,mod), kutle orani (2,mod)
        """
        n = len(self.X)
        D = np.zeros(6 * n)
        D[0::6] = D[1::6] = m
        M = (self.B.T @ sp.diags(D) @ self.B).tocsc()
        r = np.zeros((6 * n, 2))
        r[0::6, 0] = r[1::6, 1] = 1
        for d in self.sabit:
            r[d] = 0
        Lr = self.B.T @ (D[:, None] * r)
        top = np.array([(D * r[:, q]).sum() for q in (0, 1)])
        V = np.zeros((M.shape[0], 0))
        blok = self._cz(np.asarray(Lr))
        Kr = self.B.T @ self.K @ self.B
        while True:
            for _ in range(10):
                for _ in (0, 1):
                    blok = blok - V @ (V.T @ (M @ blok))
                yeni = []
                for b in blok.T:
                    for q in yeni:
                        b = b - q * (q @ (M @ b))
                    s = float(b @ (M @ b))
                    if s > 1e-18:
                        yeni.append(b / np.sqrt(s))
                if not yeni:
                    break
                V = np.c_[V, np.array(yeni).T]
                blok = self._cz(np.asarray(M @ np.array(yeni).T))
            w2, z = la.eigh(V.T @ (Kr @ V))
            Q = V @ z
            g = np.asarray(Lr.T @ Q)
            oran = g**2 / np.maximum(top[:, None], 1e-30)
            if min(oran.sum(1)) >= hedef and V.shape[1] >= enaz or V.shape[1] >= enfazla or not yeni:
                break
        return 2 * np.pi / np.sqrt(w2), self.B @ Q, g, oran


def cqc(T, xi=0.05):
    """Tam karesel birlestirme katsayilari (TBDY EK 4B)."""
    b = T[None, :] / T[:, None]
    return 8 * xi**2 * (1 + b) * b**1.5 / ((1 - b * b) ** 2 + 4 * xi**2 * b * (1 + b) ** 2)


def _paylasilan(M, c, n):
    """n dugumunde (rijit kollariyla) c'den baska bir cubuk var mi?"""
    if not hasattr(M, "_komsu"):
        M._komsu = {}
        for d in M.cubuklar.values():
            for _, q in d.dugum:
                M._komsu.setdefault(q, set()).add(d.id)
        M._kolu = {}
        for a, b in M.kollar:
            M._kolu.setdefault(a, set()).add(b)
            M._kolu.setdefault(b, set()).add(a)
    return bool(M._komsu.get(n, set()) - {c.id}) or bool(M._kolu.get(n))


def _donen_dugumler(M):
    """Butun uclari mafsalli dugum kendi basina doner. Oralarda bir uc (en uzun cubuk) dugume sabitlenir;
    diger uclar mafsalli oldugundan aktardigi moment yalniz eksen kacikligindan gelir. -> {(cubuk, uc)}"""
    ata = list(range(len(M.dugumler)))

    def bul(x):
        while ata[x] != x:
            ata[x] = ata[ata[x]]
            x = ata[x]
        return x
    for a, b in M.kollar:
        ata[bul(a)] = bul(b)
    tutan, aday = {bul(n) for n in M.mesnetler}, {}
    for c in M.cubuklar.values():
        if c.id in M.bagsiz or len(c.dugum) < 2:
            continue
        for q, (_, n) in enumerate(c.dugum):
            k = 0 if q == 0 else 1 if q == len(c.dugum) - 1 else None
            if k is None or c.uc[k] != "mafsal":
                tutan.add(bul(n))
            else:
                aday.setdefault(bul(n), []).append((c.tur in ("kolon", "makas", "kiris"), c.L, c.id, k))
    out, kalan = set(), {g: v for g, v in aday.items() if g not in tutan}
    diger = lambda i, k: bul(M.cubuklar[i].dugum[-1 if k == 0 else 0][1])
    while kalan:                                             # once diger ucu tutulu olan cubuklar (kolon gibi)
        g, v = max(kalan.items(), key=lambda x: max((diger(i, k) in tutan, t, L, i, k) for t, L, i, k in x[1]))
        out.add(max((diger(i, k) in tutan, t, L, i, k) for t, L, i, k in v)[3:])
        tutan.add(g)
        del kalan[g]
    for c in M.cubuklar.values():                            # tek dugume asili, diger ucu bosta cubuk: asili oldugu ucta sabit
        if c.id not in M.bagsiz and len(c.dugum) > 1 and "bos" in c.uc and "mafsal" in c.uc:
            k = c.uc.index("mafsal")
            ucta = c.dugum[0 if k == 0 else -1][1]
            if not any(bul(n) in tutan | set(aday) and bul(n) != bul(ucta) and _paylasilan(M, c, n) for _, n in c.dugum):
                out.add((c.id, k))
    return out


def modelden(M, h):
    """Hesap modelinden cerceve + kendi agirligi yuk vektoru. C.meta: (cubuk id, s, t)."""
    from dataclasses import replace

    from ..model import guse
    from .kesit import kesit, tamamla
    kaba = tamamla(h, M.cubuklar)
    ks = {p: kesit(s) for p, s in h.secs.items()}
    C = Cerceve(M.dugumler)
    C.meta, C.ks = [], ks
    C.kaba = sorted(kaba & {c.profil for c in M.cubuklar.values()})
    sabit = _donen_dugumler(M)
    M.guse = guse.guseler(M, h)
    for c in M.cubuklar.values():
        if c.id in M.bagsiz:
            continue
        n = len(c.dugum)
        for q, ((s, i), (t, j)) in enumerate(zip(c.dugum, c.dugum[1:])):
            if np.linalg.norm(M.dugumler[i] - M.dugumler[j]) < 0.5:
                continue
            sb = []
            if q == 0 and c.uc[0] == "mafsal" and (c.id, 0) not in sabit:
                sb += [4, 5]
            if q == n - 2 and c.uc[1] == "mafsal" and (c.id, 1) not in sabit:
                sb += [10, 11]
            k, G = ks[c.profil], M.guse.get(c.id)
            C.eleman(i, j, replace(k, Iy=guse.eleman_ataleti(k, G, s, t)) if G else k, c.yerel, sb)
            C.meta.append((c.id, s, t))
    bos = {n for i in M.bagsiz for _, n in M.cubuklar[i].dugum}
    C.kol = [k for k in M.kollar if not bos & set(k)]
    C.bos = sorted(set(range(len(M.dugumler))) - {n for e in C.el for n in e[:2]} - {n for k in C.kol for n in k})
    for n in C.bos:                                          # hesaba girmeyen dugum: tutulu ve yuksuz
        C.mesnet(n, range(6))
    for n, t in M.mesnetler.items():
        C.mesnet(n, range(6) if t == "ankastre" else range(3))
    C.hazirla()
    C.w0 = np.zeros((len(C.el), 3))
    C.w0[:, 2] = [-e[2].A * 7.85e-6 * 9.81 for e in C.el]
    return C, C.yuk(C.w0)
