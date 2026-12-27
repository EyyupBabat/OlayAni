"""Stüdyo sağ panelinin «Animasyon» sekmesi (docs/tasarim.md v5.1/v5.3): Yorum ekle diyaloğuyla AYNI görünüm.

1 Nereden gelsin  -> YonSecici (3x3 ok ızgarası)      2 Nasıl gelsin -> AnimKarti ızgarası (hover'da küçük döngü)
3 Çıkış           -> dört seçenek (Kalsın / Solarak / Kayarak / Ansızın)      4 Zaman -> süre, giriş zamanı, kalış, üst üste binme
Sinyaller, ad ve işlevler eskisiyle aynı (pencere değişmeden bağlanır). Önizleme animasyonları yorum_anim.konum ile çizilir."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import Anahtar, dugme_kilitle, ikon_dugme
from arayuz.ortak.f5_adim import tema_ikon
from arayuz.ortak.yon_secici import AnimKarti, YonSecici
from olayani.medya import yorum_anim as ya

# (tür, ad, ikon) — yorum_anim.GIRIS_TURLERI ile birebir; Yorum ekle diyaloğundakiyle aynı adlar
KARTLAR = [
    ("ansizin", "Ansızın", "zap"), ("isinlanma", "Işınlanma", "sparkles"), ("kayarak", "Yavaş kayma", "arrow-right"),
    ("sarsintili", "Sarsıntılı", "activity"), ("yigin", "Yığın", "layers"), ("belirme", "Belirip kaybolma", "eye"),
    ("ziplama", "Zıplama", "arrow-up-down"), ("ekran_disindan", "Ekran dışından", "log-in"),
]
GIRIS_SIRA = [(t, a) for t, a, _ in KARTLAR]
CIKIS_SIRA = [("yok", "Kalsın (çıkış yok)"), ("solarak", "Solarak kaybol"), ("kayarak", "Kayarak çık"), ("ansizin", "Ansızın kaybol")]
YONLU_GIRIS = ("ekran_disindan", "kayarak")


def _etiket_p(metin, tip="kucuk", renk="metin2"):
    l = QLabel(metin)
    l.setProperty("tip", tip)
    l.setProperty("renk", renk)
    l.setWordWrap(True)
    return l


def _baslik(no, ad):
    h = QHBoxLayout()
    h.setSpacing(8)
    n = QLabel(str(no)); n.setProperty("tip", "etiket"); n.setFixedWidth(14)
    a = QLabel(ad); a.setProperty("tip", "etiket")
    h.addWidget(n); h.addWidget(a); h.addStretch(1)
    return h


def _ayrac():
    f = QFrame(); f.setObjectName("Ayrac"); return f


class _CikisCip(QPushButton):
    """Çıkış seçeneği (seçili = vurgu çerçeve; genel «Cip» stili)."""

    def __init__(self, tur, ad, parent=None):
        super().__init__(ad, parent)
        self.tur = tur
        self.setObjectName("Cip")
        self.setCheckable(True)
        self.setMinimumHeight(44)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Çıkış: " + ad)

    def yon_ata(self, _yon):            # AnimKarti ile aynı arayüz (çıkışta yön önizlemesi yok)
        pass


def _spin(lo, hi, adim, deger, ek=" sn"):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(adim)
    s.setDecimals(2 if adim < 0.1 else 1)
    s.setSuffix(ek)
    s.setValue(deger)
    s.setMinimumHeight(40)
    s.setKeyboardTracking(False)
    s.setFixedWidth(112)
    return s


class Galeri(QWidget):
    giris_secildi = Signal(str)
    cikis_secildi = Signal(str)
    yon_secildi = Signal(str, str)            # "giris" | "cikis", yön
    sure_degisti = Signal(float)
    gecikme_degisti = Signal(float)
    kalis_degisti = Signal(object)            # float | None (kalıcı)
    ust_uste_degisti = Signal(bool)
    oynat_istendi = Signal()
    basa_sar_istendi = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._oge = None
        self.hedef = "giris"
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        # 1 nereden
        v.addLayout(_baslik(1, "NEREDEN GELSİN"))
        h = QHBoxLayout(); h.setSpacing(16)
        self.yon = YonSecici()
        self.yon.degisti.connect(self._yon_tik)
        h.addWidget(self.yon, 0, Qt.AlignTop)
        sag = QVBoxLayout(); sag.setSpacing(8)
        self.b_hedef_g = QPushButton("Giriş yönü"); self.b_hedef_c = QPushButton("Çıkış yönü")
        hg = QButtonGroup(self); hg.setExclusive(True)
        for b, hd in ((self.b_hedef_g, "giris"), (self.b_hedef_c, "cikis")):
            b.setObjectName("Cip"); b.setCheckable(True); b.setMinimumHeight(44); b.setCursor(Qt.PointingHandCursor)
            hg.addButton(b)
            b.clicked.connect(lambda _=False, x=hd: self._hedef_sec(x))
            sag.addWidget(b)
        self.b_hedef_g.setChecked(True)
        self.b_hedef_g.setToolTip("Yön, girişin nereden geldiğini belirler")
        self.b_hedef_c.setToolTip("Yön, çıkışın nereye gittiğini belirler")
        self.yon_not = _etiket_p("")
        sag.addWidget(self.yon_not)
        sag.addStretch(1)
        h.addLayout(sag, 1)
        v.addLayout(h)
        v.addWidget(_ayrac())
        # 2 nasıl
        v.addLayout(_baslik(2, "NASIL GELSİN"))
        g = QGridLayout(); g.setSpacing(8)
        self.giris_d = {}
        gg = QButtonGroup(self); gg.setExclusive(True)
        for i, (tur, ad, ik) in enumerate(KARTLAR):
            k = AnimKarti(tur, ad, ik)
            gg.addButton(k)
            k.secildi.connect(self.giris_secildi)
            g.addWidget(k, i // 2, i % 2)
            self.giris_d[tur] = k
        v.addLayout(g)
        v.addWidget(_ayrac())
        # 3 çıkış
        v.addLayout(_baslik(3, "ÇIKIŞ"))
        cg = QGridLayout(); cg.setSpacing(8)
        self.cikis_d = {}
        cb = QButtonGroup(self); cb.setExclusive(True)
        for i, (tur, ad) in enumerate(CIKIS_SIRA):
            c = _CikisCip(tur, ad)
            cb.addButton(c)
            c.clicked.connect(lambda _=False, t=tur: self.cikis_secildi.emit(t))
            cg.addWidget(c, i // 2, i % 2)
            self.cikis_d[tur] = c
        v.addLayout(cg)
        v.addWidget(_ayrac())
        # 4 zaman
        v.addLayout(_baslik(4, "ZAMAN"))
        self._ayar_kutusu_kur()
        v.addWidget(self.ayar_kutusu)
        v.addStretch(1)
        # başlık çubuğuna giden düğmeler (pencere yerleştirir)
        self.b_oynat = dugme_kilitle(Dugme("Oynat", "ikincil", "play", 40))
        self.b_oynat.clicked.connect(self.oynat_istendi)
        self.b_basa = ikon_dugme("rotate-ccw", "Başa sar (düzenleme görünümüne dön)", "hayalet", 40)
        self.b_basa.clicked.connect(self.basa_sar_istendi)
        self.oge_goster(None)

    def _ayar_kutusu_kur(self):
        """Seçili kutunun sayısal ayarları (dikey form: ad solda, kontrol sağda)."""
        self.ayar_kutusu = QWidget()
        g = QGridLayout(self.ayar_kutusu)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(8)
        self.sp_sure = _spin(0.0, 3.0, 0.1, 0.4)
        self.sp_gec = _spin(0.0, 120.0, 0.1, 0.0)
        self.sp_kalis = _spin(0.0, 60.0, 0.1, 1.5)
        self.k_kalici = Anahtar(True)
        self.k_kalici.setAccessibleName("Kalıcı")
        self.k_kalici.setToolTip("Açık: yorum videonun sonuna kadar ekranda kalır")
        self.sp_sure.setToolTip("Girişin süresi (0,1-3 sn)")
        self.sp_gec.setToolTip("Kutunun yorum bölümünün başından kaç sn sonra gireceği")
        self.sp_kalis.setToolTip("Girişten sonra ekranda kaç sn kalacağı")
        self.sp_sure.valueChanged.connect(lambda x: self.sure_degisti.emit(float(x)))
        self.sp_gec.valueChanged.connect(lambda x: self.gecikme_degisti.emit(float(x)))
        self.sp_kalis.valueChanged.connect(lambda x: self.kalis_degisti.emit(float(x)))
        self.k_kalici.toggled.connect(self._kalici)
        g.addWidget(_etiket_p("Süre", "govde", "metin1"), 0, 0); g.addWidget(self.sp_sure, 0, 1, Qt.AlignRight)
        g.addWidget(_etiket_p("Giriş zamanı", "govde", "metin1"), 1, 0); g.addWidget(self.sp_gec, 1, 1, Qt.AlignRight)
        g.addWidget(_etiket_p("Kalış", "govde", "metin1"), 2, 0)
        kal = QWidget(); kh = QHBoxLayout(kal); kh.setContentsMargins(0, 0, 0, 0); kh.setSpacing(8)
        kh.addWidget(_etiket_p("Kalıcı", "kucuk", "metin2")); kh.addWidget(self.k_kalici); kh.addWidget(self.sp_kalis)
        g.addWidget(kal, 2, 1, Qt.AlignRight)
        self.an = Anahtar(True)
        self.an.setAccessibleName("Üst üste binme")
        self.an.setToolTip("Açık: sonraki yorum öncekinin bitmesini beklemez. Kapatınca yorumlar sırayla dizilir.")
        self.an.toggled.connect(self.ust_uste_degisti)
        g.addWidget(_etiket_p("Üst üste binme", "govde", "metin1"), 3, 0); g.addWidget(self.an, 3, 1, Qt.AlignRight)
        g.setColumnStretch(0, 1)

    def _yon_tik(self, y):
        if y is None:                       # orta nokta = «yerinde belirsin»: yön yok; seçimi eski haline getir
            self._yon_gor()
            return
        self.yon_secildi.emit(self.hedef, y)

    def _hedef_sec(self, h):
        self.hedef = h
        self.b_hedef_g.setChecked(h == "giris"); self.b_hedef_c.setChecked(h == "cikis")
        self._yon_gor()

    def _kalici(self, a):
        self.sp_kalis.setEnabled(not a)
        self.kalis_degisti.emit(None if a else float(self.sp_kalis.value()))

    def _yon_gor(self):
        o = self._oge
        if not o:
            self.yon.yon_ata(None)
            self.yon.etkin_ata(False, "Önce bir kutu seç.")
            self.yon_not.setText("Önce bir kutu seç.")
            return
        if self.hedef == "giris":
            etkin = o["giris"]["tur"] in YONLU_GIRIS
            self.yon.yon_ata(o["giris"].get("yon") if etkin else None)
            self.yon.etkin_ata(etkin, "Bu giriş animasyonunda yön yok.")
            self.yon_not.setText("Kutu seçtiğin yönden gelir." if etkin else "Bu giriş animasyonunda yön yok. «Ekran dışından» ya da «Yavaş kayma» seç.")
        else:
            etkin = o["cikis"]["tur"] == "kayarak"
            self.yon.yon_ata(o["cikis"].get("yon") if etkin else None)
            self.yon.etkin_ata(etkin, "Yön yalnız «Kayarak çık» için geçerli.")
            self.yon_not.setText("Kutu seçtiğin yöne gider." if etkin else "Yön yalnız «Kayarak çık» için geçerli.")

    def oge_goster(self, oge):
        """Seçili kutunun değerlerini düğmelere yansıtır (sinyal yollamadan)."""
        self._oge = ya.normallestir(oge) if oge else None
        o = self._oge
        for w in (self.sp_sure, self.sp_gec, self.sp_kalis, self.k_kalici):
            w.blockSignals(True)
        for t, b in self.giris_d.items():
            b.setChecked(bool(o) and o["giris"]["tur"] == t)
            b.setEnabled(bool(o))
        for t, b in self.cikis_d.items():
            b.setChecked(bool(o) and o["cikis"]["tur"] == t)
            b.setEnabled(bool(o))
        if o:
            self.sp_sure.setValue(o["giris"]["sure"])
            self.sp_gec.setValue(o["gecikme"])
            self.sp_kalis.setValue(o["kalis"] if o["kalis"] is not None else 1.5)
            self.k_kalici.setChecked(o["kalis"] is None)
        self.sp_kalis.setEnabled(bool(o) and not self.k_kalici.isChecked())
        self.sp_sure.setEnabled(bool(o) and o["giris"]["tur"] != "ansizin")
        self.sp_gec.setEnabled(bool(o))
        self.k_kalici.setEnabled(bool(o))
        for w in (self.sp_sure, self.sp_gec, self.sp_kalis, self.k_kalici):
            w.blockSignals(False)
        self._yon_gor()
        yon = (o["giris"].get("yon") if o and o["giris"].get("yon") else "sag")
        for b in self.giris_d.values():
            b.yon_ata(yon)

    def kompakt(self, v):
        """Dar/alçak pencerede kartlar aynı kalır; panel zaten kayar. (Eski arayüzle uyum için bırakıldı.)"""

    def ust_uste_ata(self, v):
        self.an.blockSignals(True); self.an.setChecked(v); self.an.blockSignals(False)

    def oynuyor_ata(self, v):
        self.b_oynat.metin_ata("Durdur" if v else "Oynat")
        self.b_oynat.ikon_ata("pause" if v else "play")
