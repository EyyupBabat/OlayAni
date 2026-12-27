"""Yorum ekle diyaloğu (docs/tasarim.md v5.3). Edit Konsolu (frontend-3) TEMBEL içe aktarır:

    from arayuz.edit.yorum_ekle import YorumEkleDiyalogu, uygula
    d = YorumEkleDiyalogu(proje, t, kapat_cb, parent=pencere, en_cok=None, klasor=None)
    d.open()                      # ya da d.exec(); ortada 720x600 (1280x720'de 680x560), modal

İMZA   YorumEkleDiyalogu(proje: dict, t: float, kapat_cb: callable, parent=None, en_cok=None, klasor=None)
         proje  = Edit proje sözlüğü (yalnız OKUNUR: bolumler.son, kaynak).   t = oynatma çizgisi, KAYNAK saniyesi.
         en_cok = [(metin, adet), ...] "Çok yazılanlar" çipleri; None ise klasor/meta.json'dan okunur, o da yoksa çip satırı gizlenir.
KAPANIŞ kapat_cb(sonuc) tam bir kez çağrılır: Vazgeç / Esc / pencereyi kapatma -> sonuc = None.
DÖNÜŞ  sonuc = {
         "yorumlar":     [yorum_anim ögesi, ...]   # normalleştirilmiş; "gecikme" = Başlangıç'a GÖRE sn (uygula() son bölümüne göre düzeltir)
         "baslangic_sn": float                     # Başlangıç, KAYNAK saniyesi
         "son":          {"mod": "yorumlar" | "kis" | "kadar", "kadar_sn": float | None},
         "sablon_kaydedildi": str | None }
       Uygulama (tek geri alınabilir değişiklik olarak, ör. depo.uygula("Yorum ekle", lambda p: uygula(p, sonuc))):
         uygula(proje, sonuc) -> yeni ögelerin dizinleri
         - proje["yorumlar"]["ogeler"]'e ekler, "gecikme" = max(0, baslangic - son.bas) + öge gecikmesi
         - "yorumlar" -> son.ses_modu = "normal" (ses kısılmaz); "kis" -> "azalarak"; "kadar" -> son.bas = kadar_sn (Son bölümü o saniyede
           başlar, bit >= bas olacak biçimde uzatılmaz/kısaltılmaz; ses "azalarak").
Renkler yalnız f2_tok.tok(); tema değişince canlı boyanır."""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from arayuz.ortak import f2_tok as K
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import Anahtar
from arayuz.ortak.ikon import piksel
from arayuz.ortak.yon_secici import TERS, AnimKarti, YonSecici

KARTLAR = [  # (tür, ad, ikon) — yorum_anim.GIRIS_TURLERI ile birebir
    ("ansizin", "Ansızın", "zap"), ("isinlanma", "Işınlanma", "sparkles"), ("kayarak", "Yavaş kayma", "arrow-right"),
    ("sarsintili", "Sarsıntılı", "activity"), ("yigin", "Yığın", "layers"), ("belirme", "Belirip kaybolma", "eye"),
    ("ziplama", "Zıplama", "arrow-up-down"), ("ekran_disindan", "Ekran dışından", "log-in"),
]
CIKISLAR = [("yok", "Kalsın (çıkış yok)"), ("solarak", "Solarak kaybol"), ("kayarak", "Kayarak çık"), ("ansizin", "Ansızın kaybol")]
YERLER = {"ust": ("Üst", 0.28), "orta": ("Orta", 0.52), "alt": ("Alt", 0.78)}
SABLON_AD = {"belir_kaybol": "Belirip kaybolma", "her_yonden": "Her yönden", "yigin": "Yığın", "sarsintili": "Sarsıntılı", "isinlanma": "Işınlanma"}
SON_SECENEKLER = [("yorumlar", "Yorumlar gelsin", "message-square", "Video normal sürer, yorumlar sonda gelir. Ses kısılmaz."),
                  ("kis", "Sesi kısarak bitir", "volume-1", "Yorumlar gelirken ses azar azar kısılır ve video biter."),
                  ("kadar", "Seçilen yere kadar oynat", "scissors", "Video seçtiğin saniyeye kadar oynar, yorumlar oradan başlar.")]
TUVAL = (1080, 1920)


def sn_yaz(sn):
    sn = max(0.0, float(sn))
    d = int(round(sn * 10))
    return f"{d // 600}:{(d // 10) % 60:02d},{d % 10}"


class SureKutusu(QDoubleSpinBox):
    """m:ss,d biçimli saniye kutusu."""

    def __init__(self, en_az, en_cok, deger, adim=0.1, parent=None):
        super().__init__(parent)
        self.setRange(en_az, en_cok)
        self.setDecimals(1)
        self.setSingleStep(adim)
        self.setValue(deger)
        self.setAlignment(Qt.AlignRight)
        self.setMinimumHeight(44)
        self.setKeyboardTracking(False)

    def textFromValue(self, v):
        return sn_yaz(v)

    def valueFromText(self, t):
        t = t.strip().replace(",", ".")
        try:
            if ":" in t:
                m, s = t.split(":", 1)
                return int(m) * 60 + float(s)
            return float(t)
        except ValueError:
            return self.value()

    def validate(self, text, pos):
        from PySide6.QtGui import QValidator
        return (QValidator.Acceptable if all(c in "0123456789:.," for c in text) else QValidator.Invalid), text, pos


