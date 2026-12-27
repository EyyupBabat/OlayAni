"""YouTube kanal sayfası bileşenleri (tasarım v4.5): banner + avatar + sayılar, sekmeler, video/Shorts kartları, oynatma listeleri.
KanalSayfasi.ata(veri) · sinyaller: video_ac(dict) · kesit_sec() · kanal_ac() · baglantiyi_kes() · olaylara_git() · kuyruk_ac().
Ağ yok: kapaklar `depo_youtube.kapak_yolu` ile ayrı küçük iş parçacığı havuzunda gelir (en çok 2 iş), görünürken çizilir."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRect, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFontMetrics, QImage, QImageReader, QLinearGradient, QPainter, QPainterPath,
                           QPixmap)
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.avatar_gorsel import avatar_oku
from arayuz.ortak.bilesenler import Segment
from arayuz.ortak.bilesenler2 import BosDurum, Dugme, dugme_kilitle, etiket
from arayuz.ortak.ikon import piksel

ROZETLER = {"private": ("Gizli", "lock"), "unlisted": ("Listelenmemiş", "link"), "public": ("Herkese açık", "globe")}
SEKMELER = ["Ana sayfa", "Videolar", "Shorts", "Oynatma listeleri", "Analiz"]
BOSLUK = 12


# --------------------------------------------------------------------------- kapak yükleme (ayrı küçük havuz)
_HAVUZ = QThreadPool()
_HAVUZ.setMaxThreadCount(2)
_ONBELLEK: dict = {}            # anahtar -> QPixmap | None (None = denendi, yok)
_BEKLEYEN: dict = {}            # anahtar -> [KapakKutusu...]


class _Sinyal(QObject):
    bitti = Signal(str, object)


class _KapakIsi(QRunnable):
    def __init__(self, anahtar, video, sinyal):
        super().__init__()
        self.anahtar, self.video, self.sinyal = anahtar, video, sinyal

    def run(self):
        try:
            yol = Y.kapak_yolu(self.video)
        except Exception:       # noqa — kapak gelmezse yer tutucu kalır
            yol = None
        self.sinyal.bitti.emit(self.anahtar, yol)


_SINYAL = None


def _sinyal() -> _Sinyal:
    global _SINYAL
    if _SINYAL is None:
        _SINYAL = _Sinyal()
        _SINYAL.bitti.connect(_kapak_geldi)
    return _SINYAL


def _kapak_geldi(anahtar, yol):
    pm = QPixmap(str(yol)) if yol else None
    if pm is not None and pm.isNull():
        pm = None
    if pm is not None and max(pm.width(), pm.height()) > 720:
        pm = pm.scaled(720, 720, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if len(_ONBELLEK) > 300:
        _ONBELLEK.clear()
    _ONBELLEK[anahtar] = pm
    for k in _BEKLEYEN.pop(anahtar, []):
        try:
            k.pm_ata(pm)
        except RuntimeError:        # kutu bu arada silindi
            pass


def kapak_iste(kutu, video: dict):
    anahtar = str(video.get("id") or video.get("kucuk_resim_url") or video.get("yerel_yol") or "")
    if not anahtar:
        return
    if anahtar in _ONBELLEK:
        kutu.pm_ata(_ONBELLEK[anahtar])
        return
    ilk = anahtar not in _BEKLEYEN
    _BEKLEYEN.setdefault(anahtar, []).append(kutu)
    if ilk:
        _HAVUZ.start(_KapakIsi(anahtar, dict(video), _sinyal()))


# --------------------------------------------------------------------------- küçük parçalar
def iki_satir(metin: str, fm: QFontMetrics, w: int) -> list[str]:
    """Başlığı en çok 2 satıra böler; ikinci satır sığmazsa '…' ile biter."""
    kelimeler, satirlar, mevcut = (metin or "").split(), [], ""
    for i, k in enumerate(kelimeler):
        dene = (mevcut + " " + k).strip()
        if fm.horizontalAdvance(dene) <= w:
            mevcut = dene
            continue
        if not mevcut:                                  # tek kelime satırdan uzun
            mevcut = fm.elidedText(k, Qt.ElideRight, w)
            continue
        satirlar.append(mevcut)
        mevcut = k
        if len(satirlar) == 1:
            kalan = " ".join(kelimeler[i:])
            satirlar.append(fm.elidedText(kalan, Qt.ElideRight, w))
            return satirlar
    if mevcut:
        satirlar.append(mevcut)
    return satirlar[:2]


class KapakKutusu(QWidget):
    """Kapak: kırpılarak doldurur, yuvarlak köşe; sağ üstte gizlilik rozeti, solda yerel kopya işareti, üstüne gelince oynat simgesi."""
    def __init__(self, video: dict, rozet=True, parent=None):
        super().__init__(parent)
        self.video = video
        self._pm = None
        self._rozet = rozet
        self._ustte = False
        self.setAttribute(Qt.WA_Hover, True)
        kapak_iste(self, video)

    def pm_ata(self, pm):
        self._pm = pm
        self.update()

    def enterEvent(self, e):
        self._ustte = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._ustte = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        yol = QPainterPath()
        yol.addRoundedRect(r, T.R_KART, T.R_KART)
        p.setClipPath(yol)
        p.fillRect(r, QColor(T.KART))
        if self._pm is not None:
            hedef = self._pm.scaled(self.size() * self.devicePixelRatioF(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (hedef.width() / self.devicePixelRatioF() - r.width()) / 2
            y = (hedef.height() / self.devicePixelRatioF() - r.height()) / 2
            p.drawPixmap(QRectF(-x, -y, hedef.width() / self.devicePixelRatioF(), hedef.height() / self.devicePixelRatioF()).toRect(), hedef)
        else:
            ik = piksel("film", 32, T.YAZI2)
            p.drawPixmap(int(r.center().x() - ik.width() / ik.devicePixelRatio() / 2), int(r.center().y() - ik.height() / ik.devicePixelRatio() / 2), ik)
        if self._ustte:
            p.fillRect(r, QColor(0, 0, 0, 90))
            ik = piksel("play", 36, T.tok("metin1"))
            p.drawPixmap(int(r.center().x() - ik.width() / ik.devicePixelRatio() / 2), int(r.center().y() - ik.height() / ik.devicePixelRatio() / 2), ik)
        p.setClipping(False)
        if self._rozet:
            ad, ikon_ad = ROZETLER.get(self.video.get("gizlilik"), ("", ""))
            if ad:
                font = T.tip("kucuk")
                p.setFont(font)
                fm = QFontMetrics(font)
                metin = ad if self.width() >= 130 else ""
                w = 14 + 6 + (fm.horizontalAdvance(metin) + 4 if metin else 0) + 12
                kutu = QRectF(r.right() - w - 6, 6, w, 20)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 160))
                p.drawRoundedRect(kutu, 10, 10)
                ik = piksel(ikon_ad, 14, QColor(228, 231, 236).name() if self.video.get("gizlilik") == "private" else (QColor(95, 217, 138).name() if self.video.get("gizlilik") == "public" else QColor(141, 187, 255).name()))      # koyu cam üstünde: tema rengi değil sabit açık (açık temada kilit görünmüyordu)
                p.drawPixmap(int(kutu.left() + 6), int(kutu.top() + 3), ik)
                if metin:
                    p.setPen(QColor(255, 255, 255))
                    p.drawText(QRectF(kutu.left() + 24, kutu.top(), kutu.width() - 26, kutu.height()), Qt.AlignVCenter | Qt.AlignLeft, metin)
        if self.video.get("yerel_yol"):
            kutu = QRectF(6, 6, 22, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 160))
            p.drawRoundedRect(kutu, 10, 10)
            p.drawPixmap(int(kutu.left() + 4), int(kutu.top() + 3), piksel("film", 14, T.SARI))
        if self.video.get("tur") == "short" and self.video.get("short_kesin") is False:
            ad = "Short olabilir"
            font = T.tip("kucuk")
            p.setFont(font)
            fm = QFontMetrics(font)
            w = fm.horizontalAdvance(ad) + 14
            kutu = QRectF(6, r.bottom() - 26, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 160))
            p.drawRoundedRect(kutu, 10, 10)
            p.setPen(QColor(T.UYARI))
            p.drawText(kutu, Qt.AlignCenter, ad)


class _IkiSatirEtiketi(QWidget):
    def __init__(self, metin, parent=None):
        super().__init__(parent)
        self.metin = metin or "(başlıksız)"
        self.setToolTip(self.metin)
        self.setFont(T.tip("govde_k"))
        self.setFixedHeight(QFontMetrics(self.font()).lineSpacing() * 2 + 2)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(T.YAZI))
        fm = p.fontMetrics()
        for i, s in enumerate(iki_satir(self.metin, fm, max(10, self.width()))):
            p.drawText(0, fm.ascent() + i * fm.lineSpacing() + 1, s)


class VideoKarti(QFrame):
    ac = Signal(dict)

    def __init__(self, v: dict, dikey: bool, genislik: int, parent=None):
        super().__init__(parent)
        self.v = v
        self.setObjectName("VideoKarti")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"Video: {v.get('baslik') or 'başlıksız'}")
        self.setStyleSheet(f"QFrame#VideoKarti {{ background:transparent; border:none; }} QFrame#VideoKarti:focus {{ border:2px solid {T.SARI}; border-radius:{T.R_KART}px; }}")
        kapak_h = round(genislik * (16 / 9 if dikey else 9 / 16))
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(6)
        self.kapak = KapakKutusu(v)
        self.kapak.setFixedSize(genislik, kapak_h)
        self.kapak.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        l.addWidget(self.kapak)
        self.baslik = _IkiSatirEtiketi(v.get("baslik"))
        l.addWidget(self.baslik)
        izl = f"{Y.kisa_sayi(v.get('izlenme'))} izlenme"
        g = Y.goreli_tarih(v.get("tarih"))
        self.alt = QLabel(izl + (f" · {g}" if g and genislik >= 150 else ""))
        self.alt.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.YAZI2}; background:transparent;")
        self.alt.setFixedHeight(QFontMetrics(self.alt.font()).height() + 4)
        self.alt.setMinimumWidth(0)
        self.alt.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        l.addWidget(self.alt)
        self.setFixedWidth(genislik)
        self.setFixedHeight(kapak_h + 6 + self.baslik.height() + 6 + self.alt.height())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.ac.emit(self.v)
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.ac.emit(self.v)
        else:
            super().keyPressEvent(e)


class VideoIzgarasi(QWidget):
    """Kartları genişliğe göre sütunlara dizer. dikey: 9:16 (Shorts) ya da 16:9. satir_en_cok: Ana sayfa şeritleri için tek satır."""
    video_ac = Signal(dict)

    def __init__(self, dikey=True, satir_en_cok=None, parent=None):
        super().__init__(parent)
        self.dikey, self.satir_en_cok = dikey, satir_en_cok
        self.liste: list = []
        self._imza = None
        self._daha = 60
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setHorizontalSpacing(BOSLUK)
        self.g.setVerticalSpacing(16)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self.daha = Dugme("Daha fazla göster", "ikincil", "chevron-down", 36)
        self.daha.clicked.connect(self._daha_goster)
        self.daha.hide()
        self._kur_t = QTimer(self)
        self._kur_t.setSingleShot(True)
        self._kur_t.timeout.connect(self._kur)

    def ata(self, liste: list):
        yeni = list(liste)
        if [v.get("id") for v in yeni] != [v.get("id") for v in self.liste]:
            self._daha = 60
        self.liste = yeni
        self._kur()

    def _sutun(self):
        w = max(self.width(), 200)
        en_az = 150 if self.dikey else 250
        sinir = 8 if self.dikey else 5
        n = max(2, min(sinir, (w + BOSLUK) // (en_az + BOSLUK)))
        return n, (w - BOSLUK * (n - 1)) // n

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._kur_t.start(0)

    def _daha_goster(self):
        self._daha += 60
        self._imza = None
        self._kur()

    def _kur(self):
        if not self.isVisible() and self.width() <= 100:
            return
        n, cw = self._sutun()
        gorunen = self.liste[:n * self.satir_en_cok] if self.satir_en_cok else self.liste[:self._daha]
        imza = (n, cw, tuple(str(v.get("id")) + str(v.get("gizlilik")) + str(v.get("izlenme")) + str(v.get("yerel_yol")) for v in gorunen))
        if imza == self._imza:
            return
        self._imza = imza
        self.daha.setParent(None)
        while self.g.count():
            w = self.g.takeAt(0).widget()
            if w is not None and w is not self.daha:
                w.setParent(None)
                w.deleteLater()
        for i, v in enumerate(gorunen):
            k = VideoKarti(v, self.dikey, cw)
            k.ac.connect(self.video_ac)
            self.g.addWidget(k, i // n, i % n, Qt.AlignTop | Qt.AlignLeft)
        for c in range(n):
            self.g.setColumnStretch(c, 0)
        if not self.satir_en_cok and len(self.liste) > len(gorunen):
            self.g.addWidget(self.daha, (len(gorunen) + n - 1) // n, 0, 1, n, Qt.AlignCenter)
            self.daha.show()
        else:
            self.daha.hide()
        self.updateGeometry()


class _Bolum(QWidget):
    def __init__(self, baslik, ic: QWidget, sag: QWidget | None = None):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        h = QHBoxLayout()
        h.addWidget(etiket(baslik, "baslik2"))
        h.addStretch(1)
        if sag is not None:
            h.addWidget(sag)
        v.addLayout(h)
        v.addWidget(ic)


# --------------------------------------------------------------------------- sekme sayfaları
class VideoSekmesi(QWidget):
    """Videolar ya da Shorts: süzgeç çipleri (Tümü · Herkese açık · Gizli) + sıra + ızgara."""
    video_ac = Signal(dict)

    def __init__(self, tur: str):
        super().__init__()
        self.tur = tur
        self.hepsi: list = []
        self.suzgec, self.sira = 0, 0
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.cubuk = QWidget()
        h = QHBoxLayout(self.cubuk)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        self.s_suzgec = Segment(["Tümü", "Herkese açık", "Gizli"], 0)
        self.s_sira = Segment(["En yeni", "En çok izlenen"], 0)
        self.s_suzgec.secildi.connect(lambda i: (setattr(self, "suzgec", i), self._yaz()))
        self.s_sira.secildi.connect(lambda i: (setattr(self, "sira", i), self._yaz()))
        h.addWidget(self.s_suzgec)
        h.addStretch(1)
        h.addWidget(self.s_sira)
        v.addWidget(self.cubuk)
        self.izgara = VideoIzgarasi(dikey=(tur == "short"))
        self.izgara.video_ac.connect(self.video_ac)
        v.addWidget(self.izgara)
        ad = "Shorts" if tur == "short" else "uzun video"
        self.bos = BosDurum("film", f"Henüz {ad} yok." if tur != "short" else "Henüz Short yok.", "Yüklenince burada görünür. Gizli ve listelenmemiş videolar da burada listelenir.")
        self.suz_bos = BosDurum("search", "Bu süzgeçle video yok.", "Üstten 'Tümü'nü seçebilirsin.")
        v.addWidget(self.bos)
        v.addWidget(self.suz_bos)
        v.addStretch(1)

    def ata(self, videolar: list):
        self.hepsi = [x for x in videolar if (x.get("tur") == "short") == (self.tur == "short")]
        self._yaz()

    def _yaz(self):
        liste = self.hepsi
        if self.suzgec == 1:
            liste = [x for x in liste if x.get("gizlilik") == "public"]
        elif self.suzgec == 2:
            liste = [x for x in liste if x.get("gizlilik") == "private"]
        if self.sira == 1:
            liste = sorted(liste, key=lambda x: -(x.get("izlenme") or 0))
        self.cubuk.setVisible(bool(self.hepsi))
        self.bos.setVisible(not self.hepsi)
        self.suz_bos.setVisible(bool(self.hepsi) and not liste)
        self.izgara.setVisible(bool(liste))
        self.izgara.ata(liste)


class ListeKartlari(QWidget):
    """Oynatma listeleri: kapak + ad + video sayısı. Tıklayınca liste_ac(dict) (içindeki videolar program içinde açılır)."""
    liste_ac = Signal(dict)

    def __init__(self):
        super().__init__()
        self.g = QGridLayout(self)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setSpacing(16)
        self.bos = BosDurum("list-video", "Henüz oynatma listesi yok.", "Listeyi YouTube'dan oluştur; burada görünür. Yükleme formundan videoyu listeye ekleyebilirsin.")
        self.liste: list = []
        self._imza = None
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self._kur_t = QTimer(self)
        self._kur_t.setSingleShot(True)
        self._kur_t.timeout.connect(self._kur)

    def ata(self, liste: list):
        self.liste = list(liste)
        self._kur()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._kur_t.start(0)

    def _kur(self):
        n = max(1, min(4, (max(self.width(), 200) + 16) // 256))
        imza = (n, tuple(str(x.get("id")) + str(x.get("video_sayisi")) for x in self.liste))
        if imza == self._imza:
            return
        self._imza = imza
        while self.g.count():
            w = self.g.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not self.liste:
            self.g.addWidget(self.bos, 0, 0)
            return
        cw = (max(self.width(), 200) - 16 * (n - 1)) // n
        for i, x in enumerate(self.liste):
            k = QFrame()
            k.setObjectName("Kart")
            k.setCursor(Qt.PointingHandCursor)
            k.setFixedWidth(cw)
            l = QVBoxLayout(k)
            l.setContentsMargins(10, 10, 10, 10)
            l.setSpacing(6)
            kap = KapakKutusu({"id": "pl_" + str(x.get("id")), "kucuk_resim_url": x.get("kucuk_resim_url")}, rozet=False)
            kap.setFixedSize(cw - 20, round((cw - 20) * 9 / 16))
            l.addWidget(kap)
            l.addWidget(_IkiSatirEtiketi(x.get("baslik")))
            l.addWidget(etiket(f"{x.get('video_sayisi', 0)} video", "kucuk", T.YAZI2))
            k.mouseReleaseEvent = (lambda e, x=x: self.liste_ac.emit(x))
            self.g.addWidget(k, i // n, i % n, Qt.AlignTop | Qt.AlignLeft)


class ListeIci(QWidget):
    """Bir oynatma listesinin videoları (Shorts/Video kartlarıyla aynı). geri() → liste kartlarına dön."""
    geri = Signal()
    video_ac = Signal(dict)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        h = QHBoxLayout()
        b = dugme_kilitle(Dugme("Listeler", "hayalet", "chevron-left", 36))
        b.clicked.connect(self.geri)
        h.addWidget(b)
        self.baslik = etiket("", "baslik2")
        h.addWidget(self.baslik, 1)
        self.b_yt = dugme_kilitle(Dugme("YouTube'da aç", "ikincil", "external-link", 36))
        self.b_yt.clicked.connect(lambda: self._url and QDesktopServices.openUrl(QUrl(self._url)))
        h.addWidget(self.b_yt)
        v.addLayout(h)
        self.izgara = VideoIzgarasi(True)
        self.izgara.video_ac.connect(self.video_ac)
        v.addWidget(self.izgara)
        self.bos = BosDurum("list-video", "Bu listede video yok.", "Videoyu yükleme formundan listeye ekleyebilirsin.")
        self.hata = BosDurum("wifi-off", "Liste okunamadı.", "İnternetini kontrol edip tekrar dene.")
        for w in (self.bos, self.hata):
            w.hide()
            v.addWidget(w)
        self.yuk = etiket("Liste yükleniyor…", "govde", T.YAZI2)
        v.addWidget(self.yuk)
        self._url = ""
        self._token = 0

    def ac(self, liste: dict):
        from arayuz import depo_f2 as D
        self._url = liste.get("url") or ""
        self.baslik.setText(liste.get("baslik") or "Oynatma listesi")
        self.b_yt.setVisible(bool(self._url))
        self.izgara.hide(); self.bos.hide(); self.hata.hide(); self.yuk.show()
        self._token += 1
        t = self._token

        def ok(r):
            if t != self._token:
                return
            self.yuk.hide()
            l = list((r or {}).get("liste") or [])
            self.hata.setVisible(not l and bool((r or {}).get("hata")))
            self.bos.setVisible(not l and not (r or {}).get("hata"))
            self.izgara.setVisible(bool(l))
            self.izgara.ata(l)

        def hata(e):
            if t == self._token:
                self.yuk.hide(); self.hata.show()
        D.arka(Y.liste_videolari, liste.get("id"), False, ok=ok, hata=hata)


class AnaSayfa(QWidget):
    video_ac = Signal(dict)
    olaylara_git = Signal()
    kuyruk_ac = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(24)
        self.son = VideoIzgarasi(True, 1)
        self.cok = VideoIzgarasi(True, 1)
        for i in (self.son, self.cok):
            i.video_ac.connect(self.video_ac)
        self.b_son = _Bolum("Son yüklenenler", self.son)
        self.b_cok = _Bolum("En çok izlenen", self.cok)
        v.addWidget(self.b_son)
        v.addWidget(self.b_cok)
        self.kuyruk_satiri = QFrame()
        self.kuyruk_satiri.setObjectName("Kart")
        h = QHBoxLayout(self.kuyruk_satiri)
        h.setContentsMargins(16, 10, 16, 10)
        self.kuyruk_et = etiket("", "govde", T.YAZI, kelime=True)
        h.addWidget(self.kuyruk_et, 1)
        b = dugme_kilitle(Dugme("Kuyruğu aç", "ikincil", "upload", 36))
        b.clicked.connect(self.kuyruk_ac)
        h.addWidget(b)
        v.addWidget(self.kuyruk_satiri)
        self.bos = BosDurum("upload", "Kanalında henüz video yok.", "İlk videonu Edit Konsolu'ndan yükle: bir olayın detayında 'Editle'ye bas.", ("Olaylara git", lambda: self.olaylara_git.emit()))
        v.addWidget(self.bos)
        v.addStretch(1)

    def ata(self, videolar: list, kuyruk_sayisi: int):
        var = bool(videolar)
        self.b_son.setVisible(var)
        self.b_cok.setVisible(var)
        self.bos.setVisible(not var)
        self.son.ata(videolar)
        self.cok.ata(sorted(videolar, key=lambda x: -(x.get("izlenme") or 0)))
        self.kuyruk_satiri.setVisible(kuyruk_sayisi > 0)
        self.kuyruk_et.setText(f"Yükleme kuyruğunda {kuyruk_sayisi} video var.")


# --------------------------------------------------------------------------- başlık
BANNER_ORAN = 6.2            # YouTube masaüstü kanal başlığı: 2560x1440 kaynağın ortadaki ~2560x423 şeridi (genişlik/yükseklik)


def banner_oku(yol):
    """Banner'ı ORİJİNAL boyutunda okur (küçültme yok; avatar_oku 512 px'e indirip bulanıklaştırırdı). Yok/okunamaz -> None."""
    if not yol:
        return None
    try:
        mt = Path(yol).stat().st_mtime
    except Exception:       # noqa
        return None
    o = _BANNER_ONB.get(yol)
    if o is not None and o[0] == mt:
        return o[1]
    r = QImageReader(str(yol))
    r.setAutoTransform(True)
    img = r.read()
    if img.isNull():
        try:
            from PIL import Image
            with Image.open(yol) as im:
                im = im.convert("RGBA")
                img = QImage(im.tobytes("raw", "RGBA"), im.width, im.height, QImage.Format_RGBA8888).copy()
        except Exception:       # noqa
            img = QImage()
    img = None if img.isNull() else img
    _BANNER_ONB.clear()                 # tek banner tutulur (bellek)
    _BANNER_ONB[yol] = (mt, img)
    return img


_BANNER_ONB: dict = {}


class _Banner(QWidget):
    """YouTube kanal başlığı gibi: tam genişlik, ~6,2:1, yuvarlak köşe; görsel oranı bozulmadan ölçeklenip ortadan kırpılır (cover)."""

    def __init__(self):
        super().__init__()
        self._img = None
        self._yol = None
        self._onb = None            # (genişlik_px, yükseklik_px) -> hazır, kırpılmış QPixmap
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def yol_ata(self, yol):
        if yol != self._yol:
            self._yol = yol
            self._img = banner_oku(yol) if yol else None
            self._onb = None
            self.update()

    def _hazir(self):
        dpr = self.devicePixelRatioF()
        w, h = round(self.width() * dpr), round(self.height() * dpr)
        if self._onb is not None and self._onb[0] == (w, h):
            return self._onb[1]
        if self._img is None or w < 2 or h < 2:
            return None
        olcekli = self._img.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        kes = olcekli.copy((olcekli.width() - w) // 2, (olcekli.height() - h) // 2, w, h)
        pm = QPixmap.fromImage(kes)
        pm.setDevicePixelRatio(dpr)
        self._onb = ((w, h), pm)
        return pm

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        yol = QPainterPath()
        yol.addRoundedRect(r, 14, 14)
        p.setClipPath(yol)
        pm = self._hazir()
        if pm is not None:
            p.drawPixmap(0, 0, pm)
        else:
            p.fillRect(r, QColor(T.tok("yuzey2")))
            ik = piksel("images", 32, T.tok("metin3"))
            d = ik.devicePixelRatio()
            p.drawPixmap(int(r.center().x() - ik.width() / d / 2), int(r.center().y() - ik.height() / d / 2), ik)      # boş gri kutu yerine "kanal başlığı yok" simgesi


class _Avatar(QWidget):
    def __init__(self, boyut=72):
        super().__init__()
        self.setFixedSize(boyut, boyut)
        self._pm = None
        self._ad = ""

    def ata(self, yol, ad):
        self._pm = avatar_oku(yol) if yol else None
        self._ad = (ad or "?").strip()[:1].upper() or "?"
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        yol = QPainterPath()
        yol.addEllipse(r)
        p.setClipPath(yol)
        if self._pm is not None:
            h = self._pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(int((self.width() - h.width()) / 2), int((self.height() - h.height()) / 2), h)
        else:
            p.fillRect(r, QColor(T.MARKA))
            p.setPen(QColor(255, 255, 255))          # marka zemini her temada koyu/canlı: beyaz harf
            p.setFont(T.tip("baslik1"))
            p.drawText(r, Qt.AlignCenter, self._ad)
        p.setClipping(False)
        p.setPen(QColor(T.CIZGI_GUCLU))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(r)


class KanalBasligi(QWidget):
    kanal_ac = Signal()
    baglantiyi_kes = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.banner = _Banner()
        v.addWidget(self.banner)
        self.satir = QGridLayout()
        self.satir.setContentsMargins(0, 0, 0, 0)
        self.satir.setHorizontalSpacing(16)
        self.satir.setVerticalSpacing(8)
        self.avatar = _Avatar(128)
        self.satir.addWidget(self.avatar, 0, 0, Qt.AlignTop)
        kol = QVBoxLayout()
        kol.setSpacing(2)
        self.ad = etiket("", "sayi_xl")
        self.ad.setStyleSheet(self.ad.styleSheet() + " font-weight:600;")
        self.ad.setMinimumWidth(0)
        self.ad.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.handle = etiket("", "govde", T.YAZI2)
        self.sayilar = etiket("", "kucuk", T.YAZI2, kelime=True)
        kol.addWidget(self.ad)
        kol.addWidget(self.handle)
        kol.addWidget(self.sayilar)
        self.satir.addLayout(kol, 0, 1)
        self.satir.setColumnStretch(1, 1)
        self.dugmeler = QWidget()
        dh = QHBoxLayout(self.dugmeler)
        dh.setContentsMargins(0, 0, 0, 0)
        dh.setSpacing(8)
        self.b_kanal = dugme_kilitle(Dugme("Kanalı aç", "ikincil", "external-link", 36))
        self.b_kanal.clicked.connect(self.kanal_ac)
        self.b_ayril = dugme_kilitle(Dugme("Ayrıl", "hayalet", "chevron-down", 36))
        self.b_ayril.clicked.connect(self._menu)
        dh.addWidget(self.b_kanal)
        dh.addWidget(self.b_ayril)
        self.satir.addWidget(self.dugmeler, 0, 2, Qt.AlignTop)
        v.addLayout(self.satir)
        self._dar = None
        self._ayrilabilir = True
        self.uyum(1000)

    def _menu(self):
        m = QMenu(self)
        m.addAction("Bağlantıyı kes…", self.baglantiyi_kes.emit)
        m.exec(self.b_ayril.mapToGlobal(self.b_ayril.rect().bottomLeft()))

    def uyum(self, w: int):
        dar = w < 760
        xs = w < 620
        self.banner.setVisible(not xs)
        self.banner.setFixedHeight(max(1, round(w / BANNER_ORAN)))
        av = 64 if xs else (96 if dar else 128)             # YouTube masaüstünde 160 px; burada sayfa yan menüyle paylaşıldığı için 128
        self.avatar.setFixedSize(av, av)
        if dar != self._dar:
            self._dar = dar
            self.satir.removeWidget(self.dugmeler)
            if dar:
                self.satir.addWidget(self.dugmeler, 1, 0, 1, 3, Qt.AlignLeft)
            else:
                self.satir.addWidget(self.dugmeler, 0, 2, Qt.AlignTop)

    def ata(self, k: dict, ayrilabilir=True):
        ad = k.get("ad") or "Kanal"
        self.ad.setText(ad)
        self.handle.setText(k.get("handle") or "")
        self.banner.yol_ata(k.get("banner_yol"))
        self.avatar.ata(k.get("avatar_yol"), ad)
        abone = "Abone sayısı gizli" if k.get("abone_gizli") else f"{Y.kisa_sayi(k.get('abone'))} abone"
        self.sayilar.setText(f"{abone} · {Y.sayi(k.get('video_sayisi'))} video · {Y.kisa_sayi(k.get('izlenme'))} izlenme")
        self.b_kanal.setEnabled(bool(k.get("kanal_id")))
        self.b_ayril.setVisible(ayrilabilir)


class SekmeSeridi(QWidget):
    secildi = Signal(int)
    kesit_sec = Signal()

    def __init__(self, adlar=SEKMELER):
        super().__init__()
        self.setFixedHeight(48)
        self.setObjectName("SekmeSeridi")
        self.setStyleSheet(f"QWidget#SekmeSeridi {{ border-bottom:1px solid {T.CIZGI}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.kaydir = QScrollArea()
        self.kaydir.setWidgetResizable(True)
        self.kaydir.setFrameShape(QFrame.NoFrame)
        self.kaydir.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydir.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydir.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; border:none; }")
        ic = QWidget()
        ih = QHBoxLayout(ic)
        ih.setContentsMargins(0, 0, 0, 0)
        ih.setSpacing(4)
        self.d = []
        for i, a in enumerate(adlar):
            b = QPushButton(a)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.StrongFocus)
            b.setFixedHeight(47)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(a) + 32)
            b.setStyleSheet(f"QPushButton {{ border:none; border-bottom:2px solid transparent; background:transparent; color:{T.YAZI2}; font-weight:600; padding:0 14px; border-radius:0; }}"
                            f"QPushButton:hover {{ color:{T.YAZI}; }} QPushButton:checked {{ color:{T.YAZI}; border-bottom:2px solid {T.SARI}; }}"
                            f"QPushButton:focus {{ color:{T.YAZI}; }}")
            b.clicked.connect(lambda _=False, i=i: self.sec(i))
            b.installEventFilter(self)
            ih.addWidget(b)
            self.d.append(b)
        ih.addStretch(1)
        self.kaydir.setWidget(ic)
        h.addWidget(self.kaydir, 1)
        self.b_kesit = dugme_kilitle(Dugme("Kesit seç", "ikincil", "plus", 36))
        self.b_kesit.clicked.connect(self.kesit_sec)
        h.addWidget(self.b_kesit)
        self.i = 0
        self.sec(0, yay=False)

    def eventFilter(self, o, e):
        if e.type() == e.Type.KeyPress and o in self.d and e.key() in (Qt.Key_Left, Qt.Key_Right):
            i = self.d.index(o) + (1 if e.key() == Qt.Key_Right else -1)
            if 0 <= i < len(self.d):
                self.sec(i)
                self.d[i].setFocus()
            return True
        return super().eventFilter(o, e)

    def sec(self, i, yay=True):
        for k, b in enumerate(self.d):
            b.setChecked(k == i)
        self.i = i
        self.kaydir.ensureWidgetVisible(self.d[i])
        if yay:
            self.secildi.emit(i)

    def uyum(self, w):
        self.b_kesit.metin_ata("" if w < 620 else "Kesit seç")
        if w < 620:
            self.b_kesit.setFixedWidth(36)
            self.b_kesit.setToolTip("Kesit seç")
        else:
            self.b_kesit.setMinimumWidth(0)
            self.b_kesit.setMaximumWidth(16777215)


# --------------------------------------------------------------------------- bütün sayfa
class KanalSayfasi(QWidget):
    video_ac = Signal(dict)
    kesit_sec = Signal()
    kanal_ac = Signal()
    baglantiyi_kes = Signal()
    olaylara_git = Signal()
    kuyruk_ac = Signal()
    izin_ver = Signal()

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)
        self.baslik = KanalBasligi()
        self.baslik.kanal_ac.connect(self.kanal_ac)
        self.baslik.baglantiyi_kes.connect(self.baglantiyi_kes)
        v.addWidget(self.baslik)
        self.sekmeler = SekmeSeridi()
        self.sekmeler.kesit_sec.connect(self.kesit_sec)
        self.sekmeler.secildi.connect(self._sayfa)
        v.addWidget(self.sekmeler)
        self.not_et = etiket("", "kucuk", T.YAZI2)
        self.not_et.hide()
        v.addWidget(self.not_et)
        from arayuz.ekranlar.youtube_analiz import AnalizSayfasi
        self.ana = AnaSayfa()
        self.videolar = VideoSekmesi("video")
        self.shorts = VideoSekmesi("short")
        self.listeler = ListeKartlari()
        self.liste_ici = ListeIci()
        self.liste_ici.hide()
        self.listeler.liste_ac.connect(self._liste_ac)
        self.liste_ici.geri.connect(self._liste_kapat)
        self.liste_ici.video_ac.connect(self.video_ac)
        self.analiz = AnalizSayfasi()
        self.sayfalar = [self.ana, self.videolar, self.shorts, self.listeler, self.analiz]
        for w in (self.ana, self.videolar, self.shorts):
            w.video_ac.connect(self.video_ac)
        self.ana.olaylara_git.connect(self.olaylara_git)
        self.ana.kuyruk_ac.connect(self.kuyruk_ac)
        self.analiz.video_ac.connect(self.video_ac)
        self.analiz.izin_ver.connect(self.izin_ver)
        for w in self.sayfalar:
            v.addWidget(w)
        v.addWidget(self.liste_ici)
        v.addStretch(1)
        self.veri: dict = {}
        self._sayfa(0)

    def _liste_ac(self, x):
        self.listeler.hide()
        self.liste_ici.show()
        self.liste_ici.ac(x)

    def _liste_kapat(self):
        self.liste_ici.hide()
        self.listeler.show()

    def _sayfa(self, i):
        self.liste_ici.hide()
        for k, w in enumerate(self.sayfalar):
            w.setVisible(k == i)
        self.analiz.gorunur_ata(i == 4)
        if i in (1, 2, 3):
            for x in self.findChildren(VideoIzgarasi):
                x._kur_t.start(0)
            self.listeler._kur_t.start(0)

    def uyum(self, w: int):
        self.baslik.uyum(w)
        self.sekmeler.uyum(w)

    def ata(self, veri: dict, kuyruk_sayisi=0, ayrilabilir=True):
        self.veri = veri
        k = veri.get("kanal") or {}
        vl = veri.get("videolar") or {}
        ls = veri.get("listeler") or {}
        self.baslik.ata(k, ayrilabilir)
        liste = list(vl.get("liste") or [])
        self.ana.ata(liste, kuyruk_sayisi)
        self.videolar.ata(liste)
        self.shorts.ata(liste)
        self.listeler.ata(list(ls.get("liste") or []))
        self.analiz.videolari_ata(liste)
        n = Y.guncelleme_notu(k, vl, ls)
        self.not_et.setText(n)
        self.not_et.setVisible(bool(n))

    def kanal_video_say(self) -> int:
        return len((self.veri.get("videolar") or {}).get("liste") or [])

    def sayfa_sec(self, i):
        self.sekmeler.sec(i)

    def birak(self):
        self.analiz.gorunur_ata(False)
