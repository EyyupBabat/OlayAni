"""F1 ortak bileşenleri (docs/tasarim.md §3). F2 de bunları kullanır; burada değişiklik gerekiyorsa frontend-1'e iletin.
İçerik: ikon_etiketi, Dugme, Rozet, Kart, SayacKutusu, Cip, Segment, Avatar, Ayirac, NickRenkli, RozetSimgesi, EmotePili,
ChatSatiri (ölçü+çizim motoru), ChatAkisi, HizGrafigi, Sayfa (sayfa tabanı), Elide, Iskelet0 (basit iskelet)."""
import re
import time
from collections import deque
import shiboken6
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QEasingCurve, QModelIndex, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
                            QSize, Qt, QTimer, Signal, Property)
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap,
                           QTransform, QLinearGradient, QKeySequence)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QListView,
                               QMenu, QPushButton, QScrollArea, QSizePolicy, QStyledItemDelegate, QToolTip, QVBoxLayout, QWidget)

from . import tema as T
from .ikon import ikon, piksel, rozet_piksel
from .gorunur import Ertele
from . import bicim as B


# =============================================================== küçük yardımcılar
class IkonEtiketi(QLabel):
    """Tek renkli çizgi ikon; renk belirteçse (ya da aktif modda bir belirteç rengiyse) tema değişince kendini yeniler."""
    def __init__(self, ad, boyut=16, renk=None, parent=None):
        super().__init__(parent); self.setFixedSize(boyut, boyut); self._ad, self._b = ad, boyut
        self._tok = (renk if renk in T._T else T.ad_bul(renk)) if renk else "metin2"
        self._hex = None if self._tok else renk
        self._boya(); T.temaDegisti.connect(self._boya)
    def ikon_ata(self, ad): self._ad = ad; self._boya()
    def _boya(self, *_):
        self.setPixmap(piksel(self._ad, self._b, T.tok(self._tok) if self._tok else self._hex))

def ikon_etiketi(ad, boyut=16, renk=None):
    return IkonEtiketi(ad, boyut, renk)

class Elide(QLabel):
    """Tek satır, sonu '…', kesilince tam metin tooltip'te. `orta=True` ise ortası kesilir (adres/yol)."""
    def __init__(self, metin="", orta=False, parent=None):
        super().__init__(parent); self._m = metin; self._orta = orta
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.setMinimumWidth(0)
        self.metin_ata(metin)
    def metin_ata(self, m):
        self._m = str(m or ""); self._yenile()
    def metin(self): return self._m
    def _yenile(self):
        w = max(0, self.width())
        e = self.fontMetrics().elidedText(self._m, Qt.ElideMiddle if self._orta else Qt.ElideRight, w)
        QLabel.setText(self, e); self.setToolTip(self._m if e != self._m else "")
    def resizeEvent(self, ev): super().resizeEvent(ev); self._yenile()
    def sizeHint(self): return QSize(min(self.fontMetrics().horizontalAdvance(self._m) + 2, 600), self.fontMetrics().height() + 2)

def etiket(metin="", tip="govde", renk=None, elide=False, orta=False):
    l = Elide(metin, orta) if elide else QLabel(metin)
    l.setStyleSheet(f"color:{renk or T.tok('metin1')}; {T.tip_qss(tip)}" + (" letter-spacing:0.4px;" if tip in ("mikro", "etiket") else ""))
    return l

class Ayirac(QFrame):
    def __init__(self, dikey=False, parent=None):
        super().__init__(parent); self.setObjectName("Ayirac")
        if dikey: self.setFixedWidth(1)
        else: self.setFixedHeight(1)


# =============================================================== Dugme
class Dugme(QPushButton):
    """Dugme(metin, tur='ikincil'|'birincil'|'metin'|'hayalet'|'tehlike', ikon='play', boyut=36|40|48). Asla metinden küçülmez.
    Sadece ikonlu: Dugme('', ikon='copy', ipucu='Kopyala'). yukleniyor(True/False)."""
    def __init__(self, metin="", tur="ikincil", ikon=None, boyut=40, ipucu=None, parent=None):
        super().__init__(metin, parent)
        if tur == "birincil" and metin: boyut = {32: 36, 36: 40, 40: 44}.get(boyut, boyut)      # ana eylem: dokunma alanı 44-52 px (dar satırda 36-40)
        self._tur, self._ikon, self._metin = tur, ikon, metin
        self.setProperty("tur", tur); self.setProperty("boyut", str(boyut))
        self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(boyut); T.temaDegisti.connect(lambda *_: self._ikonu_kur() if shiboken6.isValid(self) else None)
        if not metin: self.setProperty("ikonlu", True); self.setFixedWidth(boyut)
        if ipucu: self.setToolTip(ipucu); self.setAccessibleName(ipucu)
        self._spin = None; self._aci = 0
        self._ikonu_kur(); self._sabitle()
    def _renk(self):
        return T.tok("vurgu_ustu") if self._tur == "birincil" else (T.tok("hata") if self._tur == "tehlike" else (T.tok("vurgu_metin") if self._tur == "metin" else T.tok("metin1")))
    def _ikonu_kur(self, ad=None, aci=0):
        ad = ad or self._ikon
        if not ad: return
        pm = piksel(ad, 18, self._renk())
        if aci: pm = pm.transformed(QTransform().rotate(aci), Qt.SmoothTransformation)
        if self._metin and not pm.isNull():                  # simge ile yazı arasına 6 px boşluk
            o = pm.devicePixelRatio(); b = QPixmap(int(24 * o), int(18 * o)); b.setDevicePixelRatio(o); b.fill(Qt.transparent)
            r = QPainter(b); r.drawPixmap(QPointF((18 - pm.width() / o) / 2, (18 - pm.height() / o) / 2), pm); r.end(); pm = b
        self.setIcon(pm); self.setIconSize(QSize(24 if self._metin else 18, 18))
    def _sabitle(self):
        if self.text():
            f = T.font(15 if str(self.property("boyut")) == "48" else 14, 600 if self._tur == "birincil" else 500)       # QSS'teki yazı ağırlığıyla ölç
            w = QFontMetrics(f).horizontalAdvance(self.text()) + (36 if self._ikon else 0) + 36
            self.setMinimumWidth(w)
    def metin_ata(self, m):
        self._metin = m; self.setText(m)
        if m and self.property("ikonlu"):                 # başta yalnız ikonluydu (sabit genişlik): metin gelince genişleyebilsin
            self.setProperty("ikonlu", False); self.setMaximumWidth(16777215); self.setMinimumWidth(0)
            self.style().unpolish(self); self.style().polish(self)
        self._ikonu_kur(); self._sabitle()
    def ikon_ata(self, ad):
        self._ikon = ad; self._ikonu_kur()
    def yukleniyor(self, acik=True):
        if acik and self._spin is None:
            self.setEnabled(False); self._onceki = self.text()
            self.setText((self._onceki + "…") if self._onceki else "")
            self._spin = QTimer(self); self._spin.timeout.connect(self._don); self._spin.start(60)
        elif not acik and self._spin is not None:
            self._spin.stop(); self._spin.deleteLater(); self._spin = None
            self.setText(self._onceki); self.setEnabled(True); self._ikonu_kur()
    def _don(self):
        self._aci = (self._aci + 30) % 360; self._ikonu_kur("loader-2", self._aci)


