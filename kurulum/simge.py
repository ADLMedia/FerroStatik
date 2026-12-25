"""Program simgesini uretir (portal cerceve + yuk oku)."""
import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF

app = QGuiApplication([])
png = []
for n in (16, 24, 32, 48, 64, 256):
    g = QImage(n, n, QImage.Format.Format_ARGB32)
    g.fill(0)
    p = QPainter(g)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(n / 64, n / 64)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(20, 38, 66))
    p.drawRoundedRect(0, 0, 64, 64, 13, 13)
    p.setPen(QPen(QColor(255, 255, 255), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
    p.drawPolyline(QPolygonF([QPointF(15, 53), QPointF(15, 33), QPointF(49, 33), QPointF(49, 53)]))
    p.setPen(QPen(QColor(255, 160, 40), 5))
    p.drawLine(32, 9, 32, 18)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 160, 40))
    p.drawPolygon(QPolygonF([QPointF(24, 17), QPointF(40, 17), QPointF(32, 28)]))
    p.end()
    b = QBuffer()
    b.open(QBuffer.OpenModeFlag.WriteOnly)
    g.save(b, "PNG")
    png.append((n, bytes(b.data())))
o, bas = 6 + 16 * len(png), b""
for n, d in png:
    bas += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(d), o)
    o += len(d)
Path(__file__).with_name("ferrostatik.ico").write_bytes(struct.pack("<HHH", 0, 1, len(png)) + bas + b"".join(d for _, d in png))
