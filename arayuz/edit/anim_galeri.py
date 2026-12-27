"""Animasyon galerisi (v5.2d): sağ panelin Animasyon sekmesi. Seçili yorum/yazı için kutucuklar (üzerine gelince küçük döngü önizlemesi),
[Animasyon Stüdyosu ▸] ve [Yorum ekle]. Tıklanan animasyon seçili yorumun giriş/çıkışına yazılır (pencere uygular, geri alınabilir)."""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from arayuz.edit.edit_depo import ik
from arayuz.ortak import tema as T
from olayani.medya import yorum_anim as ya

# (ad, ipucu, giris, cikis)
ANIMASYONLAR = [
    ("Belir/Kaybol", "Belirir, bir süre durur, kaybolur", {"tur": "belirme", "sure": 0.3}, {"tur": "solarak", "sure": 0.3}),
    ("Uçarak", "Her yönden uçarak gelir", {"tur": "ekran_disindan", "yon": "sag", "sure": 0.4}, {"tur": "yok"}),
    ("Yığın", "Alttan gelir, öncekileri yukarı iter", {"tur": "yigin", "sure": 0.3}, {"tur": "yok"}),
    ("Sarsıntılı", "Titreyerek belirir", {"tur": "sarsintili", "sure": 0.6, "genlik": 24}, {"tur": "yok"}),
    ("Işınlan", "Ansızın ışınlanır", {"tur": "isinlanma", "sure": 0.2}, {"tur": "yok"}),
    ("Zıplama", "Zıplayarak gelir", {"tur": "ziplama", "sure": 0.8}, {"tur": "yok"}),
    ("Kayarak", "Yavaşça kayarak gelir", {"tur": "kayarak", "yon": "sol", "sure": 0.5}, {"tur": "yok"}),
]


