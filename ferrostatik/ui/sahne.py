"""3B gorunum. Yalniz PySide6'nin kendi OpenGL'i kullanilir, ek paket gerekmez."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QMatrix4x4, QPainter, QSurfaceFormat, QVector3D, QVector4D
from PySide6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

RENK = {"kolon": (0.27, 0.51, 0.89), "dikme": (0.45, 0.62, 0.86), "kiris": (0.20, 0.66, 0.45), "makas": (0.91, 0.55, 0.20), "asik": (0.72, 0.60, 0.36),
        "kusak": (0.60, 0.72, 0.42), "capraz": (0.72, 0.38, 0.79), "boru": (0.52, 0.56, 0.75), "levha": (0.62, 0.64, 0.68)}
SECILI = (1.0, 0.86, 0.10)
VS = """#version 330 core
layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec4 c;
uniform mat4 mvp; out vec3 vn; out vec4 vc;
void main(){ gl_Position = mvp*vec4(p,1.0); vn=n; vc=c; }"""
FS = """#version 330 core
in vec3 vn; in vec4 vc; out vec4 o; uniform vec3 isik; uniform float golge; uniform float saydam;
void main(){ if(vc.a<0.01) discard; float s = golge>0.5 ? 0.45+0.55*abs(dot(normalize(vn),isik)) : 1.0; o=vec4(vc.rgb*s, vc.a*saydam); }"""
ORAN = ((0.80, (0.24, 0.66, 0.36), "0,80 altı"), (0.95, (0.93, 0.79, 0.15), "0,80 – 0,95"), (1.0 + 1e-9, (0.95, 0.52, 0.13), "0,95 – 1,00"), (1e99, (0.86, 0.16, 0.16), "1,00 üstü: kurtarmıyor"))
BAKILMADI = (0.74, 0.76, 0.80)
GL_TRI, GL_LINES, GL_POINTS = 4, 1, 0


def bicim():
    f = QSurfaceFormat()
    f.setVersion(3, 3)
    f.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    f.setDepthBufferSize(24)
    f.setSamples(4)
    QSurfaceFormat.setDefaultFormat(f)


class _Demet:
    """Tek cizim demeti: konum+normal sabit, renk degisebilir."""

    def __init__(self):
        self.n = 0
        self.vao = QOpenGLVertexArrayObject()
        self.b = [QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer) for _ in range(3)]

    def yukle(self, prog, V, N, C):
        if not self.vao.isCreated():
            self.vao.create()
            [b.create() for b in self.b]
        self.vao.bind()
        for k, (a, b) in enumerate(zip((V, N, C), self.b)):
            d = np.ascontiguousarray(a, np.float32)
            b.bind()
            b.allocate(d.tobytes(), d.nbytes)
            prog.enableAttributeArray(k)
            prog.setAttributeBuffer(k, 0x1406, 0, d.shape[1], 0)
        self.vao.release()
        self.n = len(V)

    def ciz(self, gl, tip):
        if self.n:
            self.vao.bind()
            gl.glDrawArrays(tip, 0, self.n)
            self.vao.release()


class _Ust(QWidget):
    """Mafsal/mesnet isaretleri: 3B'nin ustunde ayri saydam katman."""

    def __init__(self, sahne):
        super().__init__(sahne)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.s = sahne

    def paintEvent(self, _):
        if self.s.proje is not None and hasattr(self.s, "mvp"):
            self.s._isaretler(self)