# =============================================================== Rozet
def _rozet_tablo():
    """tur -> (ikon|None, renk, zemin, çerçeve). v5.4: renk yalnız basari/uyari/hata/vurgu_metin (+ nötr metin2); hap yok."""
    n = T.tok("metin2"); sil = T.rgba("metin3", .16)
    return {
        "canli": (None, T.tok("canli"), T.rgba("canli", .14), None), "cevrimdisi": (None, n, sil, None), "kapali": (None, n, sil, None),
        "sessiz": ("alert-triangle", T.tok("uyari"), "transparent", T.rgba("uyari", .45)),
        "acilis": (None, T.tok("vurgu_metin"), T.rgba("vurgu", .14), None),
        "hata": ("alert-circle", T.tok("hata"), T.rgba("hata", .14), T.rgba("hata", .45)),
        "baglanti_yok": ("wifi-off", T.tok("hata"), T.rgba("hata", .14), T.rgba("hata", .45)),
        "bilgi": ("info", n, sil, None), "sari": (None, T.tok("vurgu_metin"), T.rgba("vurgu", .14), None),
        "gercek": ("check", T.tok("basari"), T.rgba("basari", .14), None), "sahte": ("x", T.tok("hata"), T.rgba("hata", .14), None),
        "uyari": ("alert-triangle", T.tok("uyari"), T.rgba("uyari", .14), T.rgba("uyari", .45))}


def _cumle(m):
    """'CANLI' -> 'Canlı' (Türkçe I/İ kuralıyla; v5: büyük harf etiket yok). Zaten küçük/karışık yazılmış metne dokunmaz."""
    m = str(m)
    if len(m) > 1 and m.isupper():
        m = m.replace("I", "ı").replace("İ", "i").lower()
        m = {"i": "İ", "ı": "I"}.get(m[:1], m[:1].upper()) + m[1:]
    return m


def _q(c):
    """'#RRGGBB' ya da 'rgba(r,g,b,a)' metni -> QColor."""
    if isinstance(c, str) and c.startswith("rgba("):
        r, g, b, a = [int(x) for x in c[5:-1].split(",")]; return QColor(r, g, b, a)
    return QColor(c)


