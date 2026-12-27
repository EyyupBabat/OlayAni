"""Yorum Stüdyosu / Kapak / Yükle için ortak v5.1 parçalar (docs/tasarim.md v5.1, v5.4).

AdimNoktalari(simdi=1)    Edit -> Kapak -> Yükle: 3 nokta + ad. Biten = vurgu dolgu + tik, şimdiki = vurgu halka, bekleyen = ayraç.
AdimBasligi(baslik, simdi) Ekran başlığı (baslik 20/600) + sağda AdimNoktalari + altta 1 px ayraç. `.alt_yazi` = durum yazısı.
SekmeSeridi(adlar)         Alt çizgili metin sekmeleri (Edit sağ panelindeki dil). secildi(int), sec(i), .d (düğmeler).
tema_ikon(dugme, ad, belirtec, boyut)  setIcon ile konan ikon tema değişince yenilenir.
Renkler yalnız tema.tok(); paintEvent'te okunur, temaDegisti'de update()."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from . import tema as T
from .f2_tok import tema_izle
from .ikon import ikon, piksel

ADIMLAR = ("Edit", "Kapak", "Yükle")


def tema_ikon(dugme, ad, belirtec="metin1", boyut=18):
    """Düğmeye ikon koyar; tema değişince aynı ikon yeni renkle yeniden konur."""
    def koy():
        dugme.setIcon(ikon(ad, boyut, T.tok(belirtec)))
    dugme.setIconSize(QSize(boyut, boyut))
    koy()
    tema_izle(dugme, koy)
    return dugme


class AdimNoktalari(QWidget):
    """3 noktalı adım göstergesi. simdi: 0 Edit, 1 Kapak, 2 Yükle (öncekiler tamam sayılır)."""

    def __init__(self, simdi=1, adlar=ADIMLAR, parent=None):
        super().__init__(parent)
        self._adlar = tuple(adlar)
        self._simdi = simdi
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFixedHeight(44)
        self._yaz_erisim()
        tema_izle(self, self.update)

    def ata(self, simdi):
        self._simdi = simdi
        self._yaz_erisim()
        self.updateGeometry()
        self.update()

    def simdi(self):
        return self._simdi

    def _yaz_erisim(self):
        self.setAccessibleName(f"Adım {self._simdi + 1} / {len(self._adlar)}: {self._adlar[self._simdi]}")
        self.setToolTip(" › ".join(self._adlar))

    def _font(self, simdi):
        return T.font(13, 500 if simdi else 400)

    def sizeHint(self):
        w = 0
        for i, a in enumerate(self._adlar):
            w += 16 + 8 + QFontMetricsF(self._font(i == self._simdi)).horizontalAdvance(a)
            if i < len(self._adlar) - 1:
                w += 8 + 24 + 8
        return QSize(int(w) + 4, 44)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        orta = self.height() / 2
        x = 2.0
        vurgu, ayrac = QColor(T.tok("vurgu")), QColor(T.tok("ayrac_guclu"))
        for i, a in enumerate(self._adlar):
            bitti, simdi = i < self._simdi, i == self._simdi
            c = QPointF(x + 8, orta)
            if bitti:
                p.setPen(Qt.NoPen); p.setBrush(vurgu)
                p.drawEllipse(c, 8, 8)
                p.drawPixmap(int(c.x() - 5), int(c.y() - 5), piksel("check", 10, T.tok("vurgu_ustu")))
            elif simdi:
                p.setBrush(Qt.NoBrush); p.setPen(QPen(vurgu, 2))
                p.drawEllipse(c, 7, 7)
                p.setPen(Qt.NoPen); p.setBrush(vurgu)
                p.drawEllipse(c, 3.5, 3.5)
            else:
                p.setBrush(Qt.NoBrush); p.setPen(QPen(ayrac, 1.5))
                p.drawEllipse(c, 7, 7)
            f = self._font(simdi)
            p.setFont(f)
            p.setPen(QColor(T.tok("metin1" if simdi else "metin2" if bitti else "metin3")))
            gw = QFontMetricsF(f).horizontalAdvance(a)
            p.drawText(QRectF(x + 24, 0, gw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, a)
            x += 24 + gw
            if i < len(self._adlar) - 1:
                x += 8
                p.setPen(QPen(vurgu if bitti else ayrac, 1.5))
                p.drawLine(QPointF(x, orta), QPointF(x + 24, orta))
                x += 24 + 8


class KisaEtiket(QLabel):
    """Tek satır; sığmayınca sondan "…" ile kısalır (tam metin ipucunda). En küçük genişliği 0 olduğundan pencereyi asla genişletmez."""

    def __init__(self, metin="", parent=None):
        super().__init__("", parent)
        self._tam = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self.setText(metin)

    def setText(self, m):
        self._tam = str(m or "")
        super().setText(self._tam)
        self.setToolTip(self._tam)
        self.update()

    def text(self):
        return self._tam

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect(), int(self.alignment() | Qt.AlignVCenter) if self.alignment() else int(Qt.AlignLeft | Qt.AlignVCenter),
                   p.fontMetrics().elidedText(self._tam, Qt.ElideRight, max(0, self.width())))


class AdimBasligi(QFrame):
    """[baslik 20/600 · durum yazısı]  ........  [● Edit — ● Kapak — ○ Yükle]  + altında 1 px ayraç."""

    def __init__(self, baslik, simdi=1, parent=None, noktalar=True):
        super().__init__(parent)
        self.setObjectName("AdimBasligi")
        self.setFixedHeight(56)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)
        self.baslik = QLabel(baslik)
        self.alt_yazi = KisaEtiket("")
        h.addWidget(self.baslik)
        h.addWidget(self.alt_yazi, 1)
        self.noktalar = AdimNoktalari(simdi)
        self.noktalar.setVisible(noktalar)
        h.addWidget(self.noktalar)
        self._boya()
        tema_izle(self, self._boya)

    def alt_yazi_ata(self, m):
        self.alt_yazi.setText(m)

    def _boya(self):
        self.setStyleSheet(f"QFrame#AdimBasligi {{ background:transparent; border:none; border-bottom:1px solid {T.tok('ayrac')}; }}")
        self.baslik.setStyleSheet(f"{T.tip_qss('baslik')} color:{T.tok('metin1')}; background:transparent; border:none;")
        self.alt_yazi.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")


class SekmeSeridi(QWidget):
    """Alt çizgili metin sekmeleri (seçili = metin1 + vurgu 2 px çizgi). secildi(int)."""
    secildi = Signal(int)

    def __init__(self, adlar, parent=None, yukseklik=40, esit=False):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.d = []
        self._yuk = yukseklik
        g = QButtonGroup(self)
        g.setExclusive(True)
        for i, a in enumerate(adlar):
            b = QPushButton(a)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setFixedHeight(yukseklik)
            g.addButton(b)
            b.clicked.connect(lambda _=False, i=i: self.sec(i))
            h.addWidget(b, 1 if esit else 0)
            self.d.append(b)
        if not esit:
            h.addStretch(1)
        self._boya()
        tema_izle(self, self._boya)

    def _boya(self):
        qss = (f"QPushButton {{ background:transparent; border:none; border-bottom:2px solid transparent; border-radius:0; padding:0 16px; "
               f"min-height:{self._yuk - 2}px; max-height:{self._yuk - 2}px; {T.tip_qss('govde_vurgu')} color:{T.tok('metin2')}; }}"
               f"QPushButton:hover {{ color:{T.tok('metin1')}; background:transparent; }}"
               f"QPushButton:focus {{ color:{T.tok('metin1')}; }}"
               f"QPushButton:checked {{ color:{T.tok('metin1')}; border-bottom:2px solid {T.tok('vurgu')}; }}"
               f"QPushButton:checked:focus {{ border-bottom:2px solid {T.tok('vurgu')}; }}")
        for b in self.d:
            b.setStyleSheet(qss)
            b.setMinimumWidth(b.sizeHint().width())

    def sec(self, i, yay=True):
        for k, b in enumerate(self.d):
            b.setChecked(k == i)
        if yay:
            self.secildi.emit(i)

    def secili(self):
        for k, b in enumerate(self.d):
            if b.isChecked():
                return k
        return -1