class Sahne(QOpenGLWidget):
    secildi = Signal(str)            # '' = bosluk

    def __init__(self, ust=None):
        super().__init__(ust)
        self.setMinimumSize(420, 320)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.V = np.zeros((0, 3), np.float32)
        self.S = np.zeros(0, np.int32)
        self.ids, self.sira, self.proje = [], {}, None
        self.gorunum = "kati"         # kati | hesap | ikisi
        self.gizli = set()
        self.secim = set()
        self.hedef, self.uzak, self.yaw, self.pitch = np.zeros(3), 50000.0, -60.0, 22.0
        self.yaricap = 20000.0
        self._yeni = self._renk = False
        self._son = self._bas = None
        self._etiket = []
        self.yuk = self.sekil = None  # (P, renk) cizgileri: yuk oklari, sekil degistirmis model
        self.oran = None              # {cubuk: oran | None}: zorlanma renkleri
        self.yazi = []                # sol ustteki aciklama satirlari
        self.ust = _Ust(self)
        self.frameSwapped.connect(self.ust.update)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.ust.resize(self.size())

    # ---- veri
    def yukle(self, proje, ucgen):
        yeni_model = self.proje is None or self.proje.dizin != proje.dizin
        self.proje = proje
        self.V, self.Nn, self.S, self.ids = ucgen
        self.sira = {i: k for k, i in enumerate(self.ids)}
        # levha vb. hangi cubuga ait: montaj ana parcasi (gizleme icin)
        M = proje.model
        self.tur = np.array([M.cubuklar[i].tur if i in M.cubuklar else "levha" for i in self.ids])
        self.secim &= set(self.ids)
        self._yeni = True
        if yeni_model:
            self.sigdir()
        self.update()

    def tazele(self):
        self._yeni = True
        self.update()

    def katman(self, yuk, sekil, yazi):
        self.yuk, self.sekil, self.yazi = yuk, sekil, yazi
        self.tazele()

    def boya(self):
        self._renk = True
        self.update()

    def sec(self, ids, git=False, yer=None):
        self.secim = set(ids)
        if git:
            k = [self.sira[i] for i in ids if i in self.sira]
            v = self.V[np.isin(self.S, k)] if k else np.zeros((0, 3))
            if len(v):
                boy = float(np.linalg.norm(np.ptp(v, 0)))
                self.hedef = np.array(yer, float) if yer is not None else (v.min(0) + v.max(0)).astype(float) / 2
                self.uzak = min(max(boy * 1.6, 2500.0), 9000.0 if yer is not None else 1e9)
            elif yer is not None:
                self.hedef, self.uzak = np.array(yer, float), 4000.0
        self._renk = self._yeni = True
        self.update()

    def sigdir(self):
        v = self.V if len(self.V) else None
        if v is None:
            return
        a, b = v.min(0), v.max(0)
        self.hedef, self.yaricap = (a + b).astype(float) / 2, float(np.linalg.norm(b - a)) / 2 or 1000
        self.uzak = self.yaricap * 3.3                       # sonra kutu koselerine gore daralt
        k = np.array([[x, y, z] for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])], float)
        for _ in range(6):
            self.mvp = self.matris()
            e = self.ekran(k)
            o = max(np.abs(e[:, 0] / max(self.width(), 1) - 0.5).max(), np.abs(e[:, 1] / max(self.height(), 1) - 0.5).max()) / 0.47
            self.uzak *= o
        self.update()

    def bak(self, yaw, pitch):
        self.yaw, self.pitch = yaw, pitch
        self.sigdir()

    # ---- OpenGL
    def initializeGL(self):
        self.gl = self.context().extraFunctions()
        self.prog = QOpenGLShaderProgram(self)
        self.prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VS)
        self.prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FS)
        if not self.prog.link():
            raise RuntimeError(self.prog.log())
        self.kati_d, self.cizgi_d, self.yuk_d, self.sekil_d = (_Demet() for _ in range(4))
        self._yeni = True

    def renk(self, i, tur):
        if self.oran is None:
            return RENK[tur]
        o = self.oran.get(i)
        return BAKILMADI if o is None else next(r for s, r, _ in ORAN if o <= s)

    def _renkler(self):
        r = np.array([(*self.renk(i, t), 0.0 if t in self.gizli else 1.0) for i, t in zip(self.ids, self.tur)], np.float32).reshape(-1, 4)
        for i in self.secim:
            if i in self.sira:
                r[self.sira[i]] = (*SECILI, 1.0)
        return r[self.S]

    def _cizgiler(self):
        """Hesap modeli: cubuk eksenleri, rijit kollar, mesnet ve mafsal isaretleri (ucgen/cizgi olarak)."""
        M = self.proje.model
        P, C, self._etiket = [], [], []
        X = M.dugumler
        for c in M.cubuklar.values():
            if c.tur in self.gizli:
                continue
            renk = (*(SECILI if c.id in self.secim else self.renk(c.id, c.tur)), 1.0)
            for (_, i), (_, j) in zip(c.dugum, c.dugum[1:]):
                P += [X[i], X[j]]
                C += [renk, renk]
            if len(c.dugum) > 1:
                for k, u in ((0, 1), (-1, -2)):
                    if c.uc[k] == "mafsal":
                        a, b = X[c.dugum[k][1]], X[c.dugum[u][1]]
                        d = np.linalg.norm(b - a)
                        self._etiket.append((a + (b - a) / d * min(160.0, d * 0.2), "o"))
        for a, b in M.kollar:
            P += [X[a], X[b]]
            C += [(0.85, 0.25, 0.25, 1.0)] * 2
        for n, t in M.mesnetler.items():
            self._etiket.append((X[n], "A" if t == "ankastre" else "M"))
        return np.array(P, np.float32).reshape(-1, 3), np.array(C, np.float32).reshape(-1, 4)

    def matris(self):
        m, p = QMatrix4x4(), QMatrix4x4()
        y, q = math.radians(self.yaw), math.radians(self.pitch)
        self.yon = np.array([math.cos(q) * math.cos(y), math.cos(q) * math.sin(y), math.sin(q)])
        goz = self.hedef + self.yon * self.uzak
        yk = (0, 0, 1) if abs(self.pitch) < 89 else (-math.cos(y) * math.copysign(1, self.pitch), -math.sin(y) * math.copysign(1, self.pitch), 0)
        m.lookAt(QVector3D(*goz), QVector3D(*self.hedef), QVector3D(*yk))
        uzak = float(np.linalg.norm(goz - self.hedef)) + 3 * self.yaricap
        p.perspective(35.0, max(self.width(), 1) / max(self.height(), 1), max(self.uzak / 200, 20.0), uzak)
        self.goz = goz
        return p * m

    def paintGL(self):
        gl = self.gl
        gl.glClearColor(0.955, 0.962, 0.972, 1)
        gl.glClear(0x4100)
        self.mvp = self.matris()
        if self.proje is None:
            return
        if self._yeni or self._renk:
            if self._yeni:
                self.kati_d.yukle(self.prog, self.V, self.Nn, self._renkler())
                L, C = self._cizgiler()
                self.cizgi_d.yukle(self.prog, L, np.zeros_like(L), C)
                for dm, v in ((self.yuk_d, self.yuk), (self.sekil_d, self.sekil)):
                    v = v or (np.zeros((0, 3), np.float32), np.zeros((0, 4), np.float32))
                    dm.yukle(self.prog, v[0], np.zeros_like(v[0]), v[1])
            else:
                self.kati_d.yukle(self.prog, self.V, self.Nn, self._renkler())
            self._yeni = self._renk = False
        gl.glEnable(0x0B71)
        gl.glEnable(0x0BE2)
        gl.glBlendFunc(0x0302, 0x0303)
        self.prog.bind()
        self.prog.setUniformValue("mvp", self.mvp)
        i = self.yon + np.array([0.25, -0.15, 0.5])
        i /= np.linalg.norm(i)
        self.prog.setUniformValue("isik", QVector3D(*i))
        if self.gorunum != "hesap":
            self.prog.setUniformValue1f("golge", 1.0)
            self.prog.setUniformValue1f("saydam", 1.0 if self.gorunum == "kati" else 0.22)
            gl.glDepthMask(self.gorunum == "kati")
            self.kati_d.ciz(gl, GL_TRI)
            gl.glDepthMask(True)
        self.prog.setUniformValue1f("golge", 0.0)
        if self.gorunum != "kati":
            self.prog.setUniformValue1f("saydam", 0.25 if self.sekil else 1.0)
            gl.glDepthMask(not self.sekil)
            self.cizgi_d.ciz(gl, GL_LINES)
            gl.glDepthMask(True)
        self.prog.setUniformValue1f("saydam", 1.0)
        self.sekil_d.ciz(gl, GL_LINES)
        self.yuk_d.ciz(gl, GL_LINES)
        self.prog.release()
        gl.glDisable(0x0B71)

    def _isaretler(self, yuzey):
        q = QPainter(yuzey)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.yazi:
            q.setPen(QColor(40, 48, 60))
            for k, m in enumerate(self.yazi):
                q.drawText(14, 24 + 19 * k, m)
        if self.oran is not None and not self.sekil:
            q.setPen(Qt.PenStyle.NoPen)
            q.setBrush(QColor(255, 255, 255, 205))
            q.drawRoundedRect(6, self.height() - 126, 206, 112, 6, 6)
            for k, (r, m) in enumerate([(r, m) for _, r, m in ORAN] + [(BAKILMADI, "Kontrol edilmedi / levha")]):
                y = self.height() - 118 + 20 * k
                q.setPen(Qt.PenStyle.NoPen)
                q.setBrush(QColor.fromRgbF(*r))
                q.drawRect(14, y, 14, 14)
                q.setPen(QColor(40, 48, 60))
                q.drawText(36, y + 12, m)
        if self._etiket and self.gorunum != "kati":
            E = self.ekran(np.array([p for p, _ in self._etiket]))
            yakin = self.uzak < 14000
            for (x, y, w), (_, t) in zip(E, self._etiket):
                if w <= 0 or not (-20 < x < self.width() + 20 and -20 < y < self.height() + 20):
                    continue
                if t == "o":
                    if yakin:
                        q.setPen(QColor(40, 40, 40)); q.setBrush(QColor(255, 255, 255))
                        q.drawEllipse(QPointF(x, y), 3.5, 3.5)
                else:
                    q.setPen(QColor(20, 90, 60)); q.setBrush(QColor(60, 170, 110))
                    if t == "A":
                        q.drawRect(int(x) - 5, int(y), 10, 6)
                    else:
                        q.drawPolygon([QPointF(x, y), QPointF(x - 6, y + 9), QPointF(x + 6, y + 9)])
        q.end()

    def ekran(self, P):
        m = np.array(self.mvp.copyDataTo(), float).reshape(4, 4)
        h = np.c_[P, np.ones(len(P))] @ m.T
        w = np.where(np.abs(h[:, 3]) < 1e-9, 1e-9, h[:, 3])
        return np.c_[(h[:, 0] / w + 1) / 2 * self.width(), (1 - h[:, 1] / w) / 2 * self.height(), h[:, 3]]

    # ---- fare
    def mousePressEvent(self, e):
        self._son = self._bas = e.position()

    def mouseMoveEvent(self, e):
        if self._son is None:
            return
        d = e.position() - self._son
        self._son = e.position()
        b = e.buttons()
        if b & Qt.MouseButton.LeftButton and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.yaw -= d.x() * 0.35
            self.pitch = min(max(self.pitch + d.y() * 0.35, -89.9), 89.9)
        elif b:
            o = 2 * self.uzak * math.tan(math.radians(17.5)) / max(self.height(), 1)
            y = math.radians(self.yaw)
            sag = np.array([-math.sin(y), math.cos(y), 0.0])
            self.hedef = self.hedef - sag * d.x() * o + np.cross(self.yon, sag) * d.y() * o
        self.update()

    def mouseReleaseEvent(self, e):
        if self._bas is not None and (e.position() - self._bas).manhattanLength() < 4 and e.button() == Qt.MouseButton.LeftButton:
            self.secildi.emit(self.bul(e.position().x(), e.position().y()))
        self._son = self._bas = None

    def wheelEvent(self, e):
        k = 0.85 ** (e.angleDelta().y() / 120)
        # imlecin altina dogru yaklas
        o = 2 * self.uzak * math.tan(math.radians(17.5)) / max(self.height(), 1)
        y = math.radians(self.yaw)
        sag = np.array([-math.sin(y), math.cos(y), 0.0])
        x, z = e.position().x() - self.width() / 2, self.height() / 2 - e.position().y()
        self.hedef = self.hedef + (sag * x + np.cross(self.yon, sag) * z) * o * (1 - k)
        self.uzak = min(max(self.uzak * k, 300.0), self.yaricap * 12)
        self.update()

    def mouseDoubleClickEvent(self, e):
        i = self.bul(e.position().x(), e.position().y())
        if i:
            self.sec([i], True)

    def bul(self, x, y) -> str:
        if self.proje is None or not hasattr(self, "mvp"):
            return ""
        if self.gorunum != "kati":
            M, en, kim = self.proje.model, 9.0, ""
            cs = [c for c in M.cubuklar.values() if c.tur not in self.gizli and len(c.dugum) > 1]
            if not cs:
                return ""
            A, B = (self.ekran(np.array([M.dugumler[c.dugum[k][1]] for c in cs])) for k in (0, -1))
            on = (A[:, 2] > 0) & (B[:, 2] > 0)
            d = B[:, :2] - A[:, :2]
            t = np.clip(((np.array([x, y]) - A[:, :2]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
            u = np.linalg.norm(A[:, :2] + t[:, None] * d - [x, y], axis=1)
            u[~on] = 1e9
            k = int(np.argmin(u))
            return cs[k].id if u[k] < en else ""
        ters, ok = self.mvp.inverted()
        if not ok or not len(self.V):
            return ""
        nx, ny = 2 * x / self.width() - 1, 1 - 2 * y / self.height()
        q = ters.map(QVector4D(nx, ny, 0.5, 1.0))
        d = np.array([q.x(), q.y(), q.z()]) / q.w() - self.goz
        d /= np.linalg.norm(d)
        T = self.V.reshape(-1, 3, 3).astype(float)
        e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        p = np.cross(d, e2)
        det = (e1 * p).sum(1)
        with np.errstate(all="ignore"):
            f = 1 / det
            s = self.goz - T[:, 0]
            u = f * (s * p).sum(1)
            r = np.cross(s, e1)
            v = f * (r @ d)
            t = f * (e2 * r).sum(1)
            ok = (np.abs(det) > 1e-9) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1)
        g = np.isin(self.tur, list(self.gizli))[self.S[::3]] if self.gizli else np.zeros(len(T), bool)
        ok &= ~g
        if not ok.any():
            return ""
        t[~ok] = np.inf
        return self.ids[self.S[3 * int(np.argmin(t))]]