class Rozet(QWidget):
    """Rozet('Canlı', 'canli') — 24 px, 6 köşe (v5): nokta/ikon + büyük harf mikro yazı. tur: canli cevrimdisi sessiz acilis hata
    baglanti_yok bilgi sari gercek sahte uyari kapali. ayarla(metin, tur) ile değiştirilir."""
    def __init__(self, metin="", tur="bilgi", parent=None):
        super().__init__(parent); self._m = _cumle(metin); self._tur = tur; self._n = 1.0; T.temaDegisti.connect(lambda *_: self.update())
        self.setFixedHeight(24); self._anim = None; self._kur()
    def _kur(self):
        if self._anim is None:
            self._anim = QTimer(self); self._anim.setInterval(100); self._anim.timeout.connect(self._nabiz_adim)
        self._nabiz_ac_kapat()
        f = T.tip("kucuk"); f.setWeight(QFont.Weight(500)); self._f = f
        w = QFontMetrics(f).horizontalAdvance(self._m) + 12 + 16 + 8
        self.setFixedWidth(max(int(w), getattr(self, "_yuva", 0))); self.update()
    def resim_ustu(self, a=True):
        """Resmin üstüne konan rozet: arkası dolu yüzey (resim ne olursa olsun okunur)."""
        self._resim = bool(a); self.update()
    def yuva_ata(self, metinler):
        """Genişlik bu metinlerin en genişine sabitlenir: durum değişince yanındakiler oynamaz."""
        self._yuva = max(int(QFontMetrics(self._f).horizontalAdvance(_cumle(m)) + 36) for m in metinler); self._kur()
    def _nabiz_ac_kapat(self):
        # nabız yalnız rozet gerçekten görünürken (sayfa/pencere gizliyken değil) ve en çok 10 fps
        ac = self._tur in ("canli", "acilis") and self.isVisible()
        if ac and not self._anim.isActive(): self._anim.start()
        elif not ac: self._anim.stop(); self._set_n(1.0) if self._n != 1.0 else None
    def _nabiz_adim(self):
        if not self.isVisible(): self._anim.stop(); return
        if self.window().isMinimized(): return          # küçültülmüşken çizim yok (zamanlayıcı yalnız uyanır)
        import math
        self._set_n(.775 + .225 * math.cos(2 * math.pi * (time.monotonic() % 1.0)))
    def showEvent(self, e): super().showEvent(e); self._nabiz_ac_kapat()
    def hideEvent(self, e): super().hideEvent(e); self._anim.stop()
    def ayarla(self, metin, tur=None):
        yeni_m = _cumle(metin); yeni_t = tur or self._tur
        if yeni_m == self._m and yeni_t == self._tur: return
        self._m = yeni_m; self._tur = yeni_t; self._kur()
    def _get_n(self): return self._n
    def _set_n(self, v): self._n = v; self.update()
    nabiz = Property(float, _get_n, _set_n)
    def paintEvent(self, e):
        T_ = _rozet_tablo(); ik, renk, zemin, cerceve = T_.get(self._tur, T_["bilgi"])
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(.5, .5, self.width() - 1, self.height() - 1)
        if getattr(self, "_resim", False):
            p.setPen(Qt.NoPen); p.setBrush(T.renk_a("yuzey1", .9)); p.drawRoundedRect(r, T.R_KUCUK, T.R_KUCUK)
            if self._tur in ("cevrimdisi", "kapali", "bilgi"): renk = T.tok("metin1")
        p.setPen(QPen(_q(cerceve), 1) if cerceve else Qt.NoPen); p.setBrush(_q(zemin) if zemin != "transparent" else Qt.NoBrush)
        p.drawRoundedRect(r, T.R_KUCUK, T.R_KUCUK)
        x = 9
        if ik:
            p.drawPixmap(x, 5, piksel(ik, 14, renk)); x += 19
        else:
            c = QColor(renk); c.setAlphaF(self._n); p.setPen(Qt.NoPen); p.setBrush(c); p.drawEllipse(QPointF(x + 3, 12), 3.5, 3.5); x += 12
        p.setPen(QColor(renk)); p.setFont(self._f)
        p.drawText(QRectF(x, 0, self.width() - x - 6, 24), Qt.AlignVCenter | Qt.AlignLeft, self._m)


# =============================================================== Kart / SayacKutusu / Cip / Segment / Avatar
class Kart(QFrame):
    """Kart(tiklanabilir=False). Tıklanırsa `tiklandi` sinyali. canli_cerceve(True): yeşil çerçeve."""
    tiklandi = Signal()
    def __init__(self, tiklanabilir=False, parent=None):
        super().__init__(parent); self.setObjectName("Kart"); self._t = tiklanabilir
        self.setProperty("tiklanabilir", tiklanabilir)
        if tiklanabilir: self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.StrongFocus)
    def canli_cerceve(self, a):
        self.setProperty("canli", a); self.style().unpolish(self); self.style().polish(self)
    def mousePressEvent(self, e):
        if self._t and e.button() == Qt.LeftButton: self._basili = True
        super().mousePressEvent(e)
    def mouseReleaseEvent(self, e):
        if self._t and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()): self.tiklandi.emit()
        super().mouseReleaseEvent(e)
    def keyPressEvent(self, e):
        if self._t and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space): self.tiklandi.emit()
        else: super().keyPressEvent(e)
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.hasFocus() and self._t:
            p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(QPen(QColor(T.tok('odak')), 2)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), T.R_KART, T.R_KART)

class Bolum(QFrame):
    """v5.1 yüzey kuralı: liste/bölüm = zemin üstünde, üstte 1 px ayraç (kart yok). Kart yalnız yayıncı kartı/diyalog/menü/toast."""
    def __init__(self, parent=None):
        super().__init__(parent); self.setObjectName("Bolum")


class SayacKutusu(QWidget):
    """SayacKutusu('MESAJ BUGÜN', '12.480', alt='dünden %8 fazla', ton='normal'|'uyari'|'hata'). ayarla(...) ile güncellenir."""
    def __init__(self, baslik, deger="", alt=None, ton="normal", buyuk=True, ipucu=None, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2)
        self._tip = "sayi" if buyuk else "sayi_l"
        self.b = etiket(_cumle(baslik), "etiket", T.tok("metin3"), elide=True); self.d = etiket("", self._tip)
        self.a = etiket("", "kucuk", T.tok("metin2"), elide=True)           # tek satır + sabit yükseklik: alt metin değişince/boşalınca kutu zıplamaz
        for w in (self.b, self.d, self.a): v.addWidget(w)
        self.d.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        v.addStretch(1)
        if ipucu: self.setToolTip(ipucu)
        self.ayarla(deger, alt, ton)
    def ayarla(self, deger, alt=None, ton="normal"):
        renk = {"normal": T.tok("metin1"), "uyari": T.tok("uyari"), "hata": T.tok("hata"), "sari": T.tok("vurgu_metin")}.get(ton, T.tok("metin1"))
        self.d.setText(str(deger)); self.d.setStyleSheet(f"color:{renk}; {T.tip_qss(self._tip)}")
        self.a.metin_ata(alt or ""); self.a.setFixedHeight(self.a.fontMetrics().height() + 2)
        self.a.setToolTip(alt or "")          # kısalırsa tam metin ipucunda