def _glif(p, tur, r, renk, soluk, giris):
    """Her animasyon türü için hareketi anlatan sabit simge (r: kare). Kutu = yorum; hayalet/ok = hareket."""
    cx, cy = r.center().x(), r.center().y()
    bw, bh = 24.0, 9.0

    def kutu(x, y, op=1.0, dolgu=True, w=bw, h=bh):
        p.setOpacity(op)
        p.setPen(QPen(QColor(renk), 1.4) if not dolgu else Qt.NoPen)
        p.setBrush(QColor(renk) if dolgu else Qt.NoBrush)
        p.drawRoundedRect(QRectF(x - w / 2, y - h / 2, w, h), 2.5, 2.5)
        p.setOpacity(1.0)

    def ok(x1, y1, x2, y2):
        import math
        p.setPen(QPen(QColor(soluk), 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        a = math.atan2(y2 - y1, x2 - x1)
        for d in (0.55, -0.55):
            p.drawLine(QPointF(x2, y2), QPointF(x2 - 5 * math.cos(a + d), y2 - 5 * math.sin(a + d)))

    if tur == "belirme":            # solgun -> opak: üç kademe
        kutu(cx, cy - 12, .22)
        kutu(cx, cy, .55)
        kutu(cx, cy + 12, 1.0)
    elif tur == "ekran_disindan":   # sağ kenardan içeri uçar: hız çizgileri
        kutu(cx - 4, cy, 1.0)
        kutu(cx + 22, cy, .3)
        for dy in (-8, 8):
            p.setPen(QPen(QColor(soluk), 1.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx + 14, cy + dy), QPointF(cx + 24, cy + dy))
        ok(cx + 22, cy, cx + 12, cy)
    elif tur == "yigin":            # alttan gelip öncekileri iter
        kutu(cx, cy - 15, .45)
        kutu(cx, cy - 4.5, .75)
        kutu(cx, cy + 6, 1.0)
        ok(cx, cy + 22, cx, cy + 14)
    elif tur == "sarsintili":       # titreşim: kayık kopyalar
        kutu(cx - 6, cy - 3, .25, False)
        kutu(cx + 6, cy + 3, .25, False)
        kutu(cx, cy, 1.0)
        p.setPen(QPen(QColor(soluk), 1.3, Qt.SolidLine, Qt.RoundCap))
        for sx in (-1, 1):
            p.drawLine(QPointF(cx + sx * 19, cy - 6), QPointF(cx + sx * 22, cy - 2))
            p.drawLine(QPointF(cx + sx * 22, cy - 2), QPointF(cx + sx * 19, cy + 2))
            p.drawLine(QPointF(cx + sx * 19, cy + 2), QPointF(cx + sx * 22, cy + 6))
    elif tur == "isinlanma":        # bir yerden kaybolup öbür yerde belirir: kesik çizgili iz + parıltı
        kutu(cx - 11, cy + 10, .9, False, 20, 8)
        kutu(cx + 9, cy - 10, 1.0, True, 20, 8)
        p.setPen(QPen(QColor(soluk), 1.2, Qt.DotLine))
        p.drawLine(QPointF(cx - 4, cy + 6), QPointF(cx + 3, cy - 6))
        p.setPen(QPen(QColor(renk), 1.3, Qt.SolidLine, Qt.RoundCap))
        for dx, dy in ((18, -20), (22, -16)):
            p.drawPoint(QPointF(cx + dx, cy + dy))
        p.drawLine(QPointF(cx + 21, cy - 22), QPointF(cx + 21, cy - 14))
        p.drawLine(QPointF(cx + 17, cy - 18), QPointF(cx + 25, cy - 18))
    elif tur == "ziplama":          # yay çizerek zıplar
        from PySide6.QtGui import QPainterPath
        yol = QPainterPath(QPointF(cx - 20, cy + 14))
        yol.quadTo(QPointF(cx - 9, cy - 28), QPointF(cx + 2, cy + 8))
        yol.quadTo(QPointF(cx + 8, cy - 6), QPointF(cx + 15, cy + 12))
        p.setPen(QPen(QColor(soluk), 1.3, Qt.DotLine))
        p.setBrush(Qt.NoBrush)
        p.drawPath(yol)
        kutu(cx + 8, cy + 14, 1.0, True, 20, 8)
        kutu(cx - 17, cy + 14, .3, True, 14, 6)
    else:                           # kayarak ("sol"/"sag"/...): hayalet kuyruk + ok
        kutu(cx - 16, cy, .2, True, 18, bh)
        kutu(cx - 8, cy, .45, True, 20, bh)
        kutu(cx + 4, cy, 1.0)
        ok(cx - 18, cy + 15, cx + 14, cy + 15)


class _Kutucuk(QWidget):
    tiklandi = Signal(int)

    def __init__(self, sira, ad, ipucu, giris, cikis, parent=None):
        super().__init__(parent)
        self.sira, self.ad, self.giris, self.cikis = sira, ad, giris, cikis
        self.setFixedSize(76, 74)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(ipucu)
        self._ad_ip = ipucu
        self.setAccessibleName(f"Animasyon: {ad}")
        self.setMouseTracking(True)
        self._secili = False
        self._etkin = True
        self._ustunde = False
        self._bas = 0.0
        self._zaman = QTimer(self)
        self._zaman.setInterval(33)
        self._zaman.timeout.connect(self.update)
        self._oge = ya.normallestir({"id": "k", "x": 540, "y": 960, "w": 760, "h": 150, "giris": giris, "cikis": cikis, "gecikme": 0.15,
                                     "kalis": 0.8 if cikis.get("tur") != "yok" else None})
        g = self._oge["giris"]["sure"]
        # hareketsiz hâlde bile türü ayırt ettiren "iz": giriş boyunca birkaç hayalet kare
        self._iz = [0.15 + g * u for u in (0.12, 0.35, 0.6, 1.0)] if g > 0 else [0.15, 0.2]
        if cikis.get("tur") != "yok":
            self._iz = [0.15 + g * 0.5, 0.15 + g + 0.6, 0.15 + g + 0.8 + cikis.get("sure", 0.3) * 0.5]

    def secili_ata(self, a):
        self._secili = a
        self.update()

    def etkin_ata(self, a):
        self._etkin = a          # soluk görünür ama üzerine gelince yine oynar; tıklama yalnız etkinse işler
        self.update()

    def enterEvent(self, e):
        self._ustunde = True
        self._bas = time.monotonic()
        self._zaman.start()

    def leaveEvent(self, e):
        self._ustunde = False
        self._zaman.stop()
        self.update()

    def hideEvent(self, e):
        self._zaman.stop()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.tiklandi.emit(self.sira)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        kare = QRectF(10, 1, 56, 52)
        sec = self._secili
        p.setPen(QPen(QColor(T.tok('vurgu') if sec else (T.tok('ayrac_guclu') if self._ustunde else T.tok('ayrac'))), 2 if sec else 1))
        p.setBrush(T.renk_a('vurgu', .14) if sec else QColor(T.tok('yuzey1')))
        p.drawRoundedRect(kare, 8, 8)
        etkin = self._etkin or self._ustunde
        renk = T.tok('vurgu') if etkin else T.tok('metin2')
        if not self._ustunde:
            p.save()
            p.setClipRect(kare.adjusted(1, 1, -1, -1))
            _glif(p, self.giris.get("tur", "belirme"), kare, renk, T.tok('metin3'), self.giris)
            p.restore()
        else:                                  # üzerine gelince gerçek hareket: küçük 9:16 çerçevede döngü
            ch = 46.0
            cw = ch * 9 / 16
            c = QRectF(kare.center().x() - cw / 2, kare.center().y() - ch / 2, cw, ch)
            p.setPen(QPen(QColor(T.tok('ayrac_guclu')), 1))
            p.setBrush(QColor(T.tok('zemin')))
            p.drawRoundedRect(c, 3, 3)
            k = cw / 1080.0
            p.save()
            p.setClipRect(c)
            x, y, op, ol, aci = ya.konum(self._oge, (time.monotonic() - self._bas) % 1.8)
            p.translate(c.left() + x * k, c.top() + y * k)
            p.rotate(aci)
            p.setOpacity(max(op, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(renk))
            p.drawRoundedRect(QRectF(-380 * k * ol, -75 * k * ol, 760 * k * ol, 150 * k * ol), 2, 2)
            p.restore()
        p.setOpacity(1.0)
        p.setPen(QColor(T.tok('vurgu_metin') if sec else T.tok('metin1')))
        p.setFont(T.font(12, 500))
        p.drawText(QRectF(0, 55, self.width(), 18), Qt.AlignCenter, QFontMetrics(p.font()).elidedText(self.ad, Qt.ElideRight, self.width() - 2))




class AnimGaleri(QScrollArea):
    animasyon = Signal(dict, dict)      # giris, cikis
    studyo = Signal()
    yorum_ekle = Signal()
    ipucu_ver = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        icerik = QWidget()
        self.setWidget(icerik)
        v = QVBoxLayout(icerik)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(12)
        self.not_et = QLabel("Önce bir yorum seç.")
        self.not_et.setWordWrap(True)
        self.not_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin3')}; background:transparent;")
        v.addWidget(self.not_et)
        g = QGridLayout()
        g.setSpacing(8)
        self._kutular = []
        for i, (ad, ip, gi, ci) in enumerate(ANIMASYONLAR):
            k = _Kutucuk(i, ad, ip, gi, ci)
            k.tiklandi.connect(self._tik)
            g.addWidget(k, i // 3, i % 3)
            self._kutular.append(k)
        v.addLayout(g)
        self.b_yorum = QPushButton(" Yorum ekle")
        self.b_yorum.setIcon(ik("plus", 18, T.tok("vurgu_ustu")))
        self.b_yorum.setProperty("tur", "birincil")
        self.b_yorum.setFixedHeight(36)
        self.b_yorum.setCursor(Qt.PointingHandCursor)
        self.b_yorum.clicked.connect(self.yorum_ekle)
        self.b_studyo = QPushButton(" Animasyon Stüdyosu")
        self.b_studyo.setIcon(ik("external-link", 16, T.tok("metin1")))
        self.b_studyo.setProperty("tur", "ikincil")
        self.b_studyo.setFixedHeight(36)
        self.b_studyo.setCursor(Qt.PointingHandCursor)
        self.b_studyo.setToolTip("Yorumları tek tek yerleştir ve şablon kaydet")
        self.b_studyo.clicked.connect(self.studyo)
        v.addWidget(self.b_yorum)
        v.addWidget(self.b_studyo)
        v.addStretch(1)
        self.yorum_secili(False)

    def _tik(self, i):
        if not self._kutular[i]._etkin:
            self.ipucu_ver.emit("Önce bir yorum ya da yazı seç.")
            return
        _, _, g, c = ANIMASYONLAR[i]
        self.animasyon.emit(dict(g), dict(c))

    def yorum_secili(self, a, giris_tur=None):
        for k in self._kutular:
            k.etkin_ata(a)
            k.secili_ata(bool(a and giris_tur is not None and k.giris["tur"] == giris_tur))
        self.not_et.setVisible(not a)
