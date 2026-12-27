"""TemaAnahtari: Sistem / Koyu / Açık 3'lü segment (v5.1). Ana menüde en altta; Edit ve diğer pencereler aynı bileşeni kullanabilir.
Dar (ikon rayı) modda tek düğme: tıklayınca sırayla Sistem -> Koyu -> Açık. Seçimi tema.mod_ata() uygular ve kaydeder."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from . import tema as T
from .ikon import piksel

_SECENEKLER = (("sistem", "Sistem", "monitor"), ("koyu", "Koyu", "moon"), ("acik", "Açık", "sun"))


class TemaAnahtari(QWidget):
    """TemaAnahtari(dar=False). secildi(mod) sinyali; tema.mod() ile kendiliğinden eşleşir (başka yerden değişirse de güncellenir)."""
    secildi = Signal(str)

    def __init__(self, dar=False, parent=None):
        super().__init__(parent)
        self._dar = bool(dar); self._ust = -1; self._basili = -1
        self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus); self.setMouseTracking(True)
        self.setAccessibleName("Görünüm"); self._sec = 0
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        T.temaDegisti.connect(self._esle); self._esle()

    def dar_ata(self, d):
        self._dar = bool(d); self._esle(); self.update()

    def _esle(self, *_):
        self._sec = next((i for i, o in enumerate(_SECENEKLER) if o[0] == T.mod()), 0)
        self.setFixedHeight(44)
        kisa = _SECENEKLER[self._sec][1]
        self.setToolTip(f"Görünüm: {kisa}" + (f" (şu an {'koyu' if T.etkin() == 'koyu' else 'açık'})" if T.mod() == "sistem" else ""))
        self.update()

    def _parca(self, x):
        if self._dar: return 0
        return max(0, min(2, int(x * 3 / max(1, self.width()))))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self._basili = self._parca(e.position().x()); self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._basili >= 0:
            i = self._parca(e.position().x()); self._basili = -1
            if self.rect().contains(e.position().toPoint()):
                self._sec_yay((self._sec + 1) % 3 if self._dar else i)
            self.update()

    def mouseMoveEvent(self, e):
        i = self._parca(e.position().x())
        if i != self._ust: self._ust = i; self.update()

    def leaveEvent(self, e): self._ust = -1; self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Up): self._sec_yay((self._sec - 1) % 3)
        elif e.key() in (Qt.Key_Right, Qt.Key_Down): self._sec_yay((self._sec + 1) % 3)
        elif e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and self._dar: self._sec_yay((self._sec + 1) % 3)
        else: super().keyPressEvent(e)

    def _sec_yay(self, i):
        m = _SECENEKLER[i][0]
        T.mod_ata_gec(m); self._esle(); self.update(); self.secildi.emit(m)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        k = T.tok
        r = QRectF(self.rect()).adjusted(1, 4, -1, -4)            # görünen 36, tıklanan 44
        p.setPen(QPen(QColor(k("ayrac")), 1)); p.setBrush(QColor(k("yuzey1"))); p.drawRoundedRect(r, T.R_DUGME, T.R_DUGME)
        if self._dar:
            ad = _SECENEKLER[self._sec][2]
            p.drawPixmap(int(r.center().x() - 10), int(r.center().y() - 10), piksel(ad, 20, k("vurgu_metin")))
        else:
            w = r.width() / 3
            for i, (m, ad, ik) in enumerate(_SECENEKLER):
                kutu = QRectF(r.x() + i * w + 2, r.y() + 2, w - 4, r.height() - 4)
                sec = i == self._sec
                if sec:
                    p.setPen(Qt.NoPen); p.setBrush(QColor(k("yuzey3"))); p.drawRoundedRect(kutu, T.R_KUCUK, T.R_KUCUK)
                elif i == self._ust:
                    p.setPen(Qt.NoPen); c = QColor(k("yuzey2")); p.setBrush(c); p.drawRoundedRect(kutu, T.R_KUCUK, T.R_KUCUK)
                renk = k("vurgu_metin") if sec else k("metin2")
                f = T.font(12, 500 if sec else 400); p.setFont(f)
                gen = p.fontMetrics().horizontalAdvance(ad); toplam = 16 + 4 + gen
                x = kutu.center().x() - toplam / 2
                p.drawPixmap(int(x), int(kutu.center().y() - 8), piksel(ik, 16, renk))
                p.setPen(QColor(k("metin1") if sec else k("metin2")))
                p.drawText(QRectF(x + 20, kutu.y(), gen + 4, kutu.height()), Qt.AlignVCenter | Qt.AlignLeft, ad)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(k("odak")), 2)); p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), T.R_DUGME + 1, T.R_DUGME + 1)