class Cip(QLabel):
    """Küçük hap etiket. Cip('Bugün 3 an', tur='sari'|'normal'|'uyari'|'bilgi'). En çok 24 karakter + …"""
    def __init__(self, metin="", tur="normal", ikon=None, parent=None):
        super().__init__(parent); self.ayarla(metin, tur)
    def ayarla(self, metin, tur="normal"):
        renk, zemin, kenar = {"sari": (T.tok("vurgu_metin"), T.rgba("vurgu", .14), "transparent"), "uyari": (T.tok("uyari"), T.rgba("uyari", .14), T.rgba("uyari", .45)),
                              "bilgi": (T.tok("metin2"), T.tok("yuzey2"), "transparent"), "normal": (T.tok("metin1"), T.tok("yuzey2"), "transparent"),
                              "yumusak": (T.tok("metin2"), T.tok("yuzey2"), "transparent")}[tur]
        full = str(metin); self.setText(B.kisalt(full, 24)); self.setToolTip(full if len(full) > 24 else "")
        self.setStyleSheet(f"color:{renk}; background:{zemin}; border:1px solid {kenar}; border-radius:{T.R_KUCUK}px; padding:2px 8px; font-size:12px; font-weight:500;")
        self.setFixedHeight(24); self.adjustSize(); self.setFixedWidth(self.sizeHint().width())

class Segment(QWidget):
    """Segment(['30 dk','2 sa','Bugün'], baslangic=1) — seçim değişince `secildi(indeks)`."""
    secildi = Signal(int)
    def __init__(self, secenekler, baslangic=0, parent=None):
        super().__init__(parent); self.d = []
        h = QHBoxLayout(self); h.setContentsMargins(3, 3, 3, 3); h.setSpacing(2); self.setObjectName("Kutu")
        self.setStyleSheet(f"QWidget#Kutu{{background:{T.tok('yuzey2')}; border-radius:{T.R_DUGME}px;}}")
        for i, s in enumerate(secenekler):
            b = QPushButton(s); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setFixedHeight(30)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(s) + 28); b.setFocusPolicy(Qt.TabFocus)
            b.setStyleSheet(f"QPushButton{{border:none; border-radius:{T.R_KUCUK}px; padding:0 12px; color:{T.tok('metin2')}; font-weight:500; background:transparent; min-height:0;}}"
                            f"QPushButton:hover{{color:{T.tok('metin1')};}} QPushButton:checked{{background:{T.tok('yuzey3')}; color:{T.tok('metin1')};}}"
                            f"QPushButton:focus{{border:2px solid {T.tok('odak')};}}")
            b.clicked.connect(lambda _=False, i=i: self.sec(i)); h.addWidget(b); self.d.append(b)
        self.sec(baslangic, yay=False)
    def sec(self, i, yay=True):
        for k, b in enumerate(self.d): b.setChecked(k == i)
        self.i = i
        if yay: self.secildi.emit(i)

class Avatar(QWidget):
    """Yuvarlak baş harfli simge (renk addan türer)."""
    def __init__(self, ad="?", boyut=28, parent=None):
        super().__init__(parent); self.setFixedSize(boyut, boyut); self.ayarla(ad)
    def ayarla(self, ad):
        self._h = B.bas_harf(ad); k = sum(map(ord, ad or "?")) % 6
        self._k = ("vurgu", "odak", "iz_altyazi", "iz_ses", "iz_yorum", "iz_video")[k]; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); c = QColor(T.tok(self._k)); c.setAlphaF(.22)
        p.setPen(Qt.NoPen); p.setBrush(c); p.drawEllipse(self.rect().adjusted(0, 0, -1, -1)); p.setPen(QColor(T.tok("metin1")))
        f = T.font(int(self.height() * .42), 600); p.setFont(f); p.drawText(self.rect(), Qt.AlignCenter, self._h)

class Iskelet0(QFrame):
    """Basit iskelet kutusu (F2'nin Iskelet'i gelene kadar F1 içinde kullanılır)."""
    def __init__(self, en=None, boy=16, parent=None):
        super().__init__(parent); self.setStyleSheet(f"background:{T.tok('yuzey2')}; border-radius:{T.R_KUCUK}px;")
        if en: self.setFixedWidth(en)
        self.setFixedHeight(boy)
        e = QGraphicsOpacityEffect(self); self.setGraphicsEffect(e)
        a = QPropertyAnimation(e, b"opacity", self); a.setDuration(1400); a.setStartValue(1.0); a.setKeyValueAt(.5, .45); a.setEndValue(1.0); a.setLoopCount(-1); a.start()
        self._a = a


# =============================================================== Chat parçaları
ROZET_ADI = {"broadcaster": "Yayıncı", "moderator": "Moderatör", "vip": "VIP", "og": "OG", "verified": "Doğrulanmış",
             "subscriber": "Abone", "founder": "Kurucu", "sub_gifter": "Hediye abone"}
_ROZET_TURLERI = set(ROZET_ADI)

def rozet_adi(tip, metin=""):
    return ROZET_ADI.get(tip) or metin or str(tip)

class NickRenkli(QLabel):
    """Nick (Kick rengi, gerekirse açıklığı artırılmış, 600 ağırlık)."""
    def __init__(self, nick="", renk=None, parent=None):
        super().__init__(nick, parent); self.setStyleSheet(f"color:{T.nick_rengi(renk).name()}; font-weight:600;")

