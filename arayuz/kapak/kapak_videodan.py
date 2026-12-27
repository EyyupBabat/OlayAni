"""«Videodan seç» sekmesi: (A) videoda kare bul (QMediaPlayer + QVideoSink; yerel alt pencere/yüzey YOK) → (B) donmuş karede imleçle kutu çiz
(serbest ya da 9:16 kilitli), taşı/boyutla, arka seçimi (aynı an bulanık / ilgili an bulanık / siyah). Canlı önizleme KapakAdimi'nda."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QStackedLayout, QVBoxLayout,
                               QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import AkisDuzeni, HataPaneli, dugme_kilitle, ikon_dugme
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.ikon import ikon

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer, QVideoSink
    from arayuz.ortak.ses_cikisi import ses_cikisi
    from arayuz.ortak.video_kare import kareden_goruntu
    MM_VAR = True
except Exception:       # noqa
    MM_VAR = False

ORAN = 9 / 16


def sure_metni(ms):
    ms = max(0, int(ms))
    return f"{ms // 60000}:{ms % 60000 // 1000:02d},{ms % 1000 // 100}"


# --------------------------------------------------------------------------- kare oynatıcı
class KareEkrani(QWidget):
    """Gelen kareyi kendisi çizer (QVideoWidget yok → Wayland alt yüzey sorunu yok)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._im: QImage | None = None
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.yazi = ""
        tema_izle(self, self.update)

    def kare_ata(self, im):
        self._im = im
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000"))
        if self._im is not None and not self._im.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            s = self._im.size().scaled(self.size(), Qt.KeepAspectRatio)
            p.drawImage(QRectF((self.width() - s.width()) / 2, (self.height() - s.height()) / 2, s.width(), s.height()), self._im)
        elif self.yazi:
            f = QFont(T.SANS); f.setPixelSize(14)
            p.setFont(f); p.setPen(QColor(T.tok('metin2')))
            p.drawText(self.rect(), Qt.AlignCenter, self.yazi)