# ---------------------------------------------------------------- canlı mini önizleme
class _Onizleme(QWidget):
    """9:16 kare (162x288) + çevresinde silik ekran dışı alan; yorum kutusu döngüde oynar, sürüklenerek konumlanır."""
    KW, KH, PX, PY = 162, 288, 14, 14

    def __init__(self, konum_degisti, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.KW + 2 * self.PX, self.KH + 2 * self.PY)
        self.oge, self.metin, self.nick = None, "oha", ""
        self.yon = None
        self._konum_cb = konum_degisti
        self._t0 = time.monotonic()
        self._z = QTimer(self)
        self._z.setInterval(33)
        self._z.timeout.connect(self.update)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Yorumu sürükleyerek yerini ince ayarla")
        K.tema_izle(self, self.update)

    def ata(self, oge, metin, nick, yon):
        self.oge, self.metin, self.nick, self.yon = oge, metin or "Yorum", nick, yon
        self._t0 = time.monotonic()
        self.update()

    def oynat(self, ac):
        (self._z.start if ac else self._z.stop)()
        self._t0 = time.monotonic()

    def donguyu_sifirla(self):
        self._t0 = time.monotonic()

    def _dongu(self):
        g = self.oge["giris"]["sure"]
        k = self.oge["kalis"] if self.oge["kalis"] is not None else 1.2
        c = self.oge["cikis"]["sure"] if self.oge["cikis"]["tur"] != "yok" else 0.0
        return self.oge["gecikme"] + g + k + c + 0.7

    def _kare(self):
        return QRectF(self.PX, self.PY, self.KW, self.KH)

    def paintEvent(self, e):
        from olayani.medya import yorum_anim as ya
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        kare = self._kare()
        s = self.KH / TUVAL[1]
        p.setPen(Qt.NoPen)
        p.setBrush(K.renk("yuzey1"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, -1, -1), 8, 8)
        p.setBrush(K.renk("zemin"))
        p.drawRoundedRect(kare, 6, 6)
        if self.oge is None:
            return
        tau = (time.monotonic() - self._t0) % self._dongu() if self._z.isActive() else self.oge["gecikme"] + self.oge["giris"]["sure"] + 0.2
        x, y, a, ol, _ = ya.konum(self.oge, tau)
        kw, kh = self.oge["w"] * s * ol, self.oge["h"] * s * ol
        r = QRectF(kare.x() + x * s - kw / 2, kare.y() + y * s - kh / 2, kw, kh)
        # yol oku: başlangıç noktasından hedefe
        x0, y0, _, _, _ = ya.konum(self.oge, self.oge["gecikme"])
        if self.yon is not None and self.oge["giris"]["tur"] in ("kayarak", "ekran_disindan"):
            p.setPen(QPen(K.renk("vurgu", .7), 1.5, Qt.DashLine))
            a0 = QPointF(kare.x() + x0 * s, kare.y() + y0 * s)
            a1 = QPointF(kare.x() + self.oge["x"] * s, kare.y() + self.oge["y"] * s)
            p.drawLine(a0, a1)
            p.setBrush(K.renk("vurgu", .7))
            p.drawEllipse(a0, 3, 3)
        # kutu: dışta silik, karede tam
        p.setPen(Qt.NoPen)
        for tam in (False, True):
            p.save()
            if tam:
                yol = QPainterPath(); yol.addRoundedRect(kare, 6, 6); p.setClipPath(yol)
            p.setOpacity(max(0.0, min(1.0, a)) * (1.0 if tam else 0.32))
            p.setBrush(K.renk("yuzey3"))
            p.drawRoundedRect(r, 5, 5)
            if tam:
                f = QFont(self.font()); f.setPixelSize(max(8, int(kh * 0.34))); f.setWeight(QFont.Weight(500)); p.setFont(f)
                p.setPen(K.renk("metin1"))
                nk = f"{self.nick}  " if self.nick else ""
                p.drawText(r.adjusted(5, 0, -5, 0), Qt.AlignLeft | Qt.AlignVCenter, nk + self.metin)
            p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(K.renk("ayrac"), 1))
        p.drawRoundedRect(kare, 6, 6)

    def _surukle(self, pos):
        k = self._kare()
        self._konum_cb(min(1.0, max(0.0, (pos.x() - k.x()) / k.width())), min(1.0, max(0.0, (pos.y() - k.y()) / k.height())))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.setCursor(Qt.ClosedHandCursor)
            self._surukle(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._surukle(e.position())

    def mouseReleaseEvent(self, e):
        self.setCursor(Qt.OpenHandCursor)


# ---------------------------------------------------------------- "Videonun sonu" radyo kartı
class _SonKart(QAbstractButton):
    def __init__(self, kod, ad, ikon_ad, aciklama, parent=None):
        super().__init__(parent)
        self.kod, self.ad, self.ik, self.aciklama = kod, ad, ikon_ad, aciklama
        self.setCheckable(True)
        self.setMinimumHeight(52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(ad)
        K.tema_izle(self, self.update)

    def sizeHint(self):
        return QSize(300, 52)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        sec = self.isChecked()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(K.renk("secim") if sec else (K.renk("yuzey2") if self.underMouse() else K.renk("yuzey1")))
        p.setPen(QPen(K.renk("vurgu") if sec else K.renk("ayrac"), 2 if sec else 1))
        p.drawRoundedRect(r, 8, 8)
        p.drawPixmap(14, int(r.center().y() - 10), piksel(self.ik, 20, K.tok("vurgu_metin") if sec else K.tok("metin2")))
        f = QFont(self.font()); f.setPixelSize(14); f.setWeight(QFont.Weight(500)); p.setFont(f)
        p.setPen(K.renk("metin1"))
        p.drawText(QRectF(46, 6, r.width() - 50, 20), Qt.AlignLeft | Qt.AlignVCenter, self.ad)
        f.setPixelSize(12); f.setWeight(QFont.Weight(400)); p.setFont(f)
        p.setPen(K.renk("metin2"))
        p.drawText(QRectF(46, 26, r.width() - 50, 22), Qt.AlignLeft | Qt.AlignVCenter, self.aciklama)
        if self.hasFocus() and self.property("_klavye"):
            p.setBrush(Qt.NoBrush); p.setPen(QPen(K.renk("odak"), 2)); p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, 0, 0), 9, 9)

    def focusInEvent(self, e):
        self.setProperty("_klavye", e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason))
        super().focusInEvent(e)