class RozetSimgesi(QLabel):
    """16 px rozet ikonu; tooltip Türkçe ad."""
    def __init__(self, tip, metin="", boyut=16, parent=None):
        super().__init__(parent); self.setFixedSize(boyut, boyut); self.setPixmap(rozet_piksel(tip if tip in _ROZET_TURLERI else "bilinmeyen", boyut))
        self.setToolTip(rozet_adi(tip, metin))

class EmotePili(QLabel):
    """Emote adı hapı (resim yok): KEKW, Pog."""
    def __init__(self, ad, parent=None):
        super().__init__(ad, parent)
        self.setStyleSheet(f"background:{T.tok('yuzey3')}; border-radius:{T.R_KUCUK}px; padding:1px 8px; font-size:12px; font-weight:500;")
        self.setFixedHeight(20)

_EMOTE_RE = re.compile(r"\[emote:(\d+):([^\]]+)\]")
_MENTION_RE = re.compile(r"^@\S+")

def parcalari_cikar(msg):
    """ChatMesaj -> [(tur, metin)] ; tur: metin | emote | mention."""
    out = []
    pr = getattr(msg, "parcalar", None) or []
    if pr:
        for p in pr:
            if p.tur == "emote": out.append(("emote", p.ad or p.metin))
            else: out += _kelimeler(p.metin)
        return out
    ic = getattr(msg, "icerik", "") or ""; son = 0
    for m in _EMOTE_RE.finditer(ic):
        out += _kelimeler(ic[son:m.start()]); out.append(("emote", m.group(2))); son = m.end()
    out += _kelimeler(ic[son:]); return out

def _kelimeler(t):
    out = []
    for w in re.findall(r"\S+\s*|\s+", t or ""):
        out.append(("mention" if _MENTION_RE.match(w) else "metin", w))
    return out


class ChatSatiri:
    """Chat satırı ölçü + çizim motoru (widget DEĞİL; ChatAkisi'ndeki temsilci kullanır, F2 de ChatAkisi'ni salt okunur kullanır).
    duzenle(msg, genislik) -> (yukseklik, ops); ciz(painter, rect, msg, ops, hover, yayinci_mi)."""
    SAAT_W = 64; LH = 22; PAD_Y = 3; PAD_X = 10
    _f = None

    @classmethod
    def fontlar(cls):
        if cls._f is None or cls._f["san"] != T.SANS:
            cls._f = {"san": T.SANS, "saat": T.font(12, 400, mono=True), "nick": T.font(14, 600), "msg": T.font(14, 400, tnum=False),
                      "pill": T.font(12, 600, tnum=False)}
            for k in ("nick", "msg", "pill"):
                cls._f[k].setFamilies([T.SANS, T.EMOJI])
        return cls._f

    @classmethod
    def duzenle(cls, msg, genis):
        F = cls.fontlar(); fm_m = QFontMetrics(F["msg"]); fm_n = QFontMetrics(F["nick"]); fm_p = QFontMetrics(F["pill"])
        ops = []; x0 = cls.PAD_X; x1 = x0 + cls.SAAT_W; sag = genis - cls.PAD_X
        y = cls.PAD_Y; x = x1
        ops.append(("saat", QRectF(x0, y, cls.SAAT_W - 6, cls.LH), msg.saat))
        roz = [r for r in (getattr(msg, "rozetler", None) or [])]
        for r in roz[:3]:
            ops.append(("rozet", QRectF(x, y + 3, 16, 16), r.tip, rozet_adi(r.tip, r.metin))); x += 18
        if roz:
            x += 2
        if len(roz) > 3:
            pass
        nick = msg.nick + ":"; nw = fm_n.horizontalAdvance(nick) + 6
        if x + nw > sag:
            nick = fm_n.elidedText(nick, Qt.ElideRight, int(sag - x)); nw = sag - x
        ops.append(("nick", QRectF(x, y, nw, cls.LH), nick, msg.renk)); x += nw        # ham renk: tema değişince çizimde yeniden hesaplanır
        for tur, t in parcalari_cikar(msg):
            if tur == "emote":
                w = fm_p.horizontalAdvance(t) + 16
                if x + w > sag and x > x1: x = x1; y += cls.LH
                ops.append(("emote", QRectF(x, y + 1, w, cls.LH - 2), t)); x += w + 4; continue
            # kelime kelime; çok uzun kelime kırılır
            while t:
                w = fm_m.horizontalAdvance(t)
                if x + w <= sag:
                    ops.append((tur, QRectF(x, y, w, cls.LH), t)); x += w; break
                if x > x1 and fm_m.horizontalAdvance(t.rstrip()) <= sag - x1:
                    x = x1; y += cls.LH; continue
                kal = max(1, int(sag - x)); parca = fm_m.elidedText(t, Qt.ElideNone, kal)
                n = 1
                while n < len(t) and fm_m.horizontalAdvance(t[:n + 1]) <= kal: n += 1
                ops.append((tur, QRectF(x, y, fm_m.horizontalAdvance(t[:n]), cls.LH), t[:n])); t = t[n:]; x = x1; y += cls.LH
        return y + cls.LH + cls.PAD_Y, ops

    @classmethod
    def ciz(cls, p, rect, msg, ops, hover=False, yayinci=False):
        F = cls.fontlar(); p.save(); p.translate(rect.topLeft()); p.setRenderHint(QPainter.Antialiasing)
        if yayinci: p.fillRect(QRect(0, 0, rect.width(), rect.height()), T.renk_a('vurgu', .12))
        if hover: p.fillRect(QRect(0, 0, rect.width(), rect.height()), QColor(T.tok("yuzey2")))
        for op in ops:
            k = op[0]; r = op[1]
            if k == "saat": p.setFont(F["saat"]); p.setPen(QColor(T.tok("metin3"))); p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, op[2])
            elif k == "rozet": p.drawPixmap(r.topLeft(), rozet_piksel(op[2] if op[2] in _ROZET_TURLERI else "bilinmeyen", 16))
            elif k == "nick": p.setFont(F["nick"]); p.setPen(T.nick_rengi(op[3])); p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, op[2])
            elif k == "emote":
                p.setPen(Qt.NoPen); p.setBrush(QColor(T.tok("yuzey3" if hover else "yuzey2"))); p.drawRoundedRect(r, T.R_KUCUK, T.R_KUCUK)
                p.setFont(F["pill"]); p.setPen(QColor(T.tok("metin1"))); p.drawText(r, Qt.AlignCenter, op[2])
            else:
                p.setFont(F["msg"]); p.setPen(QColor(T.tok("vurgu_metin") if k == "mention" else T.tok("metin1"))); p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, op[2])
        p.restore()