class KareOynatici(QWidget):
    """Video + kontrol: oynat/duraklat, kaydırıcı, ←/→ 1 kare, [Bu kareyi al]. kare_alindi(QImage, saniye)."""
    kare_alindi = Signal(QImage, float)
    acilamadi = Signal(str)
    tam_ekran_istendi = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._player = None
        self._son: QImage | None = None
        self._bekleyen = None                   # henüz çevrilmemiş en yeni QVideoFrame
        self._fps = 30.0
        self._ms = 0
        self._sure = 0
        self._ac_yol = ""
        self._surukleniyor = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.ekran = KareEkrani()
        v.addWidget(self.ekran, 1)
        self.kontrol = QWidget()
        k = QHBoxLayout(self.kontrol)
        k.setContentsMargins(0, 0, 0, 0)
        k.setSpacing(8)
        self.b_oynat = ikon_dugme("play", "Oynat / duraklat (Boşluk)", "ikincil")
        self.b_oynat.clicked.connect(self.oynat_duraklat)
        self.b_geri = ikon_dugme("chevron-left", "1 kare geri (←)")
        self.b_ileri = ikon_dugme("chevron-right", "1 kare ileri (→)")
        self.b_geri.clicked.connect(lambda: self.kare_adim(-1))
        self.b_ileri.clicked.connect(lambda: self.kare_adim(1))
        self.kay = QSlider(Qt.Horizontal)
        self.kay.setRange(0, 0)
        self.kay.setStyleSheet(f"QSlider::groove:horizontal {{ height:6px; background:{T.tok('ayrac')}; border-radius:3px; }}"
                               f"QSlider::sub-page:horizontal {{ background:{T.tok('vurgu')}; border-radius:3px; }}"
                               f"QSlider::handle:horizontal {{ background:{T.tok('vurgu')}; width:14px; margin:-5px 0; border-radius:7px; }}")
        self.kay.sliderPressed.connect(lambda: setattr(self, "_surukleniyor", True))
        self.kay.sliderReleased.connect(self._birakildi)
        self.kay.sliderMoved.connect(self.ara)
        self.zaman_et = QLabel("0:00,0 / 0:00,0")
        self.zaman_et.setStyleSheet(f"{T.tip_qss('mono')} font-size:12px; color:{T.tok('metin2')};")
        self.b_tam = ikon_dugme("maximize-2", "Tam ekran (Esc ile çık)")
        self.b_tam.clicked.connect(self.tam_ekran_istendi)
        self.b_al = dugme_kilitle(Dugme("Bu kareyi al", "birincil", "crop", 36))
        self.b_al.clicked.connect(self.kare_al)
        for w in (self.b_geri, self.b_oynat, self.b_ileri):
            k.addWidget(w)
        k.addWidget(self.kay, 1)
        k.addWidget(self.zaman_et)
        k.addWidget(self.b_tam)
        v.addWidget(self.kontrol)
        al = QHBoxLayout()                 # "Bu kareyi al" ayrı satırda: kontrol satırı dar pencerede de sığar
        al.setContentsMargins(0, 0, 0, 0)
        al.addStretch(1)
        al.addWidget(self.b_al)
        v.addLayout(al)
        self.b_al.setEnabled(False)
        self.setFocusPolicy(Qt.StrongFocus)

    # ---- video
    def ac(self, yol):
        """Videoyu açar (aynı yol zaten açıksa dokunmaz)."""
        if not MM_VAR:
            self.acilamadi.emit("Bu bilgisayarda video oynatma kurulu değil.")
            return
        if yol == self._ac_yol and self._player is not None:
            return
        self.birak()
        self._ac_yol = yol
        self._son = None
        self.ekran.kare_ata(None)
        self.ekran.yazi = "Video açılıyor…"
        self._player = QMediaPlayer(self)
        self._ses = ses_cikisi(self)
        self._ses.setVolume(0.0)
        self._player.setAudioOutput(self._ses)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._kare)
        self._player.durationChanged.connect(self._sure_degisti)
        self._player.positionChanged.connect(self._konum)
        self._player.playbackStateChanged.connect(lambda s: self.b_oynat.setIcon(ikon("pause" if s == QMediaPlayer.PlayingState else "play", 18, T.tok('metin2'))))
        self._player.errorOccurred.connect(lambda e, m: self.acilamadi.emit(m or "Video açılamadı."))
        self._player.metaDataChanged.connect(self._meta)
        self._player.setSource(QUrl.fromLocalFile(yol))
        self._player.pause()                    # ilk kareyi göstermek için
        QTimer.singleShot(0, self._player.pause)

    def birak(self):
        self._bekleyen = None                   # kuyruktaki eski kare, kapanan oynatıcıdan sonra çevrilmez
        if self._player is not None:
            try:
                self._player.stop()
                self._player.setSource(QUrl())
            except RuntimeError:
                pass
            self._player.deleteLater()
            self._sink.deleteLater()
            self._ses.deleteLater()
            self._player = None
        self._ac_yol = ""
        self.b_al.setEnabled(False)

    def _meta(self):
        try:
            f = float(self._player.metaData().value(QMediaMetaData.VideoFrameRate) or 0)
            if f > 1:
                self._fps = f
        except Exception:       # noqa
            pass

    def _sure_degisti(self, ms):
        self._sure = ms
        self.kay.setRange(0, max(0, ms))
        self._yaz_zaman()

    def _kare(self, kare):
        """Kareler birikmez: yalnız en yenisi, olay döngüsü boşalınca bir kez çevrilir (her kareyi çevirmek pencereyi kasıyordu)."""
        if not kare.isValid():
            return
        bos = self._bekleyen is None
        self._bekleyen = kare
        if bos:
            QTimer.singleShot(0, self._kare_cevir)

    def _kare_cevir(self):
        kare, self._bekleyen = self._bekleyen, None
        if kare is None or self._player is None:
            return
        im = kareden_goruntu(kare)                 # okunamayan kare atlanır (Qt toImage'ı onda çöküyordu)
        if im is None:
            return
        self._son = im
        self.ekran.kare_ata(im)
        self.b_al.setEnabled(True)

    def _konum(self, ms):
        self._ms = ms
        if not self._surukleniyor:
            self.kay.blockSignals(True)
            self.kay.setValue(ms)
            self.kay.blockSignals(False)
        self._yaz_zaman()

    def _yaz_zaman(self):
        self.zaman_et.setText(f"{sure_metni(self._ms)} / {sure_metni(self._sure)}")

    def ara(self, ms):
        if self._player is not None:
            self._player.setPosition(int(ms))

    def _birakildi(self):
        self._surukleniyor = False
        self.ara(self.kay.value())

    def oynat_duraklat(self):
        if self._player is None:
            return
        if self._player.playbackState() == QMediaPlayer.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def duraklat(self):
        if self._player is not None:
            self._player.pause()

    def kare_adim(self, n):
        if self._player is None:
            return
        self._player.pause()
        adim = 1000.0 / max(1.0, self._fps)
        hedef = max(0, min(self._sure, round(self._ms + n * adim)))
        self._player.setPosition(int(hedef))

    def kare_al(self):
        if self._son is None:
            return
        self.duraklat()
        self.kare_alindi.emit(self._son.copy(), self._ms / 1000.0)

    def sn(self):
        return self._ms / 1000.0

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Left:
            self.kare_adim(-1 if not e.modifiers() & Qt.ShiftModifier else -int(self._fps))
        elif k == Qt.Key_Right:
            self.kare_adim(1 if not e.modifiers() & Qt.ShiftModifier else int(self._fps))
        elif k == Qt.Key_Space:
            self.oynat_duraklat()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self.kare_al()
        else:
            super().keyPressEvent(e)
            return
        e.accept()

    def closeEvent(self, e):
        self.birak()
        super().closeEvent(e)


