"""Edit Konsolu sağ panel (CapCut gibi): seçili öğenin ayarları. Her alan proje değerine bağlıdır; değişiklik anında projeye (geri alınabilir adım)
yazılır, önizleme/çizelge canlı güncellenir. Metin gibi sürekli yazılan alanlar tek adımda birleşir."""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QBoxLayout, QColorDialog, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from arayuz.edit.edit_depo import ik, ik_piksel, sure_yaz
from arayuz.edit import koprusu
from arayuz.edit.yardimcilar import AiDugme, SayiKutusu, SecenekKarti
from arayuz.edit.komutlar import Islemler, son_kisim_uygula, son_secimi
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import Anahtar, BosDurum
from olayani.medya import edit_proje as ep, yorum_anim as ya

BASLIK = {"proje": ("film", "Proje"), "kamera": ("video", "Kamera"), "bolum": ("clapperboard", "Bölüm"), "klip": ("film", "Video klibi"), "kesilen": ("scissors", "Kesilen boşluk"),
          "kadraj": ("crop", "Kadraj"), "altyazi": ("captions", "Altyazı"), "yazi": ("type", "Yazı katmanı"), "ses": ("volume-2", "Ses"),
          "yorum": ("message", "Yorumlar"), "chat": ("message-square", "Chat kutusu")}
GIRIS_AD = {"belirme": "Belirme", "ansizin": "Ansızın", "isinlanma": "Işınlanma", "kayarak": "Kayarak", "sarsintili": "Sarsıntılı",
            "ziplama": "Zıplama", "ekran_disindan": "Ekran dışından", "yigin": "Yığın"}
YON_AD = {"sag": "Sağdan", "sol": "Soldan", "ust": "Üstten", "alt": "Alttan", "sag_ust": "Sağ üstten", "sol_ust": "Sol üstten",
          "sag_alt": "Sağ alttan", "sol_alt": "Sol alttan"}
KONUM_Y = {"Üst": 300, "Orta": 960, "Alt": 1380}
YAZI_TIPLERI = ["Noto Sans", "Inter", "DejaVu Sans", "Liberation Sans", "Arial", "Impact", "Montserrat", "Roboto", "Open Sans"]
VURGU_AD = {"yok": "Yok", "kelime_kelime": "Kelime kelime", "pop": "Pop"}


def _db_yuzde(db):
    return 100.0 * (10 ** (db / 20.0))


def _yuzde_db(y):
    return -60.0 if y <= 0.1 else 20.0 * math.log10(y / 100.0)


class _Kart(QFrame):
    def __init__(self, baslik=None):
        super().__init__()
        self.setObjectName("PanelKart")
        self.setStyleSheet(f"QFrame#PanelKart {{ background:transparent; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        self.k = QVBoxLayout(self)
        self.k.setContentsMargins(0, 12, 0, 12)
        self.k.setSpacing(8)
        if baslik:
            b = QLabel(baslik)
            b.setStyleSheet(f"{T.tip_qss('mikro')} color:{T.tok('metin3')}; background:transparent; border:none;")
            self.k.addWidget(b)


class _Satir(QWidget):
    """Etiket üstte, alan altta (dar panelde kesilme olmasın); hata yazısı için yer."""

    def __init__(self, etiket, alan, ipucu=None):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        self.e = QLabel(etiket)
        self.e.setWordWrap(True)
        self.e.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent;")
        self.e.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)        # sarılan etiket panele asgari genişlik dayatmaz
        v.addWidget(self.e)
        v.addWidget(alan)
        self.hata = QLabel("")
        self.hata.setWordWrap(True)
        self.hata.setStyleSheet(f"font-size:12px; color:{T.tok('hata')}; background:transparent;")
        self.hata.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self.hata.hide()
        v.addWidget(self.hata)
        if ipucu:
            self.setToolTip(ipucu)

    def hata_ata(self, m):
        self.hata.setText(m or "")
        self.hata.setVisible(bool(m))


class _YanYana(QWidget):
    """Widget'ları yan yana dizer; genişlik yetmezse dikey dizilime geçer. Alt widget'ların asgari genişliği panele dayatılmaz."""

    def __init__(self, widgetlar):
        super().__init__()
        self._h = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._h.setContentsMargins(0, 0, 0, 0)
        self._h.setSpacing(8)
        self._w = list(widgetlar)
        for x in self._w:
            x.setSizePolicy(QSizePolicy.Ignored, x.sizePolicy().verticalPolicy())
            if isinstance(x, QPushButton) and not x.toolTip():
                x.setToolTip(x.text().strip())
            self._h.addWidget(x, 1)

    def _yon_ayarla(self):
        gerek = sum(x.sizeHint().width() for x in self._w) + self._h.spacing() * (len(self._w) - 1)
        yon = QBoxLayout.LeftToRight if gerek <= self.width() else QBoxLayout.TopToBottom
        if self._h.direction() != yon:
            self._h.setDirection(yon)
            self.updateGeometry()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._yon_ayarla()

    def event(self, e):
        if e.type() == QEvent.LayoutRequest:           # düğme metni değişince ("✓ Kamera") yön yeniden hesaplanır: metin kesilmez
            self._yon_ayarla()
        return super().event(e)