class _ChatModel(QAbstractListModel):
    def __init__(self, en_cok=300, parent=None):
        super().__init__(parent); self.l = deque(); self.en_cok = en_cok
    def rowCount(self, parent=QModelIndex()): return len(self.l)
    def data(self, idx, rol=Qt.DisplayRole):
        if rol == Qt.UserRole and 0 <= idx.row() < len(self.l): return self.l[idx.row()]
    def sifirla(self, msgs):
        self.beginResetModel(); self.l = deque(msgs[-self.en_cok:]); self.endResetModel()
    def ekle(self, msgs):
        if not msgs: return
        msgs = list(msgs)[-self.en_cok:]
        tasan = max(0, len(self.l) + len(msgs) - self.en_cok)
        if tasan:
            self.beginRemoveRows(QModelIndex(), 0, tasan - 1)
            for _ in range(tasan): self.l.popleft()
            self.endRemoveRows()
        self.beginInsertRows(QModelIndex(), len(self.l), len(self.l) + len(msgs) - 1)
        self.l.extend(msgs); self.endInsertRows()


class _ChatTemsilci(QStyledItemDelegate):
    def __init__(self, liste, yayinci=None):
        super().__init__(liste); self.liste = liste; self._c = {}; self.yayinci = yayinci; self.soluk = False
    def _duz(self, msg, w):
        k = (id(msg), w)          # mesaj_id boş/tekrarlı olabilir (satırlar üst üste biniyordu); nesne kimliği + nesneyi canlı tut
        d = self._c.get(k)
        if d is None:
            if len(self._c) > 2500: self._c.clear()
            d = self._c[k] = (msg, ChatSatiri.duzenle(msg, w))
        return d[1]
    def sizeHint(self, opt, idx):
        msg = idx.data(Qt.UserRole)
        if msg is None: return QSize(10, 26)
        h, _ = self._duz(msg, self.liste.viewport().width()); return QSize(self.liste.viewport().width(), int(h))
    def paint(self, p, opt, idx):
        msg = idx.data(Qt.UserRole)
        if msg is None: return
        _, ops = self._duz(msg, opt.rect.width())
        if self.soluk: p.setOpacity(.55)
        yay = any(getattr(r, "tip", "") == "broadcaster" for r in (msg.rozetler or [])) or (self.yayinci and msg.nick.lower() == self.yayinci.lower())
        ChatSatiri.ciz(p, opt.rect, msg, ops, self.liste.hover_satir == idx.row(), yay)
        p.setOpacity(1)
    def helpEvent(self, ev, view, opt, idx):
        msg = idx.data(Qt.UserRole)
        if msg is None: return False
        _, ops = self._duz(msg, opt.rect.width()); yer = ev.pos() - opt.rect.topLeft()
        for op in ops:
            if op[0] == "rozet" and op[1].contains(QPointF(yer)):
                tum = ", ".join(rozet_adi(r.tip, r.metin) for r in msg.rozetler)
                QToolTip.showText(ev.globalPos(), tum, view); return True
        QToolTip.hideText(); return False