# --------------------------------------------------------------------------- kutu çizici
class KutuCizici(QWidget):
    """Donmuş karede imleçle kutu: boş yerde sürükle = çiz; içinde sürükle = taşı; tutamak = boyutla. kutu_degisti((x,y,w,h)|None) — kare pikseli."""
    kutu_degisti = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._im: QImage | None = None
        self._k: QRectF | None = None        # görüntü pikseli
        self.kilit = True
        self._tut = None
        self.setMinimumSize(320, 180)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)
        tema_izle(self, self.update)

    def goruntu_ata(self, im, kutu_sifirla=True):
        self._im = im
        if kutu_sifirla:
            self._k = None
        self.update()
        self.kutu_degisti.emit(self.kutu())

    def kutu(self):
        if self._k is None or self._k.width() < 16 or self._k.height() < 16:
            return None
        k = self._k.normalized()
        return (k.x(), k.y(), k.width(), k.height())

    def sifirla(self):
        self._k = None
        self.update()
        self.kutu_degisti.emit(None)

    def kilit_ata(self, v):
        self.kilit = bool(v)
        if v and self._k is not None:
            self._k = self._oran_duzelt(self._k)
            self.kutu_degisti.emit(self.kutu())
        self.update()

    def varsayilan_kutu(self):
        """Kare ortasında 9:16 kutu (kullanıcı çizmeden de ilerleyebilsin)."""
        if self._im is None:
            return
        h = self._im.height()
        w = h * ORAN
        if w > self._im.width():
            w = self._im.width(); h = w / ORAN
        self._k = QRectF((self._im.width() - w) / 2, (self._im.height() - h) / 2, w, h)
        self.update()
        self.kutu_degisti.emit(self.kutu())

    # ---- koordinat
    def _alan(self):
        if self._im is None:
            return QRectF()
        s = self._im.size().scaled(self.size() - QSize(8, 8), Qt.KeepAspectRatio)
        return QRectF((self.width() - s.width()) / 2, (self.height() - s.height()) / 2, s.width(), s.height())

    def _olc(self):
        a = self._alan()
        return a.width() / self._im.width() if self._im and a.width() else 1.0

    def _ekrandan(self, p):
        a, o = self._alan(), self._olc()
        x = min(max((p.x() - a.x()) / o, 0), self._im.width())
        y = min(max((p.y() - a.y()) / o, 0), self._im.height())
        return QPointF(x, y)

    def _ekran_kutu(self):
        a, o = self._alan(), self._olc()
        k = self._k.normalized()
        return QRectF(a.x() + k.x() * o, a.y() + k.y() * o, k.width() * o, k.height() * o)

    def _oran_duzelt(self, k):
        """Kilitliyken genişliği koruyup yüksekliği 9:16'ya çeker; kareden taşarsa küçültür."""
        k = QRectF(k.normalized())
        w, h = k.width(), k.width() / ORAN
        if h > self._im.height():
            h = self._im.height(); w = h * ORAN
        if w > self._im.width():
            w = self._im.width(); h = w / ORAN
        k.setWidth(w); k.setHeight(h)
        k.moveLeft(min(max(0, k.left()), self._im.width() - w))
        k.moveTop(min(max(0, k.top()), self._im.height() - h))
        return k

    _TUT = {"nw": (0, 0), "n": (.5, 0), "ne": (1, 0), "w": (0, .5), "e": (1, .5), "sw": (0, 1), "s": (.5, 1), "se": (1, 1)}

    def _tutamak(self, p):
        if self._k is None:
            return None
        r = self._ekran_kutu()
        for ad, (fx, fy) in self._TUT.items():
            if abs(p.x() - (r.left() + fx * r.width())) <= 9 and abs(p.y() - (r.top() + fy * r.height())) <= 9:
                return ad
        return None

    # ---- fare
    def mousePressEvent(self, e):
        if self._im is None or e.button() != Qt.LeftButton:
            return
        p = e.position()
        t = self._tutamak(p)
        if t:
            k = self._k.normalized()
            fx, fy = self._TUT[t]
            ters = QPointF(k.left() + (1 - fx) * k.width(), k.top() + (1 - fy) * k.height())     # karşı köşe/kenar sabit
            self._tut = ("boyut", t, ters)
        elif self._k is not None and self._ekran_kutu().contains(p):
            self._tut = ("tasi", self._ekrandan(p) - self._k.normalized().topLeft())
            self.setCursor(Qt.ClosedHandCursor)
        else:
            a = self._ekrandan(p)
            self._k = QRectF(a, a)
            self._tut = ("ciz", a)
        e.accept()

    def mouseMoveEvent(self, e):
        p = e.position()
        if self._tut is None:
            t = self._tutamak(p)
            self.setCursor({"nw": Qt.SizeFDiagCursor, "se": Qt.SizeFDiagCursor, "ne": Qt.SizeBDiagCursor, "sw": Qt.SizeBDiagCursor,
                            "n": Qt.SizeVerCursor, "s": Qt.SizeVerCursor, "e": Qt.SizeHorCursor, "w": Qt.SizeHorCursor}.get(t)
                           or (Qt.OpenHandCursor if self._k is not None and self._ekran_kutu().contains(p) else Qt.CrossCursor))
            return
        q = self._ekrandan(p)
        tur = self._tut[0]
        if tur == "ciz":
            a = self._tut[1]
            dx, dy = q.x() - a.x(), q.y() - a.y()
            if self.kilit:
                w = abs(dx)
                h = w / ORAN
                if abs(dy) > h:
                    h = abs(dy); w = h * ORAN
                sx = 1 if dx >= 0 else -1
                sy = 1 if dy >= 0 else -1
                # kare sınırını aşmasın
                mx = (self._im.width() - a.x()) if sx > 0 else a.x()
                my = (self._im.height() - a.y()) if sy > 0 else a.y()
                olc = min(1.0, mx / max(w, 1e-6), my / max(h, 1e-6))
                w, h = w * olc, h * olc
                self._k = QRectF(a, QPointF(a.x() + sx * w, a.y() + sy * h))
            else:
                self._k = QRectF(a, q)
        elif tur == "tasi":
            k = self._k.normalized()
            n = q - self._tut[1]
            x = min(max(0, n.x()), self._im.width() - k.width())
            y = min(max(0, n.y()), self._im.height() - k.height())
            self._k = QRectF(x, y, k.width(), k.height())
        else:
            ad, sabit = self._tut[1], self._tut[2]
            fx, fy = self._TUT[ad]
            if fx == .5:
                q.setX(self._k.normalized().center().x())
            if fy == .5:
                q.setY(self._k.normalized().center().y())
            r = QRectF(sabit, q).normalized()
            if self.kilit:
                if fx == .5:                      # üst/alt kenar: yükseklikten genişliği türet
                    h = r.height(); w = h * ORAN
                    r = QRectF(sabit.x() - w / 2, r.top(), w, h) if fy else r
                    r.moveCenter(QPointF(sabit.x(), r.center().y()))
                else:
                    w = r.width(); h = w / ORAN
                    if fy == .5:
                        r = QRectF(r.left(), sabit.y() - h / 2, w, h)
                    else:
                        r = QRectF(r.left(), sabit.y() - h if q.y() < sabit.y() else sabit.y(), w, h)
                        if q.x() < sabit.x():
                            r.moveRight(sabit.x())
                        else:
                            r.moveLeft(sabit.x())
            # kare içinde tut
            r = r.intersected(QRectF(0, 0, self._im.width(), self._im.height()))
            self._k = r
        self.update()
        self.kutu_degisti.emit(self.kutu())

    def mouseReleaseEvent(self, e):
        if self._tut is None:
            return
        self._tut = None
        self.setCursor(Qt.CrossCursor)
        if self._k is not None:
            self._k = self._k.normalized()
            if self._k.width() < 16 or self._k.height() < 16:
                self._k = None                       # tek tık: kutuyu kaldırır
        self.update()
        self.kutu_degisti.emit(self.kutu())

    # ---- çizim
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#000"))
        if self._im is None:
            return
        a = self._alan()
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawImage(a, self._im)
        if self._k is None:
            f = QFont(T.SANS); f.setPixelSize(13); f.setWeight(QFont.DemiBold)
            p.setFont(f)
            m = "Kapak olacak bölgeyi fareyle çiz"
            r = QRectF(a.center().x() - 150, a.bottom() - 46, 300, 30)
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 170)); p.drawRoundedRect(r, 15, 15)
            p.setPen(QColor(T.tok('metin1'))); p.drawText(r, Qt.AlignCenter, m)
            return
        r = self._ekran_kutu()
        perde = QColor(0, 0, 0, 160)
        p.fillRect(QRectF(a.left(), a.top(), a.width(), max(0, r.top() - a.top())), perde)
        p.fillRect(QRectF(a.left(), r.bottom(), a.width(), max(0, a.bottom() - r.bottom())), perde)
        p.fillRect(QRectF(a.left(), r.top(), max(0, r.left() - a.left()), r.height()), perde)
        p.fillRect(QRectF(r.right(), r.top(), max(0, a.right() - r.right()), r.height()), perde)
        p.setPen(QPen(QColor(T.tok('vurgu')), 2)); p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        p.setBrush(QColor(T.tok('vurgu'))); p.setPen(QPen(QColor(T.tok('zemin')), 1))
        for fx, fy in self._TUT.values():
            p.drawRect(QRectF(r.left() + fx * r.width() - 5, r.top() + fy * r.height() - 5, 10, 10))
        k = self._k.normalized()
        f = QFont(T.SANS); f.setPixelSize(12); f.setWeight(QFont.DemiBold)
        p.setFont(f)
        et = f"{int(k.width())} × {int(k.height())}"
        er = QRectF(r.left(), max(a.top(), r.top() - 22), 90, 18)
        p.setPen(Qt.NoPen); p.setBrush(QColor(11, 14, 17, 220)); p.drawRoundedRect(er, 5, 5)
        p.setPen(QColor(T.tok('vurgu'))); p.drawText(er, Qt.AlignCenter, et)


