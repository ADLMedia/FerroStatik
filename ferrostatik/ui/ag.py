"""Levha agi penceresi: secilen birlesimi sonlu elemanla cozer, gerilmeyi renkle gosterir."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .. import ag
from ..rapor import yaz

_R = ((0.0, (59, 111, 182)), (0.5, (74, 170, 120)), (0.8, (240, 205, 70)), (1.0, (214, 60, 48)))


def renk(v):
    v = min(max(float(v), 0.0), 1.0)
    for (a, p), (b, q) in zip(_R, _R[1:]):
        if v <= b:
            t = (v - a) / (b - a)
            return QColor(*(int(x + (y - x) * t) for x, y in zip(p, q)))
    return QColor(*_R[-1][1])


class Cizim(QWidget):
    def __init__(self):
        super().__init__()
        self.r, self._pix = None, None
        self.setMinimumSize(520, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def kur(self, r):
        self.r, self._pix = r, None
        self.update()

    def resizeEvent(self, _):
        self._pix = None

    def paintEvent(self, _):
        if self._pix is None:
            o = self.devicePixelRatioF()
            self._pix = QPixmap(int(self.width() * o), int(self.height() * o))
            self._pix.setDevicePixelRatio(o)
            self._pix.fill(QColor("#f7f9fc"))
            if self.r:
                p = QPainter(self._pix)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                self._ciz(p)
                p.end()
        QPainter(self).drawPixmap(0, 0, self._pix)

    def _ciz(self, p):
        L = self.r.parcalar
        en, boy = self.width() / len(L), self.height() - 58
        for k, q in enumerate(L):
            P = q.X[np.unique(q.tri)]
            a, b = P.min(0), P.max(0)
            o = min((en - 30) / max(b[0] - a[0], 1), (boy - 30) / max(b[1] - a[1], 1))
            m = (a + b) / 2
            don = lambda v: QPointF(k * en + en / 2 + (v[0] - m[0]) * o, 26 + boy / 2 - (v[1] - m[1]) * o)
            for t, s, e in zip(q.tri, q.s, q.ep):
                c = renk(s) if e < 0.002 else QColor(150, 30, 90) if e < 0.05 else QColor(60, 10, 50)
                p.setPen(QPen(c.darker(112), 0.4))
                p.setBrush(c)
                p.drawPolygon(QPolygonF([don(q.X[i]) for i in t]))
            p.setPen(QPen(QColor("#20262e"), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for x, y, d in q.nokta:
                p.drawEllipse(don((x, y)), d / 2 * o, d / 2 * o)
            p.drawText(QRectF(k * en, 4, en, 20), Qt.AlignmentFlag.AlignCenter, f"{q.ad}: en büyük plastik uzama %{yaz(float(q.ep.max()) * 100)}")
        x, y = 16, self.height() - 26
        for i in range(120):
            p.fillRect(QRectF(x + i, y, 1.2, 10), renk(i / 119))
        for i, c in ((130, QColor(150, 30, 90)), (330, QColor(60, 10, 50))):
            p.fillRect(QRectF(x + i, y, 14, 10), c)
        p.drawText(QPointF(x, y - 4), "0 – 1: gerilme / akma")
        p.drawText(QPointF(x + 150, y + 10), "akmış (uzama %0,2–5)")
        p.drawText(QPointF(x + 350, y + 10), "%5'ten çok")


class AgPencere(QDialog):
    """calis(f, bitti, mesaj): ana pencerenin arka plan isleticisi. L: [(ad, ag girdisi)]."""

    def __init__(self, ust, baslik, L, calis):
        super().__init__(ust)
        self.setWindowTitle("Levha ağı – " + baslik)
        self.L, self.calis, self.bellek = L, calis, {}
        self.sec = QComboBox()
        for ad, _ in L:
            self.sec.addItem(ad)
        self.dugme = QPushButton("Çöz")
        self.dugme.clicked.connect(self.coz)
        self.sec.currentIndexChanged.connect(self.goster)
        self.metin, self.cizim = QLabel(), Cizim()
        self.metin.setWordWrap(True)
        self.metin.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        u = QHBoxLayout()
        u.addWidget(self.sec, 1)
        u.addWidget(self.dugme)
        g = QVBoxLayout(self)
        g.addLayout(u)
        g.addWidget(self.metin)
        g.addWidget(self.cizim, 1)
        self.resize(820, 640)
        self.goster()

    def coz(self):
        k = self.sec.currentIndex()
        a = self.L[k][1]
        self.dugme.setEnabled(False)
        self.metin.setText("Çözülüyor… İki ayrı sıklıkta ağ kurulur, yarım dakikayı bulabilir.")

        def f():
            try:
                return ag.coz(a)
            except Exception as x:
                return x

        def bitti(r):
            self.bellek[k] = r
            self.goster()
        self.calis(f, bitti, "Levha ağı çözülüyor…")

    def goster(self, *_):
        r = self.bellek.get(self.sec.currentIndex())
        self.dugme.setEnabled(r is None)
        self.cizim.kur(None if isinstance(r, Exception) else r)
        if r is None:
            self.metin.setText("Levhalar sonlu elemanla çözülür ve formül sonucuyla karşılaştırılır.")
        elif isinstance(r, Exception):
            self.metin.setText(f"Çözülemedi: {r}")
        else:
            az = r.neden.endswith("laşmadı")
            fark = abs(r.oran - r.kaba) / max(r.oran, 1e-9)
            self.metin.setText(f"<b>Ağ: {'en çok ' if az else ''}{yaz(r.oran)}</b> ({r.neden}) &nbsp; <b>Formül: {yaz(r.formul)}</b> &nbsp; {r.yuk}<br>"
                               f"{r.dugum} düğüm; seyrek ağda {yaz(r.kaba)}" + (" – ağ sıklığına duyarlı, dikkatli değerlendirin." if fark > 0.15 else ".")
                               + (f"<br>Yükün tamamı taşınmadı; renkler sınıra varıldığı anı, yükün yaklaşık %{100 / r.oran:.0f} kadarını gösterir." if r.oran > 1 else "<br>Renkler yükün tamamını gösterir.")
                               + "<br>Yalnız levha ve cıvata/ankraj çekmesi; kaynak, kesme ve kolon gövdesi formül tablosundadır." + "".join(f"<br>{n}" for n in r.notlar))