def _etiket(m, tip="govde", renk="metin1", kelime=True):
    l = QLabel(m)
    l.setWordWrap(kelime)
    l.setProperty("renk", renk)
    l.setProperty("tip", tip)
    return l


# ---------------------------------------------------------------- diyalog
class YorumEkleDiyalogu(QDialog):
    def __init__(self, proje, t, kapat_cb, parent=None, en_cok=None, klasor=None):
        super().__init__(parent)
        from olayani.medya import yorum_anim as ya
        self._ya = ya
        self._proje, self._kapat_cb, self._bitti = proje or {}, kapat_cb, False
        self._t = max(0.0, float(t or 0.0))
        self._son_bas = float(((self._proje.get("bolumler") or {}).get("son") or {}).get("bas") or 0.0)
        son0 = ((self._proje.get("bolumler") or {}).get("son") or {}).get("ses_modu")
        self._sonuc = None
        self._sablon_cok = None
        self._sablon_kayit = None
        self._hepsi = False
        self.d = {"tur": "belirme", "yon": None, "ekran_disi": True, "giris": "belirme", "cikis": "yok", "ayni_yone": False, "yer": "orta", "x": 0.5, "y": 0.52,
                  "baslangic": self._t, "kalma": 2.0, "gecikme": 0.0, "nick": "maskeli", "son": "yorumlar" if son0 == "normal" else "kis", "kadar": self._t}
        self.setWindowTitle("Yorum ekle")
        self.setModal(True)
        ekran = self.screen().availableGeometry() if self.screen() else None
        kucuk = bool(ekran and (ekran.height() < 760 or ekran.width() < 1100))
        self.setFixedSize(*((680, 560) if kucuk else (720, 600)))
        self._en_cok = en_cok if en_cok is not None else self._meta_en_cok(klasor)
        self._kur()
        self._boya()
        K.tema_izle(self, self._boya)
        self._esitle()

    # ---- yardımcılar
    @staticmethod
    def _meta_en_cok(klasor):
        try:
            if klasor:
                m = json.loads((Path(klasor) / "meta.json").read_text(encoding="utf-8"))
                return [(x["mesaj"], x["adet"]) for x in m.get("en_cok_yazilanlar", [])][:6]
        except Exception:      # noqa
            pass
        return []

    def _boya(self):
        k = K.tok
        self.setStyleSheet(f"""
QDialog {{ background:{k('yuzey1')}; }}
QLabel {{ background:transparent; color:{k('metin1')}; font-size:14px; font-weight:400; }}
QLabel[tip="baslik"] {{ font-size:16px; font-weight:600; }}
QLabel[tip="etiket"] {{ font-size:11px; font-weight:500; color:{k('metin3')}; letter-spacing:0.4px; }}
QLabel[tip="kucuk"] {{ font-size:12px; color:{k('metin2')}; }}
QLabel[renk="hata"] {{ color:{k('hata')}; }}
QFrame#Ayrac {{ background:{k('ayrac')}; border:none; max-height:1px; min-height:1px; }}
QLineEdit, QDoubleSpinBox, QComboBox {{ background:{k('yuzey2')}; color:{k('metin1')}; border:1px solid {k('ayrac')}; border-radius:8px; padding:0 12px; min-height:44px; }}
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border:2px solid {k('odak')}; padding:0 11px; }}
QLineEdit[hata="true"] {{ border:2px solid {k('hata')}; padding:0 11px; }}
QComboBox QAbstractItemView {{ background:{k('yuzey1')}; color:{k('metin1')}; border:1px solid {k('ayrac')}; selection-background-color:{k('yuzey3')}; outline:none; }}
QPushButton#Cip {{ background:transparent; border:1px solid {k('ayrac')}; border-radius:6px; color:{k('metin1')}; padding:0 10px; min-height:28px; font-size:12px; font-weight:500; }}
QPushButton#Cip:hover {{ background:{k('yuzey2')}; }}
QPushButton#Cip:checked {{ background:{k('vurgu')}; color:{k('vurgu_ustu')}; border-color:{k('vurgu')}; }}
QPushButton#MetinDugme {{ background:transparent; border:none; color:{k('vurgu_metin')}; font-weight:500; padding:0 4px; min-height:44px; }}
QPushButton#MetinDugme:hover {{ text-decoration:underline; }}
QScrollArea {{ background:transparent; border:none; }}
QWidget#Ic {{ background:transparent; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width:0; border:none; }}
""")
        if hasattr(self, "_cok_bar"):
            self._cok_bar.setStyleSheet(f"QFrame#CokBar {{ background:{k('secim')}; border-radius:8px; }}")

    def _satir_baslik(self, no, ad):
        h = QHBoxLayout()
        h.setSpacing(8)
        n = QLabel(str(no)); n.setProperty("tip", "etiket"); n.setFixedWidth(14)
        a = QLabel(ad); a.setProperty("tip", "etiket")
        h.addWidget(n); h.addWidget(a); h.addStretch(1)
        return h

    def _ayrac(self):
        f = QFrame(); f.setObjectName("Ayrac"); return f

    # ---- arayüz
    def _kur(self):
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)
        ust = QHBoxLayout(); ust.setContentsMargins(24, 16, 24, 12)
        b = QLabel("Yorum ekle"); b.setProperty("tip", "baslik"); ust.addWidget(b); ust.addStretch(1)
        self.sablon = QComboBox(); self.sablon.setMinimumWidth(190); self.sablon.setAccessibleName("Hazır şablon")
        self.sablon.addItem("Hazır şablon", None)
        self._sablon_doldur()
        self.sablon.activated.connect(self._sablon_sec)
        ust.addWidget(self.sablon)
        kok.addLayout(ust)
        kok.addWidget(self._ayrac())
        orta = QHBoxLayout(); orta.setContentsMargins(0, 0, 0, 0); orta.setSpacing(0)
        kay = QScrollArea(); kay.setWidgetResizable(True); kay.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); kay.setFrameShape(QFrame.NoFrame)
        ic = QWidget(); ic.setObjectName("Ic")
        v = QVBoxLayout(ic); v.setContentsMargins(24, 16, 16, 16); v.setSpacing(12)
        kay.setWidget(ic)
        self._cok_bar = QFrame(); self._cok_bar.setObjectName("CokBar")
        cb = QHBoxLayout(self._cok_bar); cb.setContentsMargins(12, 8, 12, 8); cb.setSpacing(8)
        self._cok_et = QLabel(""); self._cok_et.setWordWrap(True); cb.addWidget(self._cok_et, 1)
        b1 = QPushButton("Hepsini ekle"); b1.setObjectName("MetinDugme"); b1.clicked.connect(self._hepsini)
        b2 = QPushButton("Yalnız ilkini"); b2.setObjectName("MetinDugme"); b2.clicked.connect(lambda: (self._cok_bar.hide(), setattr(self, "_sablon_cok", None)))
        cb.addWidget(b1); cb.addWidget(b2)
        self._cok_bar.hide(); v.addWidget(self._cok_bar)
        # 1 yorum
        v.addLayout(self._satir_baslik(1, "YORUM"))
        h = QHBoxLayout(); h.setSpacing(8)
        self.metin = QLineEdit(); self.metin.setMaxLength(120); self.metin.setPlaceholderText("Yorumun metni"); self.metin.setAccessibleName("Yorum metni")
        self.metin.textChanged.connect(self._metin_degisti)
        h.addWidget(self.metin, 1)
        self.nick = QComboBox(); self.nick.setAccessibleName("Nick gösterimi")
        for kod, ad in (("maskeli", "Nick: Maskeli"), ("gercek", "Nick: Gerçek"), ("yok", "Nick: Yok")):
            self.nick.addItem(ad, kod)
        self.nick.currentIndexChanged.connect(lambda *_: (self.d.__setitem__("nick", self.nick.currentData()), self._esitle()))
        h.addWidget(self.nick)
        v.addLayout(h)
        self.hata = _etiket("Yorum boş. Bir şey yaz.", "kucuk", "hata"); self.hata.hide(); v.addWidget(self.hata)
        self._cipler = QHBoxLayout(); self._cipler.setSpacing(4)
        if self._en_cok:
            ce = QLabel("Çok yazılanlar"); ce.setProperty("tip", "kucuk"); self._cipler.addWidget(ce)
            for m, a in self._en_cok[:4]:
                c = QPushButton(f"{str(m)[:18]} ×{a}"); c.setObjectName("Cip"); c.clicked.connect(lambda _=False, m=str(m): self.metin.setText(m[:120]))
                self._cipler.addWidget(c)
            self._cipler.addStretch(1)
            v.addLayout(self._cipler)
        v.addWidget(self._ayrac())
        # 2 nereden
        v.addLayout(self._satir_baslik(2, "NEREDEN GELSİN"))
        h = QHBoxLayout(); h.setSpacing(16)
        self.yon = YonSecici(); self.yon.degisti.connect(self._yon_secildi)
        h.addWidget(self.yon, 0, Qt.AlignTop)
        sag = QVBoxLayout(); sag.setSpacing(4)
        ah = QHBoxLayout(); ah.setSpacing(8)
        self.ekran_disi = Anahtar(True); self.ekran_disi.setAccessibleName("Ekran dışından başla"); self.ekran_disi.toggled.connect(lambda a: (self.d.__setitem__("ekran_disi", a), self._esitle()))
        ah.addWidget(self.ekran_disi); ah.addWidget(_etiket("Ekran dışından başla", "govde"), 1); sag.addLayout(ah)
        self.yon_not = _etiket("", "kucuk", "metin2"); self.yon_not.setProperty("tip", "kucuk"); sag.addWidget(self.yon_not)
        yh = QHBoxLayout(); yh.setSpacing(4); yh.addWidget(_etiket("Yer", "kucuk"))
        self._yer_d = QButtonGroup(self); self._yer_d.setExclusive(True); self._yer_b = {}
        for kod, (ad, _) in YERLER.items():
            b = QPushButton(ad); b.setObjectName("Cip"); b.setCheckable(True); b.setMinimumHeight(44); b.clicked.connect(lambda _=False, k=kod: self._yer_sec(k))
            self._yer_d.addButton(b); self._yer_b[kod] = b; yh.addWidget(b)
        yh.addStretch(1); sag.addLayout(yh)
        sag.addWidget(_etiket("Önizlemede sürükleyerek ince ayar yapabilirsin.", "kucuk")); sag.addStretch(1)
        h.addLayout(sag, 1); v.addLayout(h)
        v.addWidget(self._ayrac())
        # 3 nasıl
        v.addLayout(self._satir_baslik(3, "NASIL GELSİN"))
        self._kartlar = {}
        from PySide6.QtWidgets import QGridLayout
        g = QGridLayout(); g.setSpacing(8)
        for i, (tur, ad, ik) in enumerate(KARTLAR):
            kt = AnimKarti(tur, ad, ik); kt.secildi.connect(self._kart_secildi)
            self._kartlar[tur] = kt; g.addWidget(kt, i // 3, i % 3)
        v.addLayout(g)
        v.addWidget(self._ayrac())
        # 4 giriş / çıkış
        v.addLayout(self._satir_baslik(4, "GİRİŞ / ÇIKIŞ"))
        h = QHBoxLayout(); h.setSpacing(8)
        h.addWidget(_etiket("Giriş", "kucuk"))
        self.giris = QComboBox(); self.giris.setAccessibleName("Giriş animasyonu")
        for tur, ad, _ in KARTLAR:
            self.giris.addItem(ad, tur)
        self.giris.activated.connect(lambda *_: self._kart_secildi(self.giris.currentData()))
        h.addWidget(self.giris, 1)
        h.addWidget(_etiket("Çıkış", "kucuk"))
        self.cikis = QComboBox(); self.cikis.setAccessibleName("Çıkış animasyonu")
        for kod, ad in CIKISLAR:
            self.cikis.addItem(ad, kod)
        self.cikis.activated.connect(lambda *_: (self.d.__setitem__("cikis", self.cikis.currentData()), self._esitle()))
        h.addWidget(self.cikis, 1); v.addLayout(h)
        ah = QHBoxLayout(); ah.setSpacing(8)
        self.ayni = Anahtar(False); self.ayni.setAccessibleName("Aynı yöne"); self.ayni.toggled.connect(lambda a: (self.d.__setitem__("ayni_yone", a), self._esitle()))
        ah.addWidget(self.ayni); ah.addWidget(_etiket("Aynı yöne (varsayılan: girişin tersi)", "kucuk"), 1); v.addLayout(ah)
        v.addWidget(self._ayrac())
        # 5 zaman
        v.addLayout(self._satir_baslik(5, "ZAMAN"))
        h = QHBoxLayout(); h.setSpacing(8)
        h.addWidget(_etiket("Başlangıç", "kucuk"))
        self.baslangic = SureKutusu(0, 36000, self._t); self.baslangic.setAccessibleName("Başlangıç"); self.baslangic.valueChanged.connect(lambda x: self.d.__setitem__("baslangic", x))
        h.addWidget(self.baslangic)
        al = Dugme("Çizgiden al", "ikincil", None, 36); al.clicked.connect(lambda: self.baslangic.setValue(self._t)); h.addWidget(al); h.addStretch(1)
        v.addLayout(h)
        h = QHBoxLayout(); h.setSpacing(8)
        h.addWidget(_etiket("Kalma süresi", "kucuk"))
        self.kalma = SureKutusu(0.5, 10.0, 2.0, 0.5); self.kalma.setAccessibleName("Kalma süresi"); self.kalma.valueChanged.connect(lambda x: (self.d.__setitem__("kalma", x), self._esitle()))
        h.addWidget(self.kalma)
        h.addWidget(_etiket("Gecikme", "kucuk"))
        self.gecikme = SureKutusu(0.0, 5.0, 0.0, 0.5); self.gecikme.setAccessibleName("Gecikme"); self.gecikme.valueChanged.connect(lambda x: (self.d.__setitem__("gecikme", x), self._esitle()))
        h.addWidget(self.gecikme); h.addStretch(1); v.addLayout(h)
        v.addWidget(self._ayrac())
        # videonun sonu
        v.addLayout(self._satir_baslik("", "VİDEONUN SONU"))
        self._son_g = QButtonGroup(self); self._son_g.setExclusive(True); self._son_k = {}
        for kod, ad, ik, ac in SON_SECENEKLER:
            k = _SonKart(kod, ad, ik, ac); k.clicked.connect(lambda _=False, c=kod: self._son_sec(c)); self._son_g.addButton(k); self._son_k[kod] = k; v.addWidget(k)
        h = QHBoxLayout(); h.setSpacing(8)
        self._kadar_et = _etiket("Bitiş saniyesi", "kucuk"); h.addWidget(self._kadar_et)
        self.kadar = SureKutusu(0, 36000, self._t); self.kadar.setAccessibleName("Videonun biteceği saniye"); self.kadar.valueChanged.connect(lambda x: self.d.__setitem__("kadar", x))
        h.addWidget(self.kadar)
        self._kadar_al = Dugme("Çizgiden al", "ikincil", None, 36); self._kadar_al.clicked.connect(lambda: self.kadar.setValue(self._t)); h.addWidget(self._kadar_al); h.addStretch(1)
        self._kadar_satir = QWidget(); self._kadar_satir.setLayout(h); v.addWidget(self._kadar_satir)
        self._sk = QPushButton("Şablon olarak kaydet"); self._sk.setObjectName("MetinDugme"); self._sk.clicked.connect(self._sablon_kaydet)
        self._sk.setMinimumWidth(self._sk.fontMetrics().horizontalAdvance("Şablon olarak kaydet") + 40)       # metin kesilmez (kalın yazı payı)
        v.addWidget(self._sk, 0, Qt.AlignLeft)
        v.addStretch(1)
        orta.addWidget(kay, 1)
        # sağ: önizleme
        sag = QVBoxLayout(); sag.setContentsMargins(8, 16, 16, 16); sag.setSpacing(8)
        self.onizleme = _Onizleme(self._surukle); sag.addWidget(self.onizleme, 0, Qt.AlignHCenter)
        self.oynat = Dugme("Önizlemeyi oynat", "ikincil", "play", 36); self.oynat.clicked.connect(self._oynat); sag.addWidget(self.oynat)
        sag.addStretch(1)
        sf = QWidget(); sf.setLayout(sag); sf.setFixedWidth(212 + 24)
        orta.addWidget(sf)
        kok.addLayout(orta, 1)
        kok.addWidget(self._ayrac())
        alt = QHBoxLayout(); alt.setContentsMargins(24, 12, 24, 12); alt.setSpacing(8)
        self.sn_etiket = _etiket("", "kucuk", "metin2"); alt.addWidget(self.sn_etiket, 1)
        vz = Dugme("Vazgeç", "ikincil", None, 40); vz.clicked.connect(self.reject)
        self.ekle = Dugme("Yorumu ekle", "birincil", None, 40); self.ekle.clicked.connect(self._onayla); self.ekle.setDefault(True)
        alt.addWidget(vz); alt.addWidget(self.ekle); kok.addLayout(alt)
        self.ekle.setToolTip("Yorumu ekle (Enter). Shift+Enter: ekle ve yenisini aç")
        self._yer_b["orta"].setChecked(True)
        self._son_k[self.d["son"]].setChecked(True)
        self.giris.setCurrentIndex(self.giris.findData("belirme"))

    def _sablon_doldur(self):
        try:
            for s in self._ya.listele():
                self.sablon.addItem(SABLON_AD.get(s["id"], s["ad"]) + ("" if s["gomulu"] else "  (kayıtlı)"), s["id"])
        except Exception:      # noqa
            pass

    # ---- etkileşim
    def _metin_degisti(self, t):
        self.metin.setProperty("hata", False)
        self.metin.style().unpolish(self.metin); self.metin.style().polish(self.metin)
        self.hata.hide()
        self._esitle()

    def _yon_secildi(self, y):
        self.d["yon"] = y
        if y is None and self.d["tur"] in ("kayarak", "ekran_disindan"):
            self.d["tur"] = "belirme"
        elif y is not None and self.d["tur"] not in ("kayarak", "ekran_disindan"):
            self.d["tur"] = "kayarak" if self.d["tur"] != "ekran_disindan" else self.d["tur"]
        self._esitle()

    def _kart_secildi(self, tur):
        if not tur:
            return
        self.d["tur"] = tur
        if tur in ("kayarak", "ekran_disindan") and self.d["yon"] is None:
            self.d["yon"] = "sag"
        self._esitle()

    def _yer_sec(self, kod):
        self.d["yer"] = kod
        self.d["y"] = YERLER[kod][1]
        self._esitle()

    def _surukle(self, fx, fy):
        self.d["x"], self.d["y"] = fx, fy
        for b in self._yer_b.values():
            b.setAutoExclusive(False); b.setChecked(False)
        self.d["yer"] = "ozel"
        self._esitle(sifirla=False)

    def _son_sec(self, kod):
        self.d["son"] = kod
        self._esitle()

    def _oynat(self):
        self.onizleme.oynat(True)
        self.onizleme.donguyu_sifirla()
        self.oynat.metin_ata("Durdur") if self.oynat.text() == "Önizlemeyi oynat" else (self.onizleme.oynat(False), self.oynat.metin_ata("Önizlemeyi oynat"))

    def showEvent(self, e):
        super().showEvent(e)
        self.onizleme.oynat(True)
        self.oynat.metin_ata("Durdur")
        self.metin.setFocus()

    def hideEvent(self, e):
        self.onizleme.oynat(False)
        super().hideEvent(e)

    # ---- model -> öge
    def _giris_yon(self):
        return self.d["yon"]

    def _oge(self, x=None, y=None, id_="y1"):
        ya = self._ya
        d = self.d
        tur = d["tur"]
        g = {"tur": tur, "sure": ya.VARSAYILAN_SURE.get(tur, 0.3) or 0.3}
        if tur in ("kayarak", "ekran_disindan"):
            g["yon"] = d["yon"] or "sag"
        if tur == "kayarak":
            g["mesafe"] = 1500.0 if d["ekran_disi"] else 260.0
        cik = {"tur": d["cikis"]}
        if d["cikis"] == "kayarak":
            gy = d["yon"] or "alt"
            cik["yon"] = gy if d["ayni_yone"] else TERS.get(gy, "alt")
            cik["sure"] = 0.5
        elif d["cikis"] == "solarak":
            cik["sure"] = 0.3
        kal = d["kalma"] if d["cikis"] != "yok" else None
        nm = d["nick"]
        nick = {"maskeli": "k***23", "gercek": "izleyici", "yok": ""}[nm]
        return ya.normallestir({"id": id_, "metin": self.metin.text().strip() or "Yorum", "nick": nick, "nick_modu": nm,
                                "x": (d["x"] if x is None else x) * TUVAL[0], "y": (d["y"] if y is None else y) * TUVAL[1],
                                "w": 760, "h": 110, "z": 0, "gecikme": d["gecikme"] if False else 0.0, "giris": g, "cikis": cik, "kalis": kal})

    def _esitle(self, sifirla=True):
        d = self.d
        yonlu = d["tur"] in ("kayarak", "ekran_disindan")
        self.yon.yon_ata(d["yon"] if yonlu else d["yon"])
        self.yon_not.setText(("Yön: kutunun geldiği taraf." if yonlu else "Bu hareketin yönü yok; bir ok seçersen kayarak gelir.") if d["yon"] or yonlu else "Orta nokta: yerinde belirir.")
        self.ekran_disi.setEnabled(d["tur"] == "kayarak")
        if d["tur"] == "ekran_disindan" and not self.ekran_disi.isChecked():
            self.ekran_disi.blockSignals(True); self.ekran_disi.setChecked(True); self.ekran_disi.blockSignals(False)
        for t, k in self._kartlar.items():
            k.setChecked(t == d["tur"]); k.yon_ata(d["yon"])
        self.giris.blockSignals(True); self.giris.setCurrentIndex(self.giris.findData(d["tur"])); self.giris.blockSignals(False)
        self.cikis.blockSignals(True); self.cikis.setCurrentIndex(self.cikis.findData(d["cikis"])); self.cikis.blockSignals(False)
        self.kalma.setEnabled(d["cikis"] != "yok")
        self.kalma.setToolTip("" if d["cikis"] != "yok" else "Çıkış yokken yorum bölümün sonuna kadar kalır.")
        self.ayni.setEnabled(d["cikis"] == "kayarak")
        for kod, k in self._son_k.items():
            k.setChecked(kod == d["son"])
        kadar = d["son"] == "kadar"
        self._kadar_satir.setVisible(kadar)
        for b, (kod, _) in zip(self._yer_b.values(), YERLER.items()):
            b.setChecked(d["yer"] == kod)
        nm = {"maskeli": "k***23", "gercek": "izleyici", "yok": ""}[d["nick"]]
        self.onizleme.ata(self._oge(), self.metin.text().strip() or "oha", nm, d["yon"] if yonlu else None)
        if sifirla:
            self.onizleme.donguyu_sifirla()
        self.sn_etiket.setText(f"Başlangıç {sn_yaz(d['baslangic'])}")

    # ---- şablon
    def _sablon_sec(self, i):
        sid = self.sablon.itemData(i)
        if not sid:
            return
        try:
            s = self._ya.yukle(sid)
        except KeyError:
            return
        sl = s["slotlar"][0]
        d = self.d
        g, c = sl["giris"], sl["cikis"]
        d["tur"], d["yon"] = g["tur"], (g.get("yon") if g["tur"] in ("kayarak", "ekran_disindan") else None)
        d["cikis"] = c["tur"] if c["tur"] in dict(CIKISLAR) else "yok"
        d["kalma"] = min(10.0, max(0.5, float(sl.get("kalis") or 2.0)))
        d["x"], d["y"] = float(sl["x"]), float(sl["y"]); d["yer"] = "ozel"
        d["yer"] = min(YERLER, key=lambda k: abs(YERLER[k][1] - d["y"])) if min(abs(v[1] - d["y"]) for v in YERLER.values()) < 0.03 else "ozel"
        self.kalma.setValue(d["kalma"])
        if len(s["slotlar"]) > 1:
            self._sablon_cok = s
            self._cok_et.setText(f"Bu şablon {len(s['slotlar'])} yorum yerleştirir.")
            self._cok_bar.show()
        else:
            self._sablon_cok = None; self._cok_bar.hide()
        self.sn_etiket.setText("Şablondan başladın; istediğini değiştir.")
        self._esitle(); self.sn_etiket.setText("Şablondan başladın; istediğini değiştir.")

    def _hepsini(self):
        self._hepsi = True
        self._onayla()

    def _sablon_kaydet(self):
        ad, tamam = QInputDialog.getText(self, "Şablon olarak kaydet", "Şablonun adı:")
        if not tamam or not ad.strip():
            return
        o = self._oge()
        slot = {"x": self.d["x"], "y": self.d["y"], "giris": o["giris"], "cikis": o["cikis"], "bas": 0.0, "kalis": o["kalis"], "olcek": 1.0, "aci": 0.0, "z": 0}
        try:
            self._sablon_kayit = self._ya.kaydet({"ad": ad.strip(), "aciklama": "Yorum ekle ekranından kaydedildi.", "slotlar": [slot]})
            self.sablon.addItem(ad.strip() + "  (kayıtlı)", self._sablon_kayit)
            self.sn_etiket.setText("Şablon kaydedildi.")
        except Exception as e:      # noqa
            self.sn_etiket.setText(f"Şablon kaydedilemedi: {e}")

    # ---- bitiş
    def _onayla(self):
        m = self.metin.text().strip()
        if not m:
            self.metin.setProperty("hata", True); self.metin.style().unpolish(self.metin); self.metin.style().polish(self.metin)
            self.hata.show(); self.metin.setFocus()
            return
        d = self.d
        if self._hepsi and self._sablon_cok:
            metinler = [m] + [str(x[0]) for x in (self._en_cok or [])][:len(self._sablon_cok["slotlar"]) - 1]
            metinler += [m] * (len(self._sablon_cok["slotlar"]) - len(metinler))
            ogeler = self._ya.sablondan_ogeler(self._sablon_cok, metinler)
            for i, o in enumerate(ogeler):
                o["id"] = f"y{int(self._t * 10)}_{i + 1}"; o["nick"] = {"maskeli": "k***23", "gercek": "izleyici", "yok": ""}[d["nick"]]
        else:
            o = self._oge(id_=f"y{int(self._t * 10)}")
            o["gecikme"] = d["gecikme"]
            ogeler = [o]
        for o in ogeler:
            o.pop("_itme", None)
        self._sonuc = {"yorumlar": ogeler, "baslangic_sn": float(d["baslangic"]),
                       "son": {"mod": d["son"], "kadar_sn": float(d["kadar"]) if d["son"] == "kadar" else None},
                       "sablon_kaydedildi": self._sablon_kayit}
        self.accept()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not isinstance(self.focusWidget(), QPushButton):
            self._onayla()
            return
        super().keyPressEvent(e)

    def done(self, r):
        super().done(r)
        if not self._bitti:
            self._bitti = True
            try:
                self._kapat_cb(self._sonuc if r == QDialog.Accepted else None)
            finally:
                pass


def uygula(proje, sonuc):
    """Diyalog sonucunu proje sözlüğüne işler (yerinde). -> eklenen yorum dizinleri."""
    from olayani.medya import yorum_anim as ya
    if not sonuc:
        return []
    so = proje["bolumler"]["son"]
    mod = (sonuc.get("son") or {}).get("mod", "kis")
    if mod == "yorumlar":
        so["ses_modu"] = "normal"
    elif mod == "kis":
        so["ses_modu"] = "azalarak"
    elif mod == "kadar":
        k = sonuc["son"].get("kadar_sn")
        if k is not None:
            so["bas"] = float(k)
            so["bit"] = max(float(so.get("bit", k)), float(k))
        so["ses_modu"] = "azalarak"
    ofset = max(0.0, float(sonuc["baslangic_sn"]) - float(so["bas"]))
    liste = proje["yorumlar"]["ogeler"]
    ilk = len(liste)
    for i, o in enumerate(sonuc["yorumlar"]):
        y = copy.deepcopy(o)
        y["gecikme"] = round(ofset + float(y.get("gecikme") or 0.0), 3)
        y["z"] = ilk + i
        liste.append(ya.normallestir(y))
    return list(range(ilk, len(liste)))