# --------------------------------------------------------------------------- sekme
class VideodanSec(QWidget):
    """Aşama A (kare bul) ↔ B (kutu çiz). Değişince `degisti(dict)` ({kutu, sn, arka, ilgili_sn, kare, kare2}) yayınlanır."""
    degisti = Signal(object)
    tam_ekran_istendi = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._yol = ""
        self._kare = None
        self._sn = 0.0
        self._kare2 = None
        self._sn2 = None
        self._arka = "ayni_an_bulanik"
        self._ikinci_modda = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self._yigin_kap = QWidget()                 # hata varken topluca gizlenir (QStackedLayout gizli sayfaları da asgari yüksekliğe katar)
        self.yigin = QStackedLayout(self._yigin_kap)
        self.yigin.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self._yigin_kap, 1)
        # A: kare bul
        a = QWidget()
        av = QVBoxLayout(a)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(6)
        self.yonerge = QLabel("Videoda kapak olacak kareyi bul; ←/→ ile kare kare ilerle, sonra «Bu kareyi al».")
        self.yonerge.setWordWrap(True)
        self.yonerge.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')};")
        av.addWidget(self.yonerge)
        self.oynatici = KareOynatici()
        self.oynatici.kare_alindi.connect(self._kare_alindi)
        self.oynatici.acilamadi.connect(self._acilamadi)
        self.oynatici.tam_ekran_istendi.connect(self.tam_ekran_istendi)
        av.addWidget(self.oynatici, 1)
        self.yigin.addWidget(a)
        self._sayfa_a = a
        # B: kutu çiz
        b = QWidget()
        bv = QVBoxLayout(b)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(8)
        self.cizici = KutuCizici()
        self.cizici.kutu_degisti.connect(lambda k: self._yay())
        bv.addWidget(self.cizici, 1)
        satw = QWidget()
        sat = AkisDuzeni(satw, 8, 8)
        self.b_serbest = QPushButton("Serbest")
        self.b_kilit = QPushButton("9:16 kilitli")
        gk = QButtonGroup(self)
        gk.setExclusive(True)
        for x in (self.b_kilit, self.b_serbest):
            x.setCheckable(True); x.setCursor(Qt.PointingHandCursor); x.setFixedHeight(34)
            x.setStyleSheet(self._chip_qss())
            gk.addButton(x)
        self.b_kilit.setChecked(True)
        self.b_kilit.clicked.connect(lambda: self.cizici.kilit_ata(True))
        self.b_serbest.clicked.connect(lambda: self.cizici.kilit_ata(False))
        sat.addWidget(self._et("KUTU"))
        sat.addWidget(self.b_kilit); sat.addWidget(self.b_serbest)
        self.b_yeniden = dugme_kilitle(Dugme("Yeniden çiz", "ikincil", "rotate-ccw", 36))
        self.b_yeniden.clicked.connect(self.cizici.sifirla)
        sat.addWidget(self.b_yeniden)
        self.b_baska_kare = dugme_kilitle(Dugme("Başka kare seç", "hayalet", "film", 36))
        self.b_baska_kare.clicked.connect(self._kare_bul_modu)
        sat.addWidget(self.b_baska_kare)
        bv.addWidget(satw)
        sat2w = QWidget()
        sat2 = AkisDuzeni(sat2w, 8, 8)
        sat2.addWidget(self._et("DOLGU"))
        self.arka_d = {}
        ga = QButtonGroup(self)
        ga.setExclusive(True)
        for ad, m in (("ayni_an_bulanik", "Aynı kare bulanık"), ("ilgili_an_bulanik", "Başka an bulanık"), ("siyah", "Siyah")):
            x = QPushButton(m)
            x.setCheckable(True); x.setCursor(Qt.PointingHandCursor); x.setFixedHeight(34)
            x.setStyleSheet(self._chip_qss())
            ga.addButton(x)
            x.clicked.connect(lambda _=False, ad=ad: self._arka_sec(ad))
            sat2.addWidget(x)
            self.arka_d[ad] = x
        self.arka_d["ayni_an_bulanik"].setChecked(True)
        self.b_ikinci = dugme_kilitle(Dugme("Başka an seç", "ikincil", "clock", 36))
        self.b_ikinci.clicked.connect(self._ikinci_sec)
        sat2.addWidget(self.b_ikinci)
        self.ikinci_et = QLabel("")
        self.ikinci_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
        sat2.addWidget(self.ikinci_et)
        bv.addWidget(sat2w)
        self.yigin.addWidget(b)
        self._sayfa_b = b
        self.hata = None
        self._arka_gor()

    @staticmethod
    def _chip_qss():
        return (f"QPushButton {{ min-height:0; padding:0 14px; border-radius:8px; border:1px solid {T.tok('ayrac_guclu')}; color:{T.tok('metin2')};  }}"
                f"QPushButton:hover {{ color:{T.tok('metin1')}; background:{T.tok('yuzey2')}; }}"
                f"QPushButton:checked {{ border:1px solid {T.tok('vurgu')}; color:{T.tok('vurgu_metin')}; background:{T.tok('yuzey2')}; }}")

    @staticmethod
    def _et(m):
        l = QLabel(m)
        l.setStyleSheet(f"{T.tip_qss('etiket')} color:{T.tok('metin2')}; letter-spacing:0.5px;")
        return l

    # ---- akış
    def video_ata(self, yol):
        self._yol = yol or ""
        if self.hata is not None:
            self.hata.setParent(None); self.hata.deleteLater(); self.hata = None
            self._yigin_kap.setVisible(True)
        if not yol:
            self._acilamadi("")
            return
        self.oynatici.ac(yol)

    def _acilamadi(self, ayrinti):
        if self.hata is not None:
            return
        self.hata = HataPaneli("Video açılamadı.", "Videonun yerinde durduğunu kontrol edip tekrar dene.",
                               [("Tekrar dene", lambda: self.video_ata(self._yol))], ayrinti or None)
        self.layout().insertWidget(0, self.hata)
        self._yigin_kap.setVisible(False)          # hata varken sayfa yığını yer tutmaz (pencere 600 px'e sığar)

    def _kare_bul_modu(self):
        self._ikinci_modda = False
        self.yonerge.setText("Videoda kapak olacak kareyi bul; ←/→ ile kare kare ilerle, sonra «Bu kareyi al».")
        self.yigin.setCurrentIndex(0)
        self.oynatici.setFocus()

    def _ikinci_sec(self):
        self._ikinci_modda = True
        self.yonerge.setText("Bulanık dolgu için ilgili başka bir anı bul, sonra «Bu kareyi al».")
        self.yigin.setCurrentIndex(0)
        self.oynatici.setFocus()

    def _kare_alindi(self, im, sn):
        if self._ikinci_modda:
            self._kare2, self._sn2 = im, sn
            self._ikinci_modda = False
            self.yigin.setCurrentIndex(1)
            self._arka_gor()
            self._yay()
            return
        yeni = self._kare is None or (im.size() != self._kare.size())
        self._kare, self._sn = im, sn
        self.cizici.goruntu_ata(im, kutu_sifirla=True)
        self.cizici.kilit_ata(self.b_kilit.isChecked())
        self.cizici.varsayilan_kutu()
        self.yigin.setCurrentIndex(1)
        self.cizici.setFocus()
        self._yay()

    def _arka_sec(self, ad):
        self._arka = ad
        self._arka_gor()
        self._yay()

    def _arka_gor(self):
        self.b_ikinci.setVisible(self._arka == "ilgili_an_bulanik")
        self.ikinci_et.setVisible(self._arka == "ilgili_an_bulanik")
        self.ikinci_et.setText(f"{self._sn2:.1f} sn seçili".replace(".", ",") if self._sn2 is not None else "Henüz başka an seçilmedi (aynı kare kullanılır)")

    def sifirla(self):
        self._kare = None
        self._kare2, self._sn2 = None, None
        self._ikinci_modda = False
        self.yigin.setCurrentIndex(0)
        self._arka_gor()
        self._yay()

    def durum(self):
        return {"kutu": self.cizici.kutu() if self._kare is not None else None, "sn": self._sn, "arka": self._arka,
                "ilgili_sn": self._sn2 if self._arka == "ilgili_an_bulanik" else None, "kare": self._kare, "kare2": self._kare2}

    def _yay(self):
        self.degisti.emit(self.durum())

    def duraklat(self):
        self.oynatici.duraklat()

    def birak(self):
        self.oynatici.birak()
