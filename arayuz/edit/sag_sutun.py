"""Edit Konsolu sağ özellik sütunu (v5.2d): kendine ayrılan sütunun TAMAMINI kaplar. Başlık satırı + sekmeler (Proje · Öğe · Animasyon) +
kayan içerik + altta yapışık eylem satırı. Dar pencerede (<1100) ya da [»] ile 48 px'lik ikon rayına daralır; ray ikonuna tıklayınca panel
videonun üstüne kayarak açılır (dışarı tıklayınca / Esc ile kapanır)."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from arayuz.edit.anim_galeri import AnimGaleri
from arayuz.edit.edit_depo import ik
from arayuz.edit.sag_panel import BASLIK, SagPanel
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import BosDurum

SEKMELER = [("proje", "Proje", "film"), ("oge", "Öğe", "crop"), ("animasyon", "Animasyon", "sparkles")]
RAY_EN = 48


class SagSutun(QFrame):
    istek = Signal(str, int)                 # panelden pencereye ("studyo", "sifirla", "kamera_ac", ...)
    secim_istegi = Signal(str, int)
    animasyon = Signal(dict, dict)
    ipucu_ver = Signal(str)
    mod_degisti = Signal(bool)               # True = ray
    cekmece_degisti = Signal(bool)           # ray modunda panel açıldı/kapandı (pencere çizelgeyi küçültüp panele yükseklik verir)

    def _tema_sinyali(self, *_):
        self._boya()

    def __init__(self, depo, islem, pencere, parent=None):
        super().__init__(parent)
        self.depo, self.pencere = depo, pencere
        self.setObjectName("SagSutun")
        self.ray = False
        self.acik = False                    # ray modunda panel açık mı
        self.sekme = "proje"
        self._tur, self._idx = "proje", -1
        self.genislik = 320
        kok = QHBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)
        kok.setDirection(QBoxLayout.RightToLeft)       # ilk eklenen en sağda: ray, solunda panel
        self._kok = kok
        self._anim = None
        # --- tam panel
        self.tam = QFrame()
        self.tam.setObjectName("SagTam")
        v = QVBoxLayout(self.tam)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bas = QFrame()
        bas.setFixedHeight(48)
        bh = QHBoxLayout(bas)
        bh.setContentsMargins(16, 0, 8, 0)
        bh.setSpacing(8)
        self.bas_ikon = QLabel()
        self.bas_ad = QLabel("Proje")
        bh.addWidget(self.bas_ikon)
        bh.addWidget(self.bas_ad, 1)
        self.b_daralt = QPushButton()
        self.b_daralt.setFixedSize(40, 40)
        self.b_daralt.setProperty("tur", "hayalet")
        self.b_daralt.setCursor(Qt.PointingHandCursor)
        self.b_daralt.setToolTip("Özellik panelini daralt (Ctrl+\\)")
        self.b_daralt.setAccessibleName("Özellik panelini daralt")
        self.b_daralt.setFocusPolicy(Qt.NoFocus)
        self.b_daralt.clicked.connect(lambda: self.cekmece_ac(False) if self.ray else self.ray_ata(True))
        bh.addWidget(self.b_daralt)
        v.addWidget(bas)
        sk = QFrame()
        sk.setObjectName("SagSekme")
        sk.setFixedHeight(41)
        self._sekme_cubugu = sk
        sh = QHBoxLayout(sk)
        sh.setContentsMargins(8, 0, 8, 0)
        sh.setSpacing(0)
        self.sekme_dugmeleri = {}
        for ad, metin, _ik in SEKMELER:
            b = QPushButton(metin)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.setFixedHeight(40)
            b.clicked.connect(lambda _=False, a=ad: self.sekme_ata(a))
            sh.addWidget(b, 1)
            self.sekme_dugmeleri[ad] = b
        v.addWidget(sk)
        self.yigin = QStackedWidget()
        self.proje_panel = SagPanel(depo, islem)
        self.oge_panel = SagPanel(depo, islem)
        self.oge_bos = BosDurum("crop", "Bir öğe seç", "Önizlemede ya da çizelgede tıkla.")
        self.oge_kap = QStackedWidget()
        self.oge_kap.addWidget(self.oge_bos)
        self.oge_kap.addWidget(self.oge_panel)
        self.galeri = AnimGaleri()
        self.yigin.addWidget(self.proje_panel)
        self.yigin.addWidget(self.oge_kap)
        self.yigin.addWidget(self.galeri)
        v.addWidget(self.yigin, 1)
        # --- yapışık eylem satırı
        self.eylem_satiri = QFrame()
        self.eylem_satiri.setObjectName("SagEylem")
        eh = QHBoxLayout(self.eylem_satiri)
        eh.setContentsMargins(16, 8, 16, 8)
        eh.setSpacing(8)
        self.b_sifirla = self._eylem_dugme("Oto edit'e sıfırla", "rotate-ccw", lambda: self.istek.emit("sifirla", -1))
        self.b_cogalt = self._eylem_dugme("Çoğalt", "copy", lambda: self.istek.emit("cogalt", -1))
        self.b_sil = self._eylem_dugme("Sil", "trash-2", lambda: self.istek.emit("sil_secili", -1))
        for b in (self.b_sifirla, self.b_cogalt, self.b_sil):
            eh.addWidget(b, 1)
        v.addWidget(self.eylem_satiri)
        # --- ray
        self.rayi = QFrame()
        self.rayi.setObjectName("SagRay")
        self.rayi.setFixedWidth(RAY_EN)
        rv = QVBoxLayout(self.rayi)
        rv.setContentsMargins(4, 8, 4, 8)
        rv.setSpacing(4)
        self.ray_dugmeleri = {}
        for ad, metin, ikon_ad in SEKMELER:
            b = QPushButton()
            b.setFixedSize(40, 40)
            b.setProperty("tur", "hayalet")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(metin)
            b.setAccessibleName(metin)
            b._ikon = ikon_ad
            b.clicked.connect(lambda _=False, a=ad: self.ray_ac(a))
            rv.addWidget(b)
            self.ray_dugmeleri[ad] = b
        rv.addStretch(1)
        self.b_genislet = QPushButton()
        self.b_genislet.setFixedSize(40, 40)
        self.b_genislet.setProperty("tur", "hayalet")
        self.b_genislet.setCursor(Qt.PointingHandCursor)
        self.b_genislet.setFocusPolicy(Qt.NoFocus)
        self.b_genislet.setToolTip("Özellik panelini genişlet (Ctrl+\\)")
        self.b_genislet.setAccessibleName("Özellik panelini genişlet")
        self.b_genislet._ikon = "chevron-left"
        self.b_genislet.clicked.connect(lambda: self.ray_ata(False))
        rv.addWidget(self.b_genislet)
        self.rayi.hide()
        kok.addWidget(self.rayi)
        kok.addWidget(self.tam)
        # bağlantılar
        for p in (self.proje_panel, self.oge_panel):
            p.istek.connect(self.istek)
            p.secim_istegi.connect(self.secim_istegi)
        self.galeri.animasyon.connect(self.animasyon)
        self.galeri.studyo.connect(lambda: self.istek.emit("studyo", -1))
        self.galeri.yorum_ekle.connect(lambda: self.istek.emit("yorum_ekle", -1))
        self.galeri.ipucu_ver.connect(self.ipucu_ver)
        T.temaDegisti.connect(self._tema_sinyali)
        self._boya()
        self.proje_panel.goster("proje")
        self._sekme_uygula()

    # ------------------------------------------------------------ dış bağlantılar
    def toast_ata(self, fn):
        self.proje_panel._toast = self.oge_panel._toast = fn

    def zaman_ata(self, fn):
        self.proje_panel.zaman_al = self.oge_panel.zaman_al = fn

    def _eylem_dugme(self, metin, ikon_ad, cb):
        b = QPushButton(" " + metin)
        b.setIcon(ik(ikon_ad, 16, T.tok("metin1")))
        b.setProperty("tur", "ikincil")
        b.setMinimumHeight(40)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(cb)
        return b

    def _boya(self):
        z, a, y1 = T.tok("zemin"), T.tok("ayrac"), T.tok("yuzey1")
        self.setStyleSheet(
            f"QFrame#SagTam {{ background:{y1}; border-left:1px solid {a}; }}"
            f"QFrame#SagRay {{ background:{y1}; border-left:1px solid {a}; }}"
            f"QFrame#SagEylem {{ background:{y1}; border-top:1px solid {a}; }}"
            f"QFrame#SagSekme {{ background:{y1}; border-bottom:1px solid {a}; }}")
        self.bas_ad.setStyleSheet(f"{T.tip_qss('alt_baslik')} color:{T.tok('metin1')}; background:transparent;")
        for ad, b in self.sekme_dugmeleri.items():
            b.setStyleSheet(f"QPushButton {{ background:transparent; border:none; border-bottom:2px solid transparent; color:{T.tok('metin2')}; {T.tip_qss('govde_k')} }}"
                            f"QPushButton:hover {{ color:{T.tok('metin1')}; }}"
                            f"QPushButton:checked {{ color:{T.tok('vurgu_metin')}; border-bottom:2px solid {T.tok('vurgu')}; }}")
        self.b_daralt.setIcon(ik("chevron-right", 18, T.tok("metin2")))
        for ad, b in self.ray_dugmeleri.items():
            b.setIcon(ik(b._ikon, 20, T.tok("vurgu_metin") if ad == self.sekme and self.acik else T.tok("metin2")))
        self.b_genislet.setIcon(ik("chevron-left", 18, T.tok("metin2")))
        self._baslik_yaz()

    # ------------------------------------------------------------ sekmeler
    def sekme_ata(self, ad):
        self.sekme = ad
        self._sekme_uygula()

    def _sekme_uygula(self):
        idx = {"proje": 0, "oge": 1, "animasyon": 2}[self.sekme]
        self.yigin.setCurrentIndex(idx)
        for a, b in self.sekme_dugmeleri.items():
            b.setChecked(a == self.sekme)
        self.b_sifirla.setVisible(self.sekme == "proje")
        self.b_cogalt.setVisible(self.sekme == "oge")
        self.b_sil.setVisible(self.sekme == "oge")
        self._eylem_gor()
        var = self._tur in ("altyazi", "yazi", "yorum", "kadraj", "klip", "kesilen", "bolum", "ses", "kamera") and (self._idx >= 0 or self._tur in ("kamera", "ses"))
        self.b_cogalt.setEnabled(self._tur in ("altyazi", "yazi", "yorum") and self._idx >= 0)
        self.b_sil.setEnabled(var and self._tur not in ("bolum", "ses", "kamera"))
        self._baslik_yaz()
        self._boya_ray()

    def _eylem_gor(self):
        """Alttaki Çoğalt/Sil çubuğu: Animasyon sekmesinde yok; sütun kısaysa (içeriğe yer kalsın) gizli."""
        self.eylem_satiri.setVisible(self.sekme != "animasyon" and self.height() >= 340)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._eylem_gor()

    def _boya_ray(self):
        for ad, b in self.ray_dugmeleri.items():
            b.setIcon(ik(b._ikon, 20, T.tok("vurgu_metin") if ad == self.sekme and self.acik else T.tok("metin2")))

    def _baslik_yaz(self):
        if self.sekme == "oge" and self._tur != "proje" and self._idx != -2:
            ikon_ad, ad = BASLIK.get(self._tur, BASLIK["proje"])
        elif self.sekme == "animasyon":
            ikon_ad, ad = "sparkles", "Animasyon"
        elif self.sekme == "oge":
            ikon_ad, ad = "crop", "Öğe"
        else:
            ikon_ad, ad = "film", "Proje"
        self.bas_ad.setText(ad)
        self.bas_ikon.setPixmap(ik(ikon_ad, 20, T.tok("vurgu_metin")).pixmap(20, 20))

    def goster(self, tur, idx=-1):
        """Seçim değişti: 'proje' / boş = Proje sekmesi; öğe = Öğe sekmesi (panel o öğeye geçer)."""
        tur = tur or "proje"
        if tur != "proje" and tur not in BASLIK:          # bilinmeyen tür önceki içeriği bırakmasın: Proje'ye dön
            tur, idx = "proje", -1
        self._tur, self._idx = tur, idx
        if tur == "proje":
            self.sekme = "proje"
            self.proje_panel.goster("proje")
            self.oge_kap.setCurrentWidget(self.oge_bos)
        else:
            self.sekme = "oge"
            self.oge_panel.goster(tur, idx)
            self.oge_kap.setCurrentWidget(self.oge_panel)
        self._sekme_uygula()

    def yorum_secili(self, a, giris=None):
        self.galeri.yorum_secili(a, giris)

    # ------------------------------------------------------------ ray / çekmece
    def _panel_en(self):
        """Çekmece açıkken panelin genişliği: pencerenin yarısından fazlasını almaz (yan yana iki görüntü sıkışmasın)."""
        return max(240, min(self.genislik, int(self.pencere.width() * 0.42)))

    def genislik_ata(self, w):
        self.genislik = w
        if not self.ray:
            self.setFixedWidth(w)
            self.tam.setFixedWidth(w)
        elif self.acik:
            self.tam.setFixedWidth(self._panel_en())
            self.setFixedWidth(RAY_EN + self._panel_en())

    def ray_ata(self, ray):
        ray = bool(ray)
        if ray == self.ray:
            return
        self._anim_durdur()
        self.ray = ray
        self.acik = False
        self.cekmece_degisti.emit(False)
        if ray:
            self.rayi.show()
            self.tam.hide()
            self.setFixedWidth(RAY_EN)
        else:
            self.rayi.hide()
            self.tam.show()
            self.tam.setFixedWidth(self.genislik)
            self.setFixedWidth(self.genislik)
        self._boya_ray()
        self.mod_degisti.emit(ray)

    def ray_ac(self, sekme=None):
        if not self.ray:
            return
        if sekme:
            if self.acik and sekme == self.sekme:
                self.cekmece_ac(False)
                return
            self.sekme_ata(sekme)
        self.cekmece_ac(True)

    def _anim_durdur(self):
        if self._anim is not None:
            self._anim.stop()
            self._anim = None

    def cekmece_ac(self, ac, animasyon=True):
        """Ray modunda paneli açar/kapar. Panel görüntülerin ÜSTÜNE binmez: yer açar (görüntü alanı daralır), sağ kenardan kayarak gelir."""
        if not self.ray:
            return
        ac = bool(ac)
        if ac == self.acik and self._anim is None:
            return
        self._anim_durdur()
        self.acik = ac
        self.cekmece_degisti.emit(ac)
        w = self._panel_en()
        self.tam.setFixedWidth(w)
        hedef = RAY_EN + (w if ac else 0)
        if ac:
            self.tam.show()
        sure = T.HAREKET_NORMAL if animasyon and self.isVisible() else 0
        if sure <= 0:
            self.setFixedWidth(hedef)
            if not ac:
                self.tam.hide()
        else:
            an = QVariantAnimation(self)
            an.setDuration(sure)
            an.setEasingCurve(QEasingCurve.OutCubic)
            an.setStartValue(self.width())
            an.setEndValue(hedef)
            an.valueChanged.connect(lambda v: self.setFixedWidth(int(v)))

            def bitti():
                self._anim = None
                self.setFixedWidth(hedef)
                if not self.acik:
                    self.tam.hide()
            an.finished.connect(bitti)
            self._anim = an
            an.start()
        self._boya_ray()

    def kapat_cekmece(self):
        """Esc: açık çekmece varsa kapatır -> True."""
        if self.ray and self.acik:
            self.cekmece_ac(False)
            return True
        return False

    def konum_guncelle(self):
        """Pencere boyutu değişince açık çekmecenin genişliğini yeniden hesapla."""
        if self.ray and self.acik and self._anim is None:
            w = self._panel_en()
            if self.tam.width() != w:
                self.tam.setFixedWidth(w)
                self.setFixedWidth(RAY_EN + w)