class ChatAkisi(Ertele, QFrame):
    """Canlı/salt okunur chat listesi. ilk_yukle(msgs), ekle(msgs) (10 fps'ye toplanır), duraklat(bool), alta_in().
    sinyal `durum(bekleyen:int, duraklatildi:bool, oto:bool)`. Otomatik kayma: en alttaysa kayar; yukarı kaydırınca durur, 'Yeni mesajlar ↓' çıkar.
    en_cok=300 mesaj. yayinci=slug verilirse o nick'in satırı vurgulanır."""
    durum = Signal(int, bool, bool)
    devam_istendi = Signal()          # durmuşken 'Yeni mesajlar' düğmesine basıldı
    PAKET_MS = 150            # mesajlar 150 ms'lik paketlerle eklenir (tek tek yeniden düzen yok)
    def __init__(self, en_cok=500, yayinci=None, parent=None):
        super().__init__(parent)
        self.setObjectName("ChatAkisi")
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.model = _ChatModel(en_cok); self.liste = _Liste(); self.liste.setModel(self.model)
        self.td = _ChatTemsilci(self.liste, yayinci); self.liste.setItemDelegate(self.td)
        self.liste.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel); self.liste.setSelectionMode(QAbstractItemView.SingleSelection)
        self.liste.setEditTriggers(QAbstractItemView.NoEditTriggers); self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.liste.setUniformItemSizes(False); self.liste.setContextMenuPolicy(Qt.CustomContextMenu)
        self.liste.setFrameShape(QFrame.NoFrame); self.liste.setMouseTracking(True)
        self.liste.customContextMenuRequested.connect(self._menu)
        v.addWidget(self.liste)
        self.oto = True; self.duraklat_ = False; self._tampon = []; self._bekleyen = 0; self._prog = False
        self.hizali = False; self.saat_kaynagi = None; self._bekle = []; self._idler = set()   # hizalı mod (canlı video saatine göre)
        sb = self.liste.verticalScrollBar(); sb.valueChanged.connect(self._kaydi); sb.rangeChanged.connect(self._aralik)
        self.t = QTimer(self); self.t.setInterval(self.PAKET_MS); self.t.timeout.connect(self._bosalt)   # yalnız iş varken çalışır
        self.yeni = QPushButton("Yeni mesajlar", self.liste.viewport()); self.yeni.setIcon(ikon("arrow-down", 16, T.tok("vurgu_ustu"))); self.yeni.setCursor(Qt.PointingHandCursor)
        self.yeni.setStyleSheet(f"QPushButton{{background:{T.tok('vurgu')}; color:{T.tok('vurgu_ustu')}; border:none; border-radius:{T.R_DUGME}px; padding:0 16px; min-height:28px; font-weight:600; font-size:12px;}}"
                                f"QPushButton:hover{{background:{T.vurgu_hover()};}}")
        self.yeni.clicked.connect(self.alta_in); self.yeni.hide()
        self.solma = _Solma(self.liste.viewport()); self.solma.show()
        self.bos = QLabel("", self.liste.viewport()); self.bos.setAlignment(Qt.AlignCenter); self.bos.setWordWrap(True)
        self.bos.setStyleSheet(f"color:{T.tok('metin2')}; font-size:14px; padding:24px;"); self.bos.hide()

    # ---- dış API
    def hizali_ata(self, acik, kaynak=None):
        """Hizalı mod (docs/tasarim.md §17.1): canli_ekle() mesajları, `kaynak()` (videonun oynattığı Kick zamanı, unix sn) mesajın
        saatine ulaşınca TEK TEK düşer. kaynak None döndürürse (video yok/eşleme geçersiz) gecikmesiz akar. En çok 15 sn bekler."""
        self.hizali = bool(acik); self.saat_kaynagi = kaynak if acik else None
        if not acik: self._hizali_birak(hepsi=True)
    def canli_ekle(self, msgs):
        """Canlı akıştan gelen yeni mesajlar: hizalı modda saat bekler, değilse hemen `ekle`. Aynı mesaj_id iki kez eklenmez."""
        yeni = []
        for m in msgs:
            i = getattr(m, "mesaj_id", None)
            if i:
                if i in self._idler: continue
                self._idler.add(i)
                if len(self._idler) > 1500: self._idler = set(list(self._idler)[-600:])
            yeni.append(m)
        if not self.hizali: self.ekle(yeni); return
        t = time.monotonic(); self._bekle += [(t, m) for m in yeni]; self._bekle.sort(key=lambda x: getattr(x[1], "zaman", 0)); self._zaman()
    def _hizali_birak(self, hepsi=False):
        if not self._bekle: return
        simdi = time.monotonic()
        try: pdt = self.saat_kaynagi() if (self.saat_kaynagi and not hepsi) else None
        except Exception: pdt = None
        cik = []; kal = []
        for t, m in self._bekle:
            if hepsi or pdt is None or getattr(m, "zaman", 0) <= pdt or simdi - t > 15.0: cik.append(m)
            else: kal.append((t, m))
        self._bekle = kal
        if cik: self.ekle(cik)
    def ilk_yukle(self, msgs):
        self._bekle.clear(); self._idler = {getattr(m, "mesaj_id", None) for m in msgs} - {None}
        self._tampon.clear(); self._bekleyen = 0; self.model.sifirla(list(msgs)); self.oto = True
        self._sonra(self.alta_in); self._bildir(); self._bos_goster()
    def ekle(self, msgs):
        self._tampon += list(msgs)
        if len(self._tampon) > self.model.en_cok: del self._tampon[:-self.model.en_cok]      # hiç gösterilemeyecek eski mesajlar tutulmaz
        self._zaman()
        if self.duraklat_: self._bildir(); self._yeni_goster()
    def duraklat(self, a):
        self.duraklat_ = a
        if not a: self._bosalt(); self.yeni.hide()
        elif self._tampon: self._yeni_goster()
        self._bildir()
    def soluk(self, a): self.td.soluk = a; self.liste.viewport().update()
    def bos_metin(self, m):
        """Liste boşken ortada gösterilecek metin ('' = gizle)."""
        self._bos_m = m; self._bos_goster()
    def mesaj_sayisi(self): return self.model.rowCount()
    def en_yeni_zaman(self):
        """Ekranda görünen en yeni satırın Kick created_at'i (epoch sn); satır yoksa None."""
        l = self.model.l
        return float(getattr(l[-1], "zaman", 0) or 0) or None if l else None
    def alta_in(self):
        if self.duraklat_: self.devam_istendi.emit(); self.duraklat(False)
        self.oto = True; self._bekleyen = 0; self._prog = True
        self.liste.scrollToBottom(); self._prog = False; self.yeni.hide(); self._bildir()

    # ---- iç
    def _bos_goster(self):
        m = getattr(self, "_bos_m", "")
        self.bos.setVisible(bool(m) and self.model.rowCount() == 0); self.bos.setText(m); self._yerlestir()
    def _zaman(self):
        if not self.t.isActive(): self.t.start()
    def yenile_ekran(self): self._bosalt()
    def _bosalt(self):
        if self._bekle: self._hizali_birak()
        if self._ertele(): self.t.stop(); return                 # görünmezken eklenmez; görününce tek seferde
        if not self._bekle: self.t.stop()
        if self.duraklat_ or not self._tampon: return
        t, self._tampon = self._tampon, []
        self.model.ekle(t)
        if self.oto: self._sonra(self._alta_sessiz)
        else: self._bekleyen += len(t); self._yeni_goster()
        self._bildir(); self._bos_goster()
    def _sonra(self, fn):
        """Pencere kapanırken silinmiş nesneye erişmeyen güvenli singleShot."""
        def g():
            if shiboken6.isValid(self) and shiboken6.isValid(self.liste): fn()
        QTimer.singleShot(0, g)
    def _alta_sessiz(self):
        if not (shiboken6.isValid(self) and shiboken6.isValid(self.liste)): return
        self._prog = True; self.liste.scrollToBottom(); self._prog = False
    def _aralik(self, a, b):
        if self.oto and not self._prog: self._sonra(self._alta_sessiz)
    def _kaydi(self, v):
        if self._prog: return
        sb = self.liste.verticalScrollBar(); alta = v >= sb.maximum() - 6
        if alta and not self.oto: self.oto = True; self._bekleyen = 0; self.yeni.hide(); self._bildir()
        elif not alta and self.oto: self.oto = False; self._bildir()
    def _yeni_goster(self):
        n = len(self._tampon) if self.duraklat_ else self._bekleyen
        if self.hizali: self.yeni.setText(f"Canlıya dön · {n} yeni" if n else "Canlıya dön")
        else: self.yeni.setText(f"Yeni mesajlar ({n})" if n else "Yeni mesajlar")
        self.yeni.adjustSize(); self.yeni.show(); self._yerlestir()
    def _yerlestir(self):
        vp = self.liste.viewport()
        self.yeni.move((vp.width() - self.yeni.width()) // 2, vp.height() - self.yeni.height() - 12); self.yeni.raise_()
        self.bos.setGeometry(0, 0, vp.width(), vp.height()); self.solma.setGeometry(0, 0, vp.width(), 22); self.solma.raise_()
    def _bildir(self): self.durum.emit(len(self._tampon) if self.duraklat_ else self._bekleyen, self.duraklat_, self.oto)
    def resizeEvent(self, e):
        super().resizeEvent(e); self.td._c.clear(); self.liste.doItemsLayout(); self._yerlestir()
        if self.oto: self._sonra(self._alta_sessiz)
    def _menu(self, pos):
        idx = self.liste.indexAt(pos); msg = idx.data(Qt.UserRole) if idx.isValid() else None
        if not msg: return
        m = QMenu(self); a1 = m.addAction("Nick'i kopyala"); a2 = m.addAction("Mesajı kopyala")
        s = m.exec(self.liste.viewport().mapToGlobal(pos))
        if s == a1: QGuiApplication.clipboard().setText(msg.nick)
        elif s == a2: QGuiApplication.clipboard().setText(getattr(msg, "icerik", "") or "")
    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Copy):
            idx = self.liste.currentIndex(); msg = idx.data(Qt.UserRole) if idx.isValid() else None
            if msg: QGuiApplication.clipboard().setText(f"{msg.nick}: {msg.icerik}"); return
        super().keyPressEvent(e)

