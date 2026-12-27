"""Yorum ekleme için ortak bileşenler (docs/tasarim.md v5.3/v5.4).

YonSecici(parent)      3x3 ok ızgarası. değer: None (orta = "yerinde belirsin") ya da yorum_anim.YONLER'den biri
                       (sag, sol, ust, alt, sag_ust, sol_ust, sag_alt, sol_alt = kutunun NEREDEN geldiği).
                       Sinyal degisti(object). yon_ata(v), yon(). Her kare 44x44, klavyeyle (Tab/Boşluk) seçilir.
AnimKarti(tur, ad, ikon) 148x72 seçilebilir kart; üstünde fare/odak varken küçük döngü animasyonu çalar
                       (yorum_anim.konum ile aynı hesap). Sinyal secildi(str tur).
Renkler yalnız f2_tok.tok(); tema değişince yeniden boyanır."""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QGridLayout, QPushButton, QSizePolicy, QWidget

from . import f2_tok as K
from .ikon import piksel

# ızgara düzeni: (satır, sütun) -> (yön, ikon, ipucu)
IZGARA = [
    ((0, 0), "sol_ust", "arrow-up-left", "Sol üstten gelsin"), ((0, 1), "ust", "arrow-up", "Yukarıdan gelsin"), ((0, 2), "sag_ust", "arrow-up-right", "Sağ üstten gelsin"),
    ((1, 0), "sol", "arrow-left", "Soldan gelsin"), ((1, 1), None, "circle", "Yerinde belirsin"), ((1, 2), "sag", "arrow-right", "Sağdan gelsin"),
    ((2, 0), "sol_alt", "arrow-down-left", "Sol alttan gelsin"), ((2, 1), "alt", "arrow-down", "Aşağıdan gelsin"), ((2, 2), "sag_alt", "arrow-down-right", "Sağ alttan gelsin"),
]
TERS = {"sag": "sol", "sol": "sag", "ust": "alt", "alt": "ust", "sag_ust": "sol_alt", "sol_alt": "sag_ust", "sol_ust": "sag_alt", "sag_alt": "sol_ust"}


