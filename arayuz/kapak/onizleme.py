"""Kapak önizlemesi (Qt): kutu_yerlesim (saf hesap, olayani.medya.kapak) ile 9:16 kare; son JPG kutudan_kapak ile ffmpeg'de üretilir."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import tema_izle
from olayani.medya import kapak as K

EN, BOY = 1080, 1920


def _bulanik(img: QImage, w: int, h: int) -> QImage:
    """kutudan_kapak'taki arka planın hafif karşılığı: kırp-doldur, küçültüp büyüt (bulanık), %15 karart."""
    kucuk = img.scaled(w // 10, h // 10, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    sx, sy = max(0, (kucuk.width() - w // 10) // 2), max(0, (kucuk.height() - h // 10) // 2)
    kucuk = kucuk.copy(sx, sy, w // 10, h // 10).scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p = QPainter(kucuk)
    p.fillRect(kucuk.rect(), QColor(0, 0, 0, 40))
    p.end()
    return kucuk


def kutu_kapak_goruntusu(img: QImage, kutu, arka="ayni_an_bulanik", img2: QImage | None = None, genislik=540) -> QImage:
    """kutu: (x, y, w, h) img piksel. -> 9:16 QImage (genislik x genislik*16/9)."""
    gw, gh = genislik, int(round(genislik * BOY / EN))
    k = genislik / EN
    out = QImage(gw, gh, QImage.Format_RGB32)
    out.fill(QColor("#000"))
    x, y, w, h = [int(round(v)) for v in kutu]
    x, y = max(0, x), max(0, y)
    w, h = max(2, min(img.width() - x, w)), max(2, min(img.height() - y, h))
    dolu, fw, fh = K.kutu_yerlesim({"w": w, "h": h})
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    if not dolu and arka != "siyah":
        kaynak = img2 if (arka == "ilgili_an_bulanik" and img2 is not None) else img
        p.drawImage(0, 0, _bulanik(kaynak, gw, gh))
    fg = img.copy(x, y, w, h).scaled(int(fw * k), int(fh * k), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p.drawImage((gw - fg.width()) // 2, (gh - fg.height()) // 2, fg)
    p.end()
    return out


def dosya_kapak_goruntusu(img: QImage, mod="doldur", genislik=540) -> QImage:
    """Dosyadan seçilen görsel. mod: 'doldur' (ortala + bulanık dolgu) | 'oldugu_gibi' (sığdır, siyah boşluk)."""
    gw, gh = genislik, int(round(genislik * BOY / EN))
    out = QImage(gw, gh, QImage.Format_RGB32)
    out.fill(QColor("#000"))
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    oran = img.width() / max(1, img.height())
    if abs(oran - EN / BOY) / (EN / BOY) < 0.01:
        p.drawImage(out.rect(), img)
    else:
        if mod == "doldur":
            p.drawImage(0, 0, _bulanik(img, gw, gh))
        fg = img.scaled(gw, gh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawImage((gw - fg.width()) // 2, (gh - fg.height()) // 2, fg)
    p.end()
    return out


class KapakOnizleme(QWidget):
    """Sağdaki büyük 9:16 önizleme (yüksekliğe sığar)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pm: QPixmap | None = None
        self._yazi = "Henüz kapak seçilmedi"
        self.setMinimumWidth(150)
        self.setAccessibleName("Kapak önizlemesi")
        tema_izle(self, self.update)

    def goruntu_ata(self, im: QImage | None, yazi=None):
        self._pm = QPixmap.fromImage(im) if im is not None and not im.isNull() else None
        if yazi is not None:
            self._yazi = yazi
        self.update()

    def hasHeightForWidth(self):
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        m = 6
        h = self.height() - 2 * m - 16
        w = h * EN / BOY
        if w > self.width() - 2 * m:
            w = self.width() - 2 * m
            h = w * BOY / EN
        r = QRectF((self.width() - w) / 2, m + (self.height() - 16 - 2 * m - h) / 2, w, h)
        p.setPen(QPen(QColor(T.tok('ayrac')), 1))
        p.setBrush(QColor(T.tok('yuzey2')))
        p.drawRoundedRect(r, 12, 12)
        if self._pm is not None:
            p.save()
            from PySide6.QtGui import QPainterPath
            yol = QPainterPath(); yol.addRoundedRect(r, 12, 12)
            p.setClipPath(yol)
            p.drawPixmap(r, self._pm, QRectF(self._pm.rect()))
            p.restore()
            p.setPen(QPen(QColor(T.tok('ayrac')), 1)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 12, 12)
        else:
            p.setFont(T.font(13, 400))
            p.setFont(p.font()); p.setPen(QColor(T.tok('metin2')))
            p.drawText(r.adjusted(14, 0, -14, 0), Qt.AlignCenter | Qt.TextWordWrap, self._yazi)
        p.setFont(T.font(12, 500)); p.setPen(QColor(T.tok('metin3')))
        p.drawText(QRectF(0, r.bottom() + 2, self.width(), 14), Qt.AlignCenter, "1080 × 1920")