class _Solma(QWidget):
    """Üstte kesilen satırı nazikçe soldurur (yarım satır görünmesin)."""
    def __init__(self, p):
        super().__init__(p); self.setAttribute(Qt.WA_TransparentForMouseEvents)
    def paintEvent(self, e):
        g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, QColor(T.tok("yuzey1"))); c = QColor(T.tok("yuzey1")); c.setAlpha(0); g.setColorAt(1, c)
        QPainter(self).fillRect(self.rect(), g)

class _Liste(QListView):
    hover_satir = -1
    def mouseMoveEvent(self, e):
        i = self.indexAt(e.position().toPoint()).row()
        if i != self.hover_satir: self.hover_satir = i; self.viewport().update()
        super().mouseMoveEvent(e)
    def leaveEvent(self, e): self.hover_satir = -1; self.viewport().update(); super().leaveEvent(e)


# =============================================================== onay diyaloğu (F1 içi basit sürüm)
def onay_sor(parent, baslik, metin, sag="Tamam", sol="Vazgeç", tehlikeli=False):
    """Modal onay; True = sağ düğme. (F2'nin Onay bileşeni gelirse ona geçilebilir.)"""
    from PySide6.QtWidgets import QDialog
    d = QDialog(parent); d.setWindowFlag(Qt.FramelessWindowHint, True); d.setModal(True); d.setFixedWidth(440)
    d.setStyleSheet(f"QDialog{{background:{T.tok("yuzey1")}; border:1px solid {T.tok("ayrac_guclu")}; border-radius:{T.R_DIYALOG}px;}}")
    v = QVBoxLayout(d); v.setContentsMargins(24, 24, 24, 20); v.setSpacing(12)
    v.addWidget(etiket(baslik, "baslik2")); m = etiket(metin, "govde", T.tok("metin2")); m.setWordWrap(True); v.addWidget(m)
    h = QHBoxLayout(); h.addStretch(1); a = Dugme(sol, "ikincil"); b = Dugme(sag, "tehlike" if tehlikeli else "birincil")
    a.clicked.connect(d.reject); b.clicked.connect(d.accept); h.addWidget(a); h.addWidget(b); v.addSpacing(8); v.addLayout(h); b.setFocus()
    return d.exec() == QDialog.DialogCode.Accepted
from .tema_anahtari import TemaAnahtari      # noqa: E402,F401  (v5.4: ortak bileşen, buradan da alınır)