class SagPanel(QScrollArea):
    istek = Signal(str, int)           # panelden pencereye: "studyo", "sifirla", "sec:<tur>" ...
    secim_istegi = Signal(str, int)

    def __init__(self, depo, islem, parent=None):
        super().__init__(parent)
        self.depo, self.islem = depo, islem
        self.zaman_al = lambda: 0.0
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setStyleSheet(f"QScrollArea {{ background:transparent; }} QScrollArea > QWidget > QWidget {{ background:transparent; }}"
                           f"QScrollBar:vertical {{ background:{T.tok('yuzey1')}; width:10px; margin:0; border-radius:5px; }}"
                           f"QScrollBar::handle:vertical {{ background:{T.tok('ayrac_guclu')}; min-height:40px; border-radius:5px; }}"
                           f"QScrollBar::handle:vertical:hover {{ background:{T.tok('metin3')}; }}"
                           f"QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}")
        self._icerik = QWidget()
        self.setWidget(self._icerik)
        self._v = QVBoxLayout(self._icerik)
        self._v.setContentsMargins(16, 0, 16, 8)
        self._v.setSpacing(8)
        self._tur, self._idx = "proje", -1
        self._yukluyor = False
        self._guncelleyiciler = []
        self._toast = lambda m: None
        self._onceki_sessiz_db = 0.0
        self.depo.degisti.connect(self._proje_degisti)

    # ------------------------------------------------------------ kurulum
    def goster(self, tur, idx=-1):
        tur = tur or "proje"
        if self.depo.proje is None:
            return
        self._tur, self._idx = tur, idx
        self._yeniden()

    def _yeniden(self):
        self.setUpdatesEnabled(False)
        self._yukluyor = True
        self._guncelleyiciler = []
        while self._v.count():
            it = self._v.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        {"proje": self._proje, "kamera": self._kamera, "bolum": self._bolum, "klip": self._klip, "kesilen": self._kesilen, "kadraj": self._kadraj, "altyazi": self._altyazi,
         "yazi": self._yazi, "ses": self._ses, "yorum": self._yorum, "chat": self._chat}.get(self._tur, self._proje)()
        self._v.addStretch(1)
        self._sigdir()
        self._guncelle()
        self._yukluyor = False
        self.setUpdatesEnabled(True)

    def _sigdir(self):
        """Düğmelerin metin genişliği panele asgari genişlik dayatmasın: dar panelde metin kesilir, tam hali ipucunda."""
        for b in self._icerik.findChildren(QPushButton):
            if b.maximumWidth() < 16777215:                  # genişliği sabit düğme (ör. ✦, Çıkar): olduğu gibi kalır
                continue
            b.setSizePolicy(QSizePolicy.Ignored, b.sizePolicy().verticalPolicy())
            if not b.toolTip() and b.text().strip():
                b.setToolTip(b.text().strip())

    def _proje_degisti(self):
        if self.depo.proje is None or self._yukluyor:
            return
        p = self.depo.proje
        sayi = {"altyazi": len(p["altyazi"]["parcalar"]), "yazi": len(p["yazilar"]), "yorum": len(p["yorumlar"]["ogeler"])}
        if self._tur in sayi and self._idx >= sayi[self._tur] or (self._tur == "kadraj" and self._idx >= len(p["kirpma"]["kareler"])):
            self._idx = -1 if self._tur in ("altyazi", "yazi", "yorum") else 0
            self._yeniden()
            return
        if self._liste_degisti():
            self._yeniden()
            return
        self._guncelle()

    def _liste_degisti(self):
        for l, getir in getattr(self, "_listeler", []):
            try:
                if l.count() != len(getir()):
                    return True
            except RuntimeError:
                return False
        return False

    def _guncelle(self):
        self._yukluyor = True
        try:
            for g in self._guncelleyiciler:
                g()
        finally:
            self._yukluyor = False

    # ------------------------------------------------------------ alan üreticileri
    def _ekle(self, w):
        self._v.addWidget(w)
        return w

    def _sayi(self, kart, etiket, lo, hi, al, ver, adim=0.1, ond=1, sonek="", komut="Değiştir", ipucu=None, anahtar=None):
        s = SayiKutusu()
        s.setRange(lo, hi)
        s.setSingleStep(adim)
        s.setDecimals(ond)
        s.setSuffix(sonek)
        satir = _Satir(etiket, s, ipucu)
        kart.k.addWidget(satir)

        def degisti(v):
            if self._yukluyor:
                return
            self.depo.uygula(komut, lambda p: ver(p, v), anahtar or f"{self._tur}{self._idx}{etiket}")
        s.valueChanged.connect(degisti)

        def yaz():
            try:
                v = al(self.depo.proje)
            except (IndexError, KeyError):
                return
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)
        self._guncelleyiciler.append(yaz)
        return s, satir

    def _cift_sure(self, kart, al_bas, al_bit, ver, komut, bas_et="Başlangıç (sn)", bit_et="Bitiş (sn)", D=None):
        """Başlangıç/Bitiş: bitiş başlangıçtan önceyse alan kırmızı çerçeveli hata gösterir, değer uygulanmaz."""
        D = D or self.depo.sure
        satir = QWidget()
        h = QHBoxLayout(satir)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        a, b = SayiKutusu(), SayiKutusu()
        for w in (a, b):
            w.setRange(0, D)
            w.setDecimals(2)
            w.setSingleStep(0.1)
        sa, sb = _Satir(bas_et, a), _Satir(bit_et, b)
        h.addWidget(sa)
        h.addWidget(sb)
        kart.k.addWidget(satir)

        def degisti():
            if self._yukluyor:
                return
            x, y = a.value(), b.value()
            if y <= x:
                sa.hata_ata("Başlangıç bitişten önce olmalı")
                a.hata_ata(True)
                return
            sa.hata_ata("")
            a.hata_ata(False)
            self.depo.uygula(komut, lambda p: ver(p, x, y), f"{self._tur}{self._idx}{komut}")
        a.valueChanged.connect(degisti)
        b.valueChanged.connect(degisti)

        def yaz():
            try:
                x, y = al_bas(self.depo.proje), al_bit(self.depo.proje)
            except (IndexError, KeyError):
                return
            for w, v in ((a, x), (b, y)):
                w.blockSignals(True)
                w.setValue(v)
                w.blockSignals(False)
            sa.hata_ata("")
            a.hata_ata(False)
        self._guncelleyiciler.append(yaz)
        return a, b

    def _metin(self, kart, etiket, al, ver, komut, yukseklik=70):
        t = QPlainTextEdit()
        t.setFixedHeight(yukseklik)
        t.setTabChangesFocus(True)
        kart.k.addWidget(_Satir(etiket, t))

        def degisti():
            if self._yukluyor:
                return
            m = t.toPlainText()
            self.depo.uygula(komut, lambda p: ver(p, m), f"{self._tur}{self._idx}metin")
        t.textChanged.connect(degisti)

        def yaz():
            try:
                m = al(self.depo.proje)
            except (IndexError, KeyError):
                return
            if t.toPlainText() != m:
                t.blockSignals(True)
                pos = t.textCursor().position()
                t.setPlainText(m)
                c = t.textCursor()
                c.setPosition(min(pos, len(m)))
                t.setTextCursor(c)
                t.blockSignals(False)
        self._guncelleyiciler.append(yaz)
        return t

    def _secici(self, kart, etiket, secenekler, al, ver, komut):
        """secenekler: [(anahtar, ad)]."""
        c = QComboBox()
        c.setFixedHeight(34)
        c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(8)
        c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for k, ad in secenekler:
            c.addItem(ad, k)
        kart.k.addWidget(_Satir(etiket, c))

        def degisti(i):
            if self._yukluyor:
                return
            self.depo.uygula(komut, lambda p: ver(p, c.itemData(i)))
        c.currentIndexChanged.connect(degisti)

        def yaz():
            try:
                v = al(self.depo.proje)
            except (IndexError, KeyError):
                return
            i = c.findData(v)
            c.blockSignals(True)
            if i < 0:
                c.addItem(str(v), v)
                i = c.count() - 1
            c.setCurrentIndex(i)
            c.blockSignals(False)
        self._guncelleyiciler.append(yaz)
        return c

    def _anahtar(self, kart, etiket, al, ver, komut):
        h = QHBoxLayout()
        h.setSpacing(8)
        e = QLabel(etiket)
        e.setWordWrap(True)
        e.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
        h.addWidget(e, 1)
        a = Anahtar(False)
        h.addWidget(a)
        w = QWidget()
        w.setLayout(h)
        h.setContentsMargins(0, 0, 0, 0)
        kart.k.addWidget(w)

        def degisti(v):
            if self._yukluyor:
                return
            self.depo.uygula(komut, lambda p: ver(p, bool(v)))
        a.toggled.connect(degisti)

        def yaz():
            v = bool(al(self.depo.proje))
            if a.isChecked() != v:
                a.blockSignals(True)
                a.setChecked(v)
                a._v = 1.0 if v else 0.0
                a.update()
                a.blockSignals(False)
        self._guncelleyiciler.append(yaz)
        return a

    def _renk(self, kart, etiket, al, ver, komut, alfa=False):
        b = QPushButton()
        b.setFixedHeight(34)
        b.setCursor(Qt.PointingHandCursor)
        kart.k.addWidget(_Satir(etiket, b))

        def boya():
            r = al(self.depo.proje) or "#000000"  # veri rengi (kullanıcı seçimi), arayüz rengi değil
            b.setText(r[:7].upper())
            ters = T.tok("zemin") if QColor(r[:7]).lightness() > 128 else T.tok("metin1")
            b.setStyleSheet(f"QPushButton {{ background:{r[:7]}; color:{ters}; border:1px solid {T.tok('ayrac_guclu')}; border-radius:{T.R_GIRIS}px; font-weight:600; }}")

        def sec():
            r = al(self.depo.proje) or "#FFFFFF"  # veri
            c = QColorDialog.getColor(QColor(r[:7]), self.window(), etiket, QColorDialog.DontUseNativeDialog)
            if c.isValid():
                h = c.name().upper()
                self.depo.uygula(komut, lambda p: ver(p, h))
        b.clicked.connect(sec)
        self._guncelleyiciler.append(boya)
        return b

    def _dugme(self, metin, cb, tur="ikincil", ikon_ad=None):
        b = QPushButton((" " + metin) if (ikon_ad and metin) else metin)
        if ikon_ad:
            b.setIcon(ik(ikon_ad, 16, T.tok('metin1')))
        b.setProperty("tur", tur)
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(36)
        b.clicked.connect(lambda: cb())
        return b

    def _ekle_ai(self, kart, metin, istek_ad, ai_idx, ai_ipucu):
        """"+ Ekle" düğmesi ve yanında küçük ✦ düğmesi (o öğeyi otomatik üretir)."""
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(self._dugme(metin, lambda: self.istek.emit(istek_ad, -1), "ikincil", "plus"), 1)
        a = AiDugme(ai_ipucu)
        a.setProperty("tur", "ikincil")
        a.setFixedSize(40, 36)
        a.clicked.connect(lambda: self.istek.emit("ai", ai_idx))
        h.addWidget(a)
        w = QWidget()
        w.setLayout(h)
        kart.k.addWidget(w)
        return w

    def _not(self, kart, metin, renk=None):
        l = QLabel(metin)
        l.setWordWrap(True)
        l.setStyleSheet(f"{T.tip_qss('kucuk')} color:{renk or T.tok('metin2')}; background:transparent;")
        kart.k.addWidget(l)
        return l

    def _liste(self, kart, getir, satir_metni, sec_tur, secili, yukseklik=120):
        """Seçilebilir liste (altyazı satır satır, yorumlar...)."""
        l = QListWidget()
        l.setFixedHeight(yukseklik)
        l.setStyleSheet(f"QListWidget {{ background:{T.tok('yuzey1')}; border:1px solid {T.tok('ayrac')}; border-radius:{T.R_GIRIS}px; }}"
                        f"QListWidget::item {{ padding:5px 8px; color:{T.tok('metin1')}; }}"
                        f"QListWidget::item:selected {{ background:{T.rgba('vurgu', .14)}; color:{T.tok('vurgu_metin')}; }}")
        for i, q in enumerate(getir()):
            l.addItem(QListWidgetItem(satir_metni(q, i)))
        if 0 <= secili < l.count():
            l.setCurrentRow(secili)

        def tikla(r):
            if not self._yukluyor and r >= 0 and r != self._idx:
                self.secim_istegi.emit(sec_tur, r)
        l.currentRowChanged.connect(tikla)
        kart.k.addWidget(l)
        self._listeler = getattr(self, "_listeler", [])
        self._listeler = [x for x in self._listeler if x[0] is not l] + [(l, getir)]

        def yaz():
            for i, q in enumerate(getir()):
                if i < l.count() and l.item(i).text() != satir_metni(q, i):
                    l.item(i).setText(satir_metni(q, i))
        self._guncelleyiciler.append(yaz)
        return l

    # ------------------------------------------------------------ sayfalar
    def _proje(self):
        from PySide6.QtCore import QSettings
        self._listeler = []
        pr = lambda: self.depo.proje      # noqa
        k = _Kart("Görünüm")
        # yerleşim: işaretli seçenekler [✓ Oyun] [Kamera] [Chat] (mantık Onizleme.yerlesim_ayarla'da; panel pencereye istek yollar)
        grup = {}
        for anahtar, ad, ip in (("oyun", "Oyun", "Oyun görüntüsü her zaman vardır"), ("kamera", "Kamera", "Kamera kutusu Short'ta üstte"), ("chat", "Chat", "Chat kutusu Short'ta altta")):
            b = QPushButton(ad)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(40)
            b.setProperty("tur", "ikincil")
            b.setToolTip(ip)
            b.setAccessibleName(ad)
            grup[anahtar] = b

        def yer_tikla(anahtar):
            if self._yukluyor:
                return
            if anahtar == "oyun":
                if grup["kamera"].isChecked() or grup["chat"].isChecked():
                    self.istek.emit("yerlesim", 0)            # yalnız oyun
                else:
                    self._guncelle()
                    self._toast("Oyun görüntüsü Short'ta her zaman vardır. Kamera ya da Chat işaretleyerek ekleyebilirsin.")
                return
            kam = grup["kamera"].isChecked()
            cht = grup["chat"].isChecked()
            self.istek.emit("yerlesim", (1 if kam else 0) | (2 if cht else 0))
        for anahtar, b in grup.items():
            b.clicked.connect(lambda _=False, a=anahtar: yer_tikla(a))
        k.k.addWidget(_Satir("Yerleşim", self._yan_yana(list(grup.values()))))

        def yaz_yer():
            _o, kam, cht = koprusu.yerlesim_secimi(self.depo.proje)
            for a, b in grup.items():
                v = True if a == "oyun" else (kam if a == "kamera" else cht)
                b.setChecked(v)
                b.setText(("✓ " if v else "") + b.accessibleName())
        self._guncelleyiciler.append(yaz_yer)
        ua = lambda p: p["kirpma"].get("ust_alt") or {}      # noqa
        s_oran, satir_oran = self._sayi(k, "Kamera yüksekliği (%)", 25, 40, lambda p: min(40, max(25, float(ua(p).get("ust_oran", 650 / 1920)) * 100)),
                                        lambda p, v: ua(p).__setitem__("ust_oran", round(v / 100, 4)) if ua(p) else None, 1, 0, komut="Kamera yüksekliği",
                                        ipucu="Kameranın Short'ta kapladığı üst bölüm.", anahtar="kamera_yukseklik")

        def oran_etkin():
            satir_oran.setEnabled(ep.kamera_aktif(self.depo.proje))
        self._guncelleyiciler.append(oran_etkin)
        self._anahtar(k, "Altyazı gelsin", lambda p: p["altyazi"]["aktif"], lambda p, v: p["altyazi"].__setitem__("aktif", v), "Altyazıyı aç/kapat")
        self._anahtar(k, "Yorumlar gelsin", lambda p: p["yorumlar"].get("aktif", True), lambda p, v: p["yorumlar"].__setitem__("aktif", v), "Yorumları aç/kapat")

        def kadraj(p):
            kr = p["kirpma"]["kareler"]
            t = self.zaman_al()
            return kr[min(range(len(kr)), key=lambda j: abs(kr[j]["t"] - t))]
        _, satir_zoom = self._sayi(k, "Yakınlaştırma (%)", 100, 600, lambda p: kadraj(p)["olcek"] * 100, lambda p, v: kadraj(p).__setitem__("olcek", v / 100), 5, 0,
                                   komut="Kadraj boyutu", ipucu="Sarı kutunun boyutu (yalnız oyun yerleşiminde).")
        self._guncelleyiciler.append(lambda: satir_zoom.setEnabled(not ep.kamera_aktif(self.depo.proje)))
        an = lambda p: p["bolumler"]["ana"]      # noqa
        self._anahtar(k, "Sessiz boşlukları kes", lambda p: an(p).get("bosluk_kes", False), lambda p, v: an(p).__setitem__("bosluk_kes", v), "Boşlukları kes")
        ayar = QSettings("OlayAni", "arayuz")
        g = Anahtar(bool(ayar.value("edit/guvenli_alan", False, type=bool)))
        g.toggled.connect(lambda v: (ayar.setValue("edit/guvenli_alan", bool(v)), self.istek.emit("guvenli", 1 if v else 0)))
        gh = QHBoxLayout()
        gh.setContentsMargins(0, 0, 0, 0)
        gl = QLabel("Güvenli alanı göster")
        gl.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
        gh.addWidget(gl, 1)
        gh.addWidget(g)
        gw = QWidget()
        gw.setLayout(gh)
        k.k.addWidget(gw)
        self._ekle(k)

        k = _Kart("Bölümler")
        self._bolumler_karti(k)
        self._ekle(k)

        k = _Kart("Videonun sonu")
        self._son_kartlari(k)
        self._ekle(k)

        k = _Kart("Ses")
        s_ = lambda p: p["ses"]      # noqa
        self._sayi(k, "Ses seviyesi (%)", 0, 200, lambda p: min(200.0, _db_yuzde(s_(p)["seviye_db"])), lambda p, v: s_(p).__setitem__("seviye_db", round(_yuzde_db(v), 2)),
                   5, 0, komut="Ses seviyesi", anahtar="ses_seviye")
        son = lambda p: p["bolumler"]["son"]      # noqa
        _, satir_az = self._sayi(k, "Kısılma süresi (sn)", 0, 10, lambda p: son(p)["azalma_sn"], lambda p, v: son(p).__setitem__("azalma_sn", v), 0.5, 1, komut="Kısılma süresi")
        self._guncelleyiciler.append(lambda: satir_az.setEnabled(self.depo.proje["bolumler"]["son"]["ses_modu"] == "azalarak"))
        self._ekle(k)

        k = _Kart("Çıkış")
        self._not(k, "1080x1920 dikey, 30 kare/sn (sabit).")
        self._not(k, "Değişiklikler 30 sn'de bir otomatik yedeklenir. Kaydet: Ctrl+S.")
        self._ekle(k)

    @staticmethod
    def _yan_yana(widgetlar):
        """Yan yana düğmeler; sığmazsa alt alta iner (panel yatayda taşmaz), metin kesilirse ipucunda tam görünür."""
        return _YanYana(widgetlar)

    def _bolumler_karti(self, k):
        """Kanca / Ana akış / Son: her biri eklenip çıkarılır (silinen bölüm geri gelir). Çıkarılan bölüm yalnız videodan çıkar, kaynakta durur."""
        satirlar = {}
        for n, (ad, etiket, ai) in enumerate((("kanca", "Kanca", True), ("ana", "Ana akış", False), ("son", "Son", False))):
            h = QHBoxLayout()
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            et = QLabel(etiket)
            et.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
            durum = QLabel("")
            durum.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent;")
            durum.setWordWrap(True)
            for lb in (et, durum):
                lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            sol = QVBoxLayout()
            sol.setSpacing(0)
            sol.addWidget(et)
            sol.addWidget(durum)
            h.addLayout(sol, 1)
            b = self._dugme("", lambda x=ad: self._bolum_degistir(x), "ikincil")
            b.setFixedWidth(84)
            h.addWidget(b)
            a = None
            if ai:
                a = AiDugme("Kancayı otomatik üret")
                a.setProperty("tur", "ikincil")
                a.setFixedSize(40, 36)
                a.clicked.connect(lambda: self.istek.emit("ai", 3))
                h.addWidget(a)
            w = QWidget()
            w.setLayout(h)
            k.k.addWidget(w)
            satirlar[ad] = (durum, b)

        def yaz():
            p = self.depo.proje
            for ad, (durum, b) in satirlar.items():
                var = koprusu.bolum_var(p, ad)
                bl = p["bolumler"][ad]
                durum.setText(f"{bl['bit'] - bl['bas']:.1f} sn · kaynakta {sure_yaz(bl['bas'], True)}" if var else "Videoda yok")
                b.setText("Çıkar" if var else "+ Ekle")
                b.setVisible(not (ad == "ana" and var))
                b.setToolTip(f"{ad} bölümünü videodan çıkar (geri alınabilir)" if var else f"{ad} bölümünü oynatma çizgisinden başlayarak geri ekle")
        self._guncelleyiciler.append(yaz)

    def _bolum_degistir(self, ad):
        if self._yukluyor or self.depo.proje is None:
            return
        if koprusu.bolum_var(self.depo.proje, ad):
            etiket = {"kanca": "Kanca", "ana": "Ana akış", "son": "Son"}[ad]
            self.depo.uygula(f"{etiket} bölümünü çıkar", lambda p: koprusu.bolum_kaldir(p, ad))
        else:
            self.istek.emit("bolum_ekle", ("kanca", "ana", "son").index(ad))

    def _son_kartlari(self, k):
        """Videonun sonu: 3 büyük seçenek. Kartlar içeriğe göre yükselir; bitiş anı kutusu yalnız "Seçilen yere kadar oynat" seçiliyken görünür."""
        SEC = [("yorumlar", "Yorumlar gelsin", "message-square", "Video normal sürer, yorumlar sonda gelir. Ses kısılmaz."),
               ("kisarak", "Sesi kısarak bitir", "volume-1", "Yorumlar gelirken ses azar azar kısılır ve video biter."),
               ("yere_kadar", "Seçilen yere kadar oynat", "scissors", "Video seçtiğin saniyeye kadar oynar, yorumlar oradan başlar.")]
        ADLAR = {"yorumlar": "Yorumlar gelsin", "kisarak": "Sesi kısarak bitir", "yere_kadar": "Seçilen yere kadar oynat"}
        kartlar = {}
        for anahtar, ad, ikon_ad, acik in SEC:
            c = SecenekKarti(ad, acik, ikon_ad)
            kartlar[anahtar] = c
            k.k.addWidget(c)
        zs = SayiKutusu()
        zs.setDecimals(1)
        zs.setSingleStep(0.5)
        zs.setSuffix(" sn")
        zal = self._dugme("Çizgiden al", lambda: zs.setValue(round(self.zaman_al(), 1)), "ikincil")
        zh = QHBoxLayout()
        zh.setContentsMargins(0, 0, 0, 0)
        zh.addWidget(zs, 1)
        zh.addWidget(zal)
        zw = QWidget()
        zw.setLayout(zh)
        zsatir = _Satir("Videonun biteceği an (kaynak saniyesi)", zw, "Çizelgede oynatma çizgisini koyup [Çizgiden al] da diyebilirsin.")
        k.k.addWidget(zsatir)
        self._zaman_kutusu = zs

        def aralik():
            an, D = self.depo.proje["bolumler"]["ana"], float(self.depo.proje["kaynak"]["sure"])
            lo = round(an["bas"] + 0.5, 1)
            hi = max(lo, round(D - 0.5, 1))
            return lo, hi

        def varsayilan():
            lo, hi = aralik()
            return min(max(round(self.depo.proje["bolumler"]["ana"]["bit"], 1), lo), hi)

        def uygula(a, sn=None):
            if self._yukluyor:
                return
            if a == "yere_kadar":
                sn = zs.value() if sn is None and son_secimi(self.depo.proje) == "yere_kadar" else (varsayilan() if sn is None else sn)
            else:
                sn = None
            try:
                tmp = ep.kopya(self.depo.proje)
                son_kisim_uygula(tmp, a, sn)
            except ValueError as ex:
                self._toast(str(ex))
                self._guncelle()
                return
            self.depo.uygula(ADLAR[a], lambda p: son_kisim_uygula(p, a, sn))
        for a, c in kartlar.items():
            c.tiklandi.connect(lambda x=a: uygula(x))

        def yaz():
            sec = son_secimi(self.depo.proje)
            for a, c in kartlar.items():
                c.secili_ata(a == sec)
            zsatir.setVisible(sec == "yere_kadar")
            lo, hi = aralik()
            zs.blockSignals(True)
            zs.setRange(lo, hi)
            zs.setValue(self.depo.proje["bolumler"]["ana"]["bit"] if sec == "yere_kadar" else varsayilan())
            zs.blockSignals(False)
        self._guncelleyiciler.append(yaz)
        zs.editingFinished.connect(lambda: uygula("yere_kadar", zs.value()) if son_secimi(self.depo.proje) == "yere_kadar" and not self._yukluyor else None)

    def _kamera(self):
        self._listeler = []
        k = _Kart("Kamera")
        ua = lambda p: p["kirpma"].get("ust_alt") or {}      # noqa

        def kb(p):
            W, H = float(p["kaynak"]["genislik"]), float(p["kaynak"]["yukseklik"])
            q = ua(p).get("kamera") or {"x": 0, "y": 0, "w": 0, "h": 0}
            x, y, w, h = (float(q[a]) for a in "xywh")
            return (x * W, y * H, w * W, h * H) if max(x, y, w, h) <= 1.0 else (x, y, w, h)

        def koy(p, **d):
            W, H = float(p["kaynak"]["genislik"]), float(p["kaynak"]["yukseklik"])
            x, y, w, h = kb(p)
            oran = w / max(1.0, h)
            if "w" in d:
                w = min(max(64.0, d["w"]), W * 0.6)
                h = w / oran
            x, y = d.get("x", x), d.get("y", y)
            h = min(max(64.0, h), H * 0.6)
            x, y = min(max(0.0, x), W - w), min(max(0.0, y), H - h)
            u = dict(ua(p))
            u["kamera"] = {"x": float(round(x)), "y": float(round(y)), "w": float(round(w)), "h": float(round(h))}
            p["kirpma"]["mod"], p["kirpma"]["ust_alt"] = "ust_alt", u
        W, H = self.depo.proje["kaynak"]["genislik"], self.depo.proje["kaynak"]["yukseklik"]
        self._anahtar(k, "Kamera göster", lambda p: ep.kamera_aktif(p), lambda p, v: self.istek.emit("kamera_ac", 1 if v else 0), "Kamera düzeni")
        self._sayi(k, "X konumu (piksel)", 0, W, lambda p: kb(p)[0], lambda p, v: koy(p, x=v), 2, 0, komut="Kamera konumu", anahtar="kamera_x")
        self._sayi(k, "Y konumu (piksel)", 0, H, lambda p: kb(p)[1], lambda p, v: koy(p, y=v), 2, 0, komut="Kamera konumu", anahtar="kamera_y")
        self._sayi(k, "Boyut: genişlik (piksel)", 64, W * 0.6, lambda p: kb(p)[2], lambda p, v: koy(p, w=v), 2, 0, komut="Kamera boyutu", anahtar="kamera_w")
        k.k.addWidget(self._dugme("Yüzü bul", lambda: self.istek.emit("yuz_bul", -1), "ikincil", "eye"))
        self._not(k, "Mavi kutuyu önizlemede sürükleyerek taşı, köşelerinden boyutlandır. Yüz bulunamazsa kutuyu elle yerleştir.")
        self._ekle(k)

    def _chat(self):
        """Chat kutusu: ham videoda (turuncu) kutu; Short'ta altta görünür."""
        self._listeler = []
        k = _Kart("Chat kutusu")
        W, H = self.depo.proje["kaynak"]["genislik"], self.depo.proje["kaynak"]["yukseklik"]

        def kb(p):
            c = koprusu.chat_kutusu(p) or {"x": 0, "y": 0, "w": 0, "h": 0}
            x, y, w, h = (float(c[a]) for a in "xywh")
            return (x * W, y * H, w * W, h * H) if max(x, y, w, h) <= 1.0 else (x, y, w, h)

        def koy(p, **d):
            x, y, w, h = kb(p)
            koprusu.chat_yaz(p, {"x": d.get("x", x), "y": d.get("y", y), "w": d.get("w", w), "h": d.get("h", h)}, True)
        self._anahtar(k, "Chat göster", lambda p: koprusu.chat_acik(p), lambda p, v: self.istek.emit("yerlesim", (1 if ep.kamera_aktif(p) else 0) | (2 if v else 0)), "Chat düzeni")
        self._sayi(k, "X konumu (piksel)", 0, W, lambda p: kb(p)[0], lambda p, v: koy(p, x=v), 2, 0, komut="Chat konumu", anahtar="chat_x")
        self._sayi(k, "Y konumu (piksel)", 0, H, lambda p: kb(p)[1], lambda p, v: koy(p, y=v), 2, 0, komut="Chat konumu", anahtar="chat_y")
        self._sayi(k, "Genişlik (piksel)", 64, W, lambda p: kb(p)[2], lambda p, v: koy(p, w=v), 2, 0, komut="Chat boyutu", anahtar="chat_w")
        self._sayi(k, "Yükseklik (piksel)", 64, H, lambda p: kb(p)[3], lambda p, v: koy(p, h=v), 2, 0, komut="Chat boyutu", anahtar="chat_h")
        self._not(k, "Turuncu kutuyu ham videoda sürükleyerek taşı, kenarlarından boyutlandır. Kaynak videoda chat görünmüyorsa Chat'i kapat.")
        self._ekle(k)

    def _mod_dugmeleri(self, kart, secenekler, al, ver, komut):
        """Tüm seçenekler açık görünen seçim düğmeleri (açılır liste yerine)."""
        grup = []
        for anahtar, ad, aciklama in secenekler:
            b = QPushButton(ad)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(38)
            b.setToolTip(aciklama)
            b.setStyleSheet(f"QPushButton {{ background:{T.tok('yuzey1')}; color:{T.tok('metin1')}; border:1px solid {T.tok('ayrac')}; border-radius:{T.R_GIRIS}px; padding:0 10px; text-align:left; }}"
                            f"QPushButton:hover {{ background:{T.tok('yuzey3')}; }}"
                            f"QPushButton:checked {{ background:{T.rgba('vurgu', .14)}; color:{T.tok('vurgu_metin')}; border:1px solid {T.tok('vurgu_metin')}; font-weight:600; }}")
            b.clicked.connect(lambda _=False, a=anahtar: None if self._yukluyor else self.depo.uygula(komut, lambda p: ver(p, a)))
            kart.k.addWidget(b)
            grup.append((anahtar, b))

        def yaz():
            v = al(self.depo.proje)
            for a, b in grup:
                b.setChecked(a == v)
        self._guncelleyiciler.append(yaz)

    def _son_secenekleri(self, k):
        son = lambda p: p["bolumler"]["son"]      # noqa
        self._mod_dugmeleri(k, [("azalarak", "Azar azar kıs ve bitir", "Yorumlar gelirken ses yavaşça kısılır ve video biter."),
                                ("normal", "Seçilen noktaya kadar oyna", "Ses kısılmaz; video, aşağıda seçtiğin kaynak anına kadar normal oynar.")],
                           lambda p: son(p)["ses_modu"], lambda p, v: son(p).__setitem__("ses_modu", v), "Son ses seçeneği")
        _, s_azalma = self._sayi(k, "Kısılma süresi (sn)", 0, 10, lambda p: son(p)["azalma_sn"], lambda p, v: son(p).__setitem__("azalma_sn", v), 0.5, 1, komut="Kısılma süresi")
        _, s_bit = self._sayi(k, "Video şu kaynak anına kadar oynar (sn)", 0, self.depo.sure, lambda p: son(p)["bit"],
                              lambda p, v: son(p).__setitem__("bit", max(v, son(p)["bas"] + 0.2)), 0.5, 1, komut="Son bölümün bitişi",
                              ipucu="Zaman çizelgesinde Son bölümün sağ kenarını sürükleyerek de ayarlayabilirsin.")
        sl = QSlider(Qt.Horizontal)
        sl.setRange(-60, 0)
        sl.setFixedHeight(28)
        sl.setStyleSheet(f"QSlider::groove:horizontal {{ height:4px; background:{T.tok('ayrac_guclu')}; border-radius:2px; }}"
                         f"QSlider::sub-page:horizontal {{ background:{T.tok('vurgu_metin')}; border-radius:2px; }}"
                         f"QSlider::handle:horizontal {{ background:{T.tok('vurgu_metin')}; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}")
        et = QLabel("")
        et.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
        satir = QWidget()
        sh = QHBoxLayout(satir)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(sl, 1)
        sh.addWidget(et)
        k.k.addWidget(_Satir("Kısılma seviyesi (-60 tam sessiz, 0 kısılmaz)", satir))

        def yaz_h():
            v = int(round(self.depo.proje["bolumler"]["son"].get("azalma_hedef_db", -60.0)))
            sl.blockSignals(True)
            sl.setValue(v)
            sl.blockSignals(False)
            et.setText("sessiz" if v <= -60 else f"{v} dB")
        sl.valueChanged.connect(lambda v: None if self._yukluyor else self.depo.uygula(
            "Kısılma seviyesi", lambda p: p["bolumler"]["son"].__setitem__("azalma_hedef_db", float(v)), "azalma_hedef"))
        self._guncelleyiciler.append(yaz_h)
        satir_k = k.k.itemAt(k.k.count() - 1).widget()

        def gorunur():
            azal = self.depo.proje["bolumler"]["son"]["ses_modu"] == "azalarak"
            for w in (s_azalma, satir_k):
                w.setVisible(azal)
            s_bit.setVisible(not azal)
        self._guncelleyiciler.append(gorunur)
        self._not(k, "Ses azar azar kısılacak. Normal seçersen video, Son bölümün bittiği noktaya kadar sesli oynar.")

    def _bolum(self):
        self._listeler = []
        n = max(0, min(2, self._idx))
        ad = ("kanca", "ana", "son")[n]
        etiket = ("Kanca", "Ana akış", "Son")[n]
        k = _Kart(etiket)
        self._not(k, {0: "Videonun açılış parçası. Kaynakta hangi an olduğunu seç.",
                      1: "Videonun asıl akışı; kenarları sürükleyerek kaynaktan hangi parçanın alınacağını seç.",
                      2: "Yorumların geldiği kısım. Tepki tekrarlanmaz; video devam eder, yorumlar bu sırada gelir."}[n])
        self._cift_sure(k, lambda p: p["bolumler"][ad]["bas"], lambda p: p["bolumler"][ad]["bit"],
                        lambda p, a, b: p["bolumler"][ad].update({"bas": a, "bit": b}), f"{etiket} aralığı", "Kaynakta başlangıç (sn)", "Kaynakta bitiş (sn)")
        if not koprusu.bolum_var(self.depo.proje, ad):
            k.k.addWidget(self._dugme(f"{etiket} bölümünü ekle", lambda: self.istek.emit("bolum_ekle", n), "birincil", "plus"))
        self._sure_et = self._not(k, "")
        self._guncelleyiciler.append(lambda: self._sure_et.setText(f"Süre: {self.depo.proje['bolumler'][ad]['bit'] - self.depo.proje['bolumler'][ad]['bas']:.1f} sn"))
        if n == 1:
            self._not(k, "Ana akış ile Son bölüm bağlıdır: ana akışın sonunu kaydırınca Son bölümün başı da kayar. Alt tuşuyla bağımsız oynat.")
        self._ekle(k)
        if n == 2:
            k2 = _Kart("Ses")
            self._son_secenekleri(k2)
            self._ekle(k2)

    def _klip(self):
        self._listeler = []
        k = _Kart("Video klibi")
        kl = Islemler.klipler(self.depo.proje)
        if 0 <= self._idx < len(kl):
            a, b = kl[self._idx]
            self._not(k, f"Kaynakta {sure_yaz(a, True)} → {sure_yaz(b, True)}  ({b - a:.1f} sn)")
        self._not(k, "Bu bölümü silersen video kısalır. Geri alabilirsin.")
        k.k.addWidget(self._dugme("Bu klibi sil", lambda: self.istek.emit("sil", self._idx), "tehlike", "trash-2"))
        self._ekle(k)

    def _kesilen(self):
        self._listeler = []
        k = _Kart("Kesilen boşluk")
        kes = self.depo.proje["bolumler"]["ana"].get("kesilenler") or []
        if 0 <= self._idx < len(kes):
            a, b = kes[self._idx]
            self._not(k, f"Kaynakta {sure_yaz(a, True)} → {sure_yaz(b, True)} videodan çıkarıldı.")
        k.k.addWidget(self._dugme("Geri getir", lambda: self.istek.emit("sil", self._idx), "ikincil", "rotate-ccw"))
        self._ekle(k)

    def _kadraj(self):
        self._listeler = []
        i = max(0, self._idx)
        kr = lambda p: p["kirpma"]["kareler"][min(i, len(p["kirpma"]["kareler"]) - 1)]      # noqa
        k = _Kart(f"Anahtar kare {i + 1} / {len(self.depo.proje['kirpma']['kareler'])}")
        self._sayi(k, "X konumu (%)", 0, 100, lambda p: kr(p)["cx"] * 100, lambda p, v: kr(p).__setitem__("cx", v / 100), 1, 0, komut="Kadraj konumu")
        self._sayi(k, "Yakınlaştırma (%)", 100, 600, lambda p: kr(p)["olcek"] * 100, lambda p, v: kr(p).__setitem__("olcek", v / 100), 5, 0, komut="Kadraj boyutu")
        self._sayi(k, "Anın zamanı (sn)", 0, self.depo.sure, lambda p: kr(p)["t"], lambda p, v: (kr(p).__setitem__("t", v), p["kirpma"]["kareler"].sort(key=lambda z: z["t"])), 0.1, 2,
                   komut="Anahtar kare zamanı")
        self._not(k, "Kutu bu anahtar kareler arasında yumuşakça geçer. Tek anahtar kare varsa kadraj sabit kalır.")
        h = QHBoxLayout()
        h.setSpacing(8)
        h.addWidget(self._dugme("Anahtar kare ekle", lambda: self.istek.emit("anahtar_ekle", -1), "ikincil", "diamond"), 1)
        sil = self._dugme("", lambda: self.istek.emit("sil", i), "ikincil", "trash-2")          # yalnız simge: "Anahtar kare ekle" tam sığar
        sil.setFixedWidth(44)
        sil.setToolTip("Bu anahtar kareyi sil")
        sil.setAccessibleName("Anahtar kareyi sil")
        h.addWidget(sil)
        w = QWidget()
        w.setLayout(h)
        h.setContentsMargins(0, 0, 0, 0)
        k.k.addWidget(w)
        k.k.addWidget(self._dugme("Kadrajı ortala", lambda: self.istek.emit("ortala", -1), "hayalet", "crop-box"))
        k.k.addWidget(self._dugme("Otomatik kadrajla", lambda: self.istek.emit("ai", 4), "ikincil", "sparkles"))
        self._ekle(k)

    def _altyazi(self):
        self._listeler = []
        k = _Kart("Altyazı parçaları")
        self._anahtar(k, "Altyazı gelsin", lambda p: p["altyazi"]["aktif"], lambda p, v: p["altyazi"].__setitem__("aktif", v), "Altyazıyı aç/kapat")
        pc = lambda: self.depo.proje["altyazi"]["parcalar"]      # noqa
        if not pc():
            self._not(k, "Henüz altyazı yok. Bir şey ekle ya da bu kısmı boş bırak.")
        else:
            self._liste(k, pc, lambda q, i: f"{sure_yaz(q['bas'])}  {q['metin'].splitlines()[0] if q['metin'] else '(boş)'}", "altyazi", self._idx)
        self._ekle_ai(k, "Altyazı ekle", "altyazi_ekle", 0, "Altyazıyı otomatik üret (konuşmadan)")
        self._ekle(k)
        i = self._idx
        if 0 <= i < len(pc()):
            k = _Kart("Seçili altyazı")
            self._metin(k, "Metin (her satır ayrı satır)", lambda p: p["altyazi"]["parcalar"][i]["metin"],
                        lambda p, m: p["altyazi"]["parcalar"][i].__setitem__("metin", m), "Altyazı metnini değiştir")
            self._cift_sure(k, lambda p: p["altyazi"]["parcalar"][i]["bas"], lambda p: p["altyazi"]["parcalar"][i]["bit"],
                            lambda p, a, b: p["altyazi"]["parcalar"][i].update({"bas": a, "bit": b}), "Altyazı zamanı")
            k.k.addWidget(self._dugme("Bu altyazıyı sil", lambda: self.istek.emit("sil", i), "ikincil", "trash-2"))
            self._ekle(k)
        self._altyazi_stili()

    def _altyazi_stili(self):
        st = lambda p: p["altyazi"]["stil"]      # noqa
        k = _Kart("Stil (bütün altyazılara uygulanır)")
        aileler = set(QFontDatabase.families())
        sec = [(a, a) for a in YAZI_TIPLERI if a in aileler] or [("Noto Sans", "Noto Sans")]
        self._secici(k, "Yazı tipi", sec, lambda p: st(p)["yazi_tipi"], lambda p, v: st(p).__setitem__("yazi_tipi", v), "Yazı tipi")
        self._sayi(k, "Boyut", 12, 300, lambda p: st(p)["boyut"], lambda p, v: st(p).__setitem__("boyut", v), 2, 0, komut="Altyazı boyutu")
        self._renk(k, "Renk", lambda p: st(p)["renk"], lambda p, v: st(p).__setitem__("renk", v), "Altyazı rengi")
        self._renk(k, "Çerçeve rengi", lambda p: st(p)["kenar_renk"], lambda p, v: st(p).__setitem__("kenar_renk", v), "Altyazı çerçeve rengi")
        self._sayi(k, "Çerçeve kalınlığı", 0, 20, lambda p: st(p)["kenar_kalinlik"], lambda p, v: st(p).__setitem__("kenar_kalinlik", v), 0.5, 1, komut="Çerçeve kalınlığı")
        self._anahtar(k, "Arka kutu", lambda p: st(p).get("arka_kutu") is not None,
                      lambda p, v: st(p).__setitem__("arka_kutu", "#000000AA" if v else None), "Altyazı arka kutusu")  # veri
        self._secici(k, "Konum", [(v, a) for a, v in KONUM_Y.items()],
                     lambda p: min(KONUM_Y.values(), key=lambda y: abs(y - st(p)["konum_y"])) if abs(min(KONUM_Y.values(), key=lambda y: abs(y - st(p)["konum_y"])) - st(p)["konum_y"]) < 1 else st(p)["konum_y"],
                     lambda p, v: st(p).__setitem__("konum_y", v), "Altyazı konumu")
        self._sayi(k, "İnce ayar (yukarıdan px)", 0, 1920, lambda p: st(p)["konum_y"], lambda p, v: st(p).__setitem__("konum_y", v), 10, 0, komut="Altyazı konumu")
        self._secici(k, "Kelime vurgusu", list(VURGU_AD.items()), lambda p: st(p)["vurgu"], lambda p, v: st(p).__setitem__("vurgu", v), "Kelime vurgusu")
        self._ekle(k)

    def _yazi(self):
        self._listeler = []
        k = _Kart("Yazı katmanları")
        yz = lambda: self.depo.proje["yazilar"]      # noqa
        if not yz():
            self._not(k, "Henüz yazı yok. Ekranda görünecek bir yazı ekleyebilirsin.")
        else:
            self._liste(k, yz, lambda q, i: f"{sure_yaz(q['bas'])}  {q['metin']}", "yazi", self._idx, 90)
        self._ekle_ai(k, "Yazı ekle", "yazi_ekle", 1, "Yazıyı otomatik öner")
        self._ekle(k)
        i = self._idx
        if 0 <= i < len(yz()):
            q = lambda p: p["yazilar"][i]      # noqa
            k = _Kart("Seçili yazı")
            self._metin(k, "Metin", lambda p: q(p)["metin"], lambda p, m: q(p).__setitem__("metin", m or " "), "Yazıyı değiştir", 56)
            self._cift_sure(k, lambda p: q(p)["bas"], lambda p: q(p)["bit"], lambda p, a, b: q(p).update({"bas": a, "bit": b}), "Yazı zamanı")
            self._sayi(k, "Boyut", 12, 400, lambda p: q(p)["boyut"], lambda p, v: q(p).__setitem__("boyut", v), 4, 0, komut="Yazı boyutu")
            self._sayi(k, "Yatay konum (px)", -500, 1600, lambda p: q(p)["x"], lambda p, v: q(p).__setitem__("x", v), 10, 0, komut="Yazı konumu")
            self._sayi(k, "Dikey konum (px)", -500, 2400, lambda p: q(p)["y"], lambda p, v: q(p).__setitem__("y", v), 10, 0, komut="Yazı konumu")
            self._renk(k, "Renk", lambda p: q(p)["renk"], lambda p, v: q(p).__setitem__("renk", v), "Yazı rengi")
            k.k.addWidget(self._dugme("Bu yazıyı sil", lambda: self.istek.emit("sil", i), "ikincil", "trash-2"))
            self._ekle(k)

    def _ses(self):
        self._listeler = []
        k = _Kart("Ses")
        s = lambda p: p["ses"]      # noqa
        sl = QSlider(Qt.Horizontal)
        sl.setRange(0, 200)
        sl.setFixedHeight(28)
        sl.setStyleSheet(f"QSlider::groove:horizontal {{ height:4px; background:{T.tok('ayrac_guclu')}; border-radius:2px; }}"
                         f"QSlider::sub-page:horizontal {{ background:{T.tok('vurgu_metin')}; border-radius:2px; }}"
                         f"QSlider::handle:horizontal {{ background:{T.tok('vurgu_metin')}; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}")
        et = QLabel("")
        et.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
        satir = QWidget()
        h = QHBoxLayout(satir)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(sl, 1)
        h.addWidget(et)
        k.k.addWidget(_Satir("Ses seviyesi", satir))

        def degisti(v):
            if self._yukluyor:
                return
            et.setText(f"%{v}")
            self.depo.uygula("Ses seviyesi", lambda p: s(p).__setitem__("seviye_db", round(_yuzde_db(v), 2)), "ses_seviye")
        sl.valueChanged.connect(degisti)

        def yaz():
            y = int(round(min(200.0, _db_yuzde(s(self.depo.proje)["seviye_db"]))))
            sl.blockSignals(True)
            sl.setValue(y)
            sl.blockSignals(False)
            et.setText(f"%{y}")
        self._guncelleyiciler.append(yaz)

        def sessiz_ver(p, v):
            if v:
                self._onceki_sessiz_db = s(p)["seviye_db"] if s(p)["seviye_db"] > -59 else 0.0
                s(p)["seviye_db"] = -60.0
            else:
                s(p)["seviye_db"] = self._onceki_sessiz_db
        self._anahtar(k, "Sessiz", lambda p: s(p)["seviye_db"] <= -59.9, sessiz_ver, "Sesi kapat/aç")
        self._sayi(k, "Giriş yumuşatma (sn)", 0, 5, lambda p: s(p)["giris_fade_sn"], lambda p, v: s(p).__setitem__("giris_fade_sn", v), 0.05, 2, komut="Giriş yumuşatma")
        self._sayi(k, "Çıkış yumuşatma (sn)", 0, 10, lambda p: s(p)["cikis_fade_sn"], lambda p, v: s(p).__setitem__("cikis_fade_sn", v), 0.05, 2, komut="Çıkış yumuşatma")
        self._ekle(k)
        k = _Kart("Yorumlar gelirken ses")
        self._son_secenekleri(k)
        self._ekle(k)

    def _yorum(self):
        self._listeler = []
        k = _Kart("Yorum şablonu")
        try:
            sab = ya.listele()
        except Exception:        # noqa
            sab = []
        c = QComboBox()
        c.setFixedHeight(34)
        c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(8)
        c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        for d in sab:
            c.addItem(d["ad"], d["id"])
        mevcut = self.depo.proje["yorumlar"].get("sablon_id")
        if mevcut and c.findData(mevcut) >= 0:
            c.setCurrentIndex(c.findData(mevcut))
        k.k.addWidget(_Satir("Şablon", c))
        k.k.addWidget(self._dugme("Şablonu uygula", lambda: self._sablon_uygula(c.currentData()), "birincil", "wand-2"))
        k.k.addWidget(self._dugme("Stüdyoyu aç", lambda: self.istek.emit("studyo", -1), "ikincil", "external-link"))
        self._not(k, "Şablon, yorumların nereden ve nasıl geleceğini belirler. Stüdyoda her yorumu tek tek yerleştirip kendi şablonunu kaydedebilirsin.")
        self._ekle(k)
        k = _Kart("Yorumlar")
        og = lambda: self.depo.proje["yorumlar"]["ogeler"]      # noqa
        if not og():
            self._not(k, "Henüz yorum yok. Bir yorum ekle ya da şablon uygula.")
        else:
            self._liste(k, og, lambda q, i: f"{q.get('nick') or 'izleyici'}: {q.get('metin', '')}", "yorum", self._idx, 110)
        self._ekle_ai(k, "Yorum ekle", "yorum_ekle", 2, "Yorumları chat'ten otomatik seç")
        self._ekle(k)
        i = self._idx
        if 0 <= i < len(og()):
            q = lambda p: p["yorumlar"]["ogeler"][i]      # noqa
            k = _Kart("Seçili yorum")
            self._metin(k, "Yorum metni", lambda p: q(p).get("metin", ""), lambda p, m: q(p).update({"metin": m}), "Yorumu değiştir", 56)
            self._sayi(k, "Gecikme (sn, Son bölüm başından)", 0, 60, lambda p: q(p).get("gecikme", 0.0), lambda p, v: q(p).__setitem__("gecikme", v), 0.1, 2, komut="Yorum gecikmesi")
            self._secici(k, "Giriş", list(GIRIS_AD.items()), lambda p: q(p).get("giris", {}).get("tur", "belirme"),
                         lambda p, v: q(p).__setitem__("giris", {**q(p).get("giris", {}), "tur": v}), "Yorum girişi")
            self._secici(k, "Yön (uçarak/kayarak)", list(YON_AD.items()), lambda p: q(p).get("giris", {}).get("yon", "sag"),
                         lambda p, v: q(p).__setitem__("giris", {**q(p).get("giris", {}), "yon": v}), "Yorum yönü")
            self._sayi(k, "Giriş süresi (sn)", 0, 5, lambda p: q(p).get("giris", {}).get("sure", 0.3),
                       lambda p, v: q(p).__setitem__("giris", {**q(p).get("giris", {}), "sure": v}), 0.1, 2, komut="Yorum giriş süresi")
            k.k.addWidget(self._dugme("Bu yorumu sil", lambda: self.istek.emit("sil", i), "ikincil", "trash-2"))
            self._ekle(k)

    def _sablon_uygula(self, sid):
        if not sid:
            return
        p = self.depo.proje
        son = p["bolumler"]["son"]
        if son["bit"] <= son["bas"]:
            self._toast("Yorumlar Son bölümde görünür. Önce Son bölümüne bir aralık ver.")
            return
        eski = p["yorumlar"]["ogeler"]
        metinler = [{"metin": o.get("metin", ""), "nick": o.get("nick"), "nick_renk": o.get("nick_renk"), "png": o.get("png"),
                     "w": o.get("w", 820), "h": o.get("h", 110)} for o in eski] or [{"metin": m, "nick": "izleyici"} for m in ("oha", "KEKW", "sjsjsj", "yok artık", "ne oluyor")]
        try:
            yeni = ya.sablondan_ogeler(sid, metinler, bolum_sure=son["bit"] - son["bas"])
        except Exception as e:        # noqa
            self._toast(f"Şablon uygulanamadı: {e}")
            return
        for o, m in zip(yeni, metinler):
            for a in ("nick", "nick_renk", "png"):
                if m.get(a) is not None:
                    o[a] = m[a]
            o.pop("_itme", None)

        def fn(pr):
            pr["yorumlar"]["sablon_id"] = sid
            pr["yorumlar"]["ogeler"] = yeni
        self.depo.uygula("Şablonu uygula", fn)
