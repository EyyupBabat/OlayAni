"""Edit Konsolu ortak küçük bileşenleri: SayiKutusu (okları temiz sayı kutusu), SecenekKarti (içeriğe göre yükselen, metni sarılan seçim kartı),
AiDugme (✦ simgeli küçük "otomatik üret" düğmesi)."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

from arayuz.ortak import tema as T


# ------------------------------------------------------------------ sayı kutusu
def sayi_qss(hata=False):
    """Sayı kutusu görünümü uygulama temasından gelir (okları dahil: tema._spin_oklari, QSpinBox + QDoubleSpinBox); burada yalnız sabit yükseklik,
    sol iç boşluk ve hata çerçevesi. Okların yerini/boyutunu tema belirler (tek kaynak)."""
    from arayuz.ortak.tema import _spin_oklari
    s = _spin_oklari() + (f"QDoubleSpinBox {{ border:1px solid {T.tok('hata')}; }}\n" if hata else "")
    return s + "QDoubleSpinBox { min-height:34px; max-height:34px; }\n"


class SayiKutusu(QDoubleSpinBox):
    """Okları net, yüksekliği sabit (34) sayı kutusu; tema değişince kendini yeniler; hata çerçevesi destekler."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hata = False
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)          # Minimum ilkesi asgari genişliği sizeHint'e çıkarırdı
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lineEdit().setTextMargins(10, 0, 0, 0)
        self._boya()
        T.temaDegisti.connect(self._boya)

    def _boya(self, *_):
        try:
            self.setStyleSheet(sayi_qss(self._hata))
        except RuntimeError:
            pass

    def minimumSizeHint(self):
        return QSize(84, 34)                   # dar panelde iki kutu yan yana sığsın (rakamlar zaten kısa)

    def sizeHint(self):
        return QSize(120, 34)

    def hata_ata(self, a):
        if bool(a) != self._hata:
            self._hata = bool(a)
            self._boya()


# ------------------------------------------------------------------ seçenek kartı
class SecenekKarti(QFrame):
    """Tek seçimli büyük kart: simge + kalın başlık + sarılan açıklama. Yüksekliği içeriğe göre kendisi ayarlar (metin asla kesilmez)."""
    tiklandi = Signal()

    def __init__(self, ad, aciklama, ikon_ad, parent=None):
        super().__init__(parent)
        self.setObjectName("SecenekKarti")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(ad)
        self.setToolTip(aciklama)
        self._secili = False
        self._ikon_ad = ikon_ad
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(10)
        self._ikon = QLabel()
        self._ikon.setFixedSize(20, 20)
        self._ikon.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._ikon.setAlignment(Qt.AlignCenter)
        h.addWidget(self._ikon, 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(2)
        self._baslik = QLabel(ad)
        self._baslik.setWordWrap(True)
        self._acik = QLabel(aciklama)
        self._acik.setWordWrap(True)
        for w in (self._baslik, self._acik):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
            v.addWidget(w)
        h.addLayout(v, 1)
        self._boya()
        T.temaDegisti.connect(self._boya)

    def secili_ata(self, a):
        a = bool(a)
        if a != self._secili:
            self._secili = a
            self._boya()

    def secili(self):
        return self._secili

    def _boya(self, *_):
        try:
            sec = self._secili
            self.setStyleSheet(
                f"QFrame#SecenekKarti {{ background:{T.rgba('vurgu', .12) if sec else T.tok('yuzey1')};"
                f" border:1px solid {T.tok('vurgu_metin') if sec else T.tok('ayrac')}; border-radius:{T.R_GIRIS}px; }}"
                f"QFrame#SecenekKarti:hover {{ background:{T.rgba('vurgu', .16) if sec else T.tok('yuzey3')}; }}"
                f"QFrame#SecenekKarti:focus {{ border:1px solid {T.tok('odak')}; }}")
            self._baslik.setStyleSheet(f"{T.tip_qss('govde_k')} color:{T.tok('vurgu_metin') if sec else T.tok('metin1')}; background:transparent; border:none;")
            self._acik.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")
            from arayuz.edit.edit_depo import ik_piksel
            self._ikon.setPixmap(ik_piksel(self._ikon_ad, 18, T.tok("vurgu_metin") if sec else T.tok("metin2")))
        except RuntimeError:
            pass

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        iç = max(40, w - 12 - 12 - 20 - 10)
        return 20 + max(20, self._baslik.heightForWidth(iç) + 2 + self._acik.heightForWidth(iç))

    def sizeHint(self):
        return QSize(200, self.heightForWidth(200))

    def minimumSizeHint(self):
        return QSize(60, self.heightForWidth(max(60, self.width() or 200)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        h = self.heightForWidth(self.width())
        if self.minimumHeight() != h:
            self.setMinimumHeight(h)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.tiklandi.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.tiklandi.emit()
        else:
            super().keyPressEvent(e)


# ------------------------------------------------------------------ yapay zekâ düğmesi
class AiDugme(QPushButton):
    """"+ Altyazı" gibi ekleme düğmelerinin yanında küçük ✦ düğmesi: o öğeyi otomatik üretir. Çalışırken dönen nokta yerine metni "…" yapar."""

    def __init__(self, ipucu, parent=None, boyut=36):
        super().__init__(parent)
        self.setProperty("tur", "hayalet")
        self.setFixedSize(boyut if boyut > 0 else 36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(ipucu)
        self.setAccessibleName(ipucu)
        self.setIconSize(QSize(18, 18))
        self._calisiyor = False
        self._boya()
        T.temaDegisti.connect(self._boya)

    def _boya(self, *_):
        try:
            from arayuz.edit.edit_depo import ik
            self.setIcon(ik("sparkles", 18, T.tok("vurgu_metin") if not self._calisiyor else T.tok("metin3")))
        except RuntimeError:
            pass

    def calisiyor_ata(self, a):
        self._calisiyor = bool(a)
        self.setEnabled(not a)
        self._boya()
