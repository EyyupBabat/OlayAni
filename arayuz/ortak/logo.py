"""Uygulama içi logo: chat balonu + sıçrama (paket/simge_uret.py ile aynı çizim; zemin kutusu yok, menünün üstünde silüet durur)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from arayuz.ortak import tema as T


def ciz(p: QPainter, r: QRectF, renk, oyuk):
    """r içine logoyu çizer. renk: balon; oyuk: sıçrama çizgisi (genelde arkadaki yüzey rengi)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(r.x(), r.y())
    p.scale(r.width() / 344, r.height() / 344)      # çizim alanı: x 84..428, y 88..432
    p.translate(-84, -88)
    b = QPainterPath()
    b.addRoundedRect(QRectF(92, 96, 328, 256), 76, 76)
    k = QPainterPath()
    k.moveTo(159, 330); k.lineTo(159, 412); k.quadTo(162, 428, 176, 420); k.lineTo(262, 344); k.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(QColor(renk)); p.drawPath(b.united(k))
    s = QPainterPath()
    s.moveTo(150, 278); s.lineTo(206, 278); s.lineTo(256, 160); s.lineTo(306, 278); s.lineTo(362, 278)
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(oyuk), 40, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPath(s)
    p.restore()


class Logo(QWidget):
    def __init__(self, boyut=26, zemin="yuzey1", parent=None):
        super().__init__(parent)
        self.setFixedSize(boyut, boyut); self._zemin = zemin
        T.temaDegisti.connect(self.update)

    def paintEvent(self, _e):
        p = QPainter(self); ciz(p, QRectF(self.rect()), T.tok("kanal"), T.tok(self._zemin)); p.end()