class _Kare(QPushButton):
    def __init__(self, yon, ikon_ad, ipucu, parent=None):
        super().__init__(parent)
        self.yon, self._ikon_ad = yon, ikon_ad
        self.setCheckable(True)
        self.setFixedSize(44, 44)
        self.setToolTip(ipucu)
        self.setAccessibleName(ipucu)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        sec = self.isChecked()
        if sec:
            p.setBrush(K.renk("vurgu"))
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(K.renk("yuzey2") if self.underMouse() else K.renk("yuzey1"))
            p.setPen(QPen(K.renk("ayrac"), 1))
        p.drawRoundedRect(r, 8, 8)
        renk = K.tok("vurgu_ustu") if sec else (K.tok("metin2") if self.isEnabled() else K.tok("metin3"))
        boyut = 8 if self.yon is None else 18
        pm = piksel(self._ikon_ad, boyut, renk if self.yon is not None else (K.tok("vurgu_ustu") if sec else K.tok("metin3")))
        if self.yon is None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(renk) if sec else K.renk("metin3"))
            p.drawEllipse(QPointF(r.center()), 4.5, 4.5)
        else:
            p.drawPixmap(int(r.center().x() - boyut / 2), int(r.center().y() - boyut / 2), pm)
        if self.hasFocus() and self.property("_klavye"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(K.renk("odak"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 9, 9)

    def focusInEvent(self, e):
        self.setProperty("_klavye", e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason))
        super().focusInEvent(e)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class YonSecici(QWidget):
    degisti = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(4)
        self._grup = QButtonGroup(self)
        self._grup.setExclusive(True)
        self._kareler = {}
        for (s, c), yon, ik, ip in IZGARA:
            b = _Kare(yon, ik, ip)
            self._grup.addButton(b)
            g.addWidget(b, s, c)
            self._kareler[yon] = b
            b.clicked.connect(lambda _=False, y=yon: self.degisti.emit(y))
        self._kareler[None].setChecked(True)
        self.setFixedSize(44 * 3 + 8, 44 * 3 + 8)
        K.tema_izle(self, self.update)
        K.tema_izle(self, lambda: [k.update() for k in self._kareler.values()])

    def yon(self):
        for y, b in self._kareler.items():
            if b.isChecked():
                return y
        return None

    def yon_ata(self, yon):
        b = self._kareler.get(yon) or self._kareler[None]
        b.setChecked(True)

    def etkin_ata(self, acik: bool, neden: str = ""):
        for b in self._kareler.values():
            b.setEnabled(acik)
        self.setToolTip("" if acik else neden)


# ---------------------------------------------------------------- AnimKarti
class AnimKarti(QAbstractButton):
    """tur: yorum_anim.GIRIS_TURLERI'ndan biri. Seçili = vurgu 2 px çerçeve; hover/odakta küçük döngü animasyonu."""
    secildi = Signal(str)
    DONGU = 1.8

    def __init__(self, tur, ad, ikon_ad, yon="sag", parent=None):
        super().__init__(parent)
        self.tur, self.ad, self._ikon = tur, ad, ikon_ad
        self.yon = yon
        self.setCheckable(True)
        self.setMinimumSize(118, 72)
        self.setMaximumHeight(72)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(ad)
        self._t0 = time.monotonic()
        self._zaman = QTimer(self)
        self._zaman.setInterval(33)
        self._zaman.timeout.connect(self.update)
        self._oge = None
        self.clicked.connect(lambda: self.secildi.emit(self.tur))
        K.tema_izle(self, self.update)

    def yon_ata(self, yon):
        self.yon = yon or "sag"
        self._oge = None

    def _ogeyi_kur(self):
        from olayani.medya import yorum_anim as ya
        g = {"tur": self.tur, "sure": ya.VARSAYILAN_SURE.get(self.tur, 0.3) or 0.3}
        if self.tur in ("kayarak", "ekran_disindan"):
            g["yon"] = self.yon if self.yon in ya.YONLER else "sag"
        if self.tur == "yigin":
            g["sure"] = 0.4
        self._oge = ya.normallestir({"x": 540, "y": 960, "w": 760, "h": 160, "gecikme": 0.15, "giris": g, "kalis": 1.0,
                                     "cikis": {"tur": "solarak", "sure": 0.3}})

    def sizeHint(self):
        return QSize(148, 72)

    def enterEvent(self, e):
        self._t0 = time.monotonic()
        self._zaman.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        if not self.hasFocus():
            self._zaman.stop()
        self.update()
        super().leaveEvent(e)

    def focusInEvent(self, e):
        self._zaman.start()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        if not self.underMouse():
            self._zaman.stop()
        super().focusOutEvent(e)

    def hideEvent(self, e):
        self._zaman.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        sec = self.isChecked()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(K.renk("yuzey2") if self.underMouse() else K.renk("yuzey1"))
        p.setPen(QPen(K.renk("vurgu") if sec else K.renk("ayrac"), 2 if sec else 1))
        p.drawRoundedRect(r, 8, 8)
        # sol: ikon + ad
        p.drawPixmap(12, 12, piksel(self._ikon, 20, K.tok("vurgu_metin") if sec else K.tok("metin2")))
        f = QFont(self.font()); f.setPixelSize(13); f.setWeight(QFont.Weight(500))
        p.setFont(f)
        p.setPen(K.renk("metin1"))
        p.drawText(QRectF(10, 36, self.width() - 56, 32), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, self.ad)
        # sağ: mini 9:16 sahne
        sahne = QRectF(self.width() - 42, 10, 29.25, 52)
        p.setPen(QPen(K.renk("ayrac"), 1))
        p.setBrush(K.renk("zemin"))
        p.drawRoundedRect(sahne, 4, 4)
        if self._oge is None:
            self._ogeyi_kur()
        from olayani.medya import yorum_anim as ya
        if self._zaman.isActive():
            tau = (time.monotonic() - self._t0) % self.DONGU
        else:
            tau = 0.9
        x, y, a, ol, _ = ya.konum(self._oge, tau)
        s = sahne.height() / ya.TUVAL[1]
        p.save()
        p.setClipRect(sahne.adjusted(1, 1, -1, -1))
        kw, kh = self._oge["w"] * s * ol, self._oge["h"] * s * ol
        p.setOpacity(max(0.0, min(1.0, a)))
        p.setPen(Qt.NoPen)
        p.setBrush(K.renk("vurgu"))
        p.drawRoundedRect(QRectF(sahne.x() + x * s - kw / 2, sahne.y() + y * s - kh / 2, kw, kh), 2, 2)
        p.restore()
        if self.hasFocus() and self.focusPolicy() != Qt.NoFocus and not self.underMouse():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(K.renk("odak"), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, -0, -0), 9, 9)
