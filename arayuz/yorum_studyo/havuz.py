"""Yorum havuzu şeridi: olayın en çok yazılan yorumları çip olarak; çipi kareye sürükleyip bırak (ya da tıkla / Enter)."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QByteArray, QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QDrag, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.ikon import ikon, piksel
from .alan import MIME
from .model import gorunen_metin


def havuz_oku(olay_klasoru, en_cok=24):
    """meta.json -> en_cok_yazilanlar: [{'metin','adet'}] (küfür/kişisel bilgi elemesi üretimde yapılmış olur)."""
    try:
        m = json.loads((Path(olay_klasoru) / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for e in (m.get("en_cok_yazilanlar") or [])[:en_cok]:
        if isinstance(e, dict) and str(e.get("mesaj") or "").strip():
            out.append({"metin": str(e["mesaj"]).strip()[:200], "adet": int(e.get("adet") or 0)})
    return out


class HavuzCipi(QFrame):
    tiklandi = Signal(int)

    def __init__(self, indeks, metin, adet, parent=None):
        super().__init__(parent)
        self.indeks, self.metin = indeks, metin
        self.setObjectName("Cip")
        self.setCursor(Qt.OpenHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 12, 0)
        h.setSpacing(4)
        self.tut = QLabel("⋮⋮")
        self.tut.setStyleSheet(f"color:{T.tok('metin2')}; {T.tip_qss('govde_k')} background:transparent; border:none;")
        h.addWidget(self.tut)
        self.tik = QLabel()
        self.tik.setFixedSize(14, 14)
        h.addWidget(self.tik)
        self.l = QLabel(gorunen_metin(metin)[:34] + (f"  ×{adet}" if adet else ""))
        self.l.setStyleSheet(f"{T.tip_qss('govde_k')} background:transparent; border:none;")
        h.addWidget(self.l)
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.yerlesti(False)
        self.setToolTip("Kareye sürükleyip bırak (ya da tıkla). " + gorunen_metin(metin))
        self._b = None
        tema_izle(self, lambda: self.yerlesti(self._yerlesti))

    def yerlesti(self, v):
        """Yerleşmiş: soluk + ✓, kesik çerçeve. Yerleşmemiş: dolu zemin + ⋮⋮ tutamağı, sürüklenebilir."""
        self._yerlesti = v
        self.tik.setPixmap(piksel("check", 14, T.tok('canli')) if v else QPixmap())
        self.tut.setVisible(not v)
        self.tik.setVisible(v)
        self.setCursor(Qt.ArrowCursor if v else Qt.OpenHandCursor)
        if v:
            self.setStyleSheet(f"QFrame#Cip {{ background:transparent; border:1px dashed {T.tok('ayrac_guclu')}; border-radius:8px; }}"
                               f"QLabel {{ color:{T.tok('metin3')}; }} QFrame#Cip:hover {{ border-color:{T.tok('metin2')}; }}")
        else:
            self.setStyleSheet(f"QFrame#Cip {{ background:{T.tok('yuzey2')}; border:1px solid {T.tok('metin3')}; border-radius:8px; }}"
                               f"QFrame#Cip:hover {{ border-color:{T.tok('vurgu_metin')}; }} QLabel {{ color:{T.tok('metin1')}; }}")

    def mousePressEvent(self, e):
        self._b = e.position().toPoint() if e.button() == Qt.LeftButton else None

    def mouseMoveEvent(self, e):
        if self._b is None or (e.position().toPoint() - self._b).manhattanLength() < 8:
            return
        self._b = None
        d = QDrag(self)
        mm = QMimeData()
        mm.setData(MIME, QByteArray(str(self.indeks).encode()))
        d.setMimeData(mm)
        d.setPixmap(self.grab())
        d.setHotSpot(QPoint(20, 17))
        d.exec(Qt.CopyAction)

    def mouseReleaseEvent(self, e):
        if self._b is not None:
            self._b = None
            self.tiklandi.emit(self.indeks)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.tiklandi.emit(self.indeks)
        else:
            super().keyPressEvent(e)


class HavuzSeridi(QFrame):
    ekle_istendi = Signal(int)
    yeni_istendi = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("HavuzSeridi")
        self.cipler = []
        self.yorumlar = []
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 6, 12, 6)
        h.setSpacing(10)
        b = QLabel("YORUM HAVUZU\nSürükleyip kareye bırak")
        b.setProperty("tip", "etiket")
        h.addWidget(b)
        self.kaydirma = QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setFixedHeight(46)
        self.kaydirma.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.ic = QWidget()
        self.ih = QHBoxLayout(self.ic)
        self.ih.setContentsMargins(0, 0, 0, 4)
        self.ih.setSpacing(8)
        self.kaydirma.setWidget(self.ic)
        h.addWidget(self.kaydirma, 1)
        self.b_yeni = QPushButton("Yeni yorum")
        self.b_yeni.setIcon(ikon("plus", 16, T.tok('metin1')))
        self.b_yeni.setProperty("tur", "ikincil")
        self.b_yeni.setFixedHeight(36)
        self.b_yeni.setMinimumWidth(self.b_yeni.sizeHint().width() + 8)
        self.b_yeni.clicked.connect(self.yeni_istendi)
        h.addWidget(self.b_yeni)
        self._boya()
        tema_izle(self, self._boya)

    def _boya(self):
        self.setStyleSheet(f"QFrame#HavuzSeridi {{ background:transparent; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        self.b_yeni.setIcon(ikon("plus", 16, T.tok('metin1')))

    def ata(self, yorumlar, yerlesenler):
        """yorumlar: [{'metin','adet'}]; yerlesenler: kutularda kullanılan metinlerin kümesi."""
        self.yorumlar = yorumlar
        while self.ih.count():
            it = self.ih.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.cipler = []
        if not yorumlar:
            l = QLabel("Bu olay için yorum bulunamadı. «Yeni yorum» ile elle yaz.")
            l.setWordWrap(True)                              # dar pencerede kesilmez, iki satıra sarılır
            l.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            l.setMinimumWidth(0)
            l.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
            self.ih.addWidget(l)
            self.ih.addStretch(1)
            return
        for i, y in enumerate(yorumlar):
            c = HavuzCipi(i, y["metin"], y.get("adet", 0))
            c.tiklandi.connect(self.ekle_istendi)
            c.yerlesti(y["metin"] in yerlesenler)
            self.ih.addWidget(c)
            self.cipler.append(c)
        self.ih.addStretch(1)

    def yerlesenleri_guncelle(self, yerlesenler):
        for c, y in zip(self.cipler, self.yorumlar):
            c.yerlesti(y["metin"] in yerlesenler)
