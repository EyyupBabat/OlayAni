"""Yorum Animasyon Stüdyosu penceresi (docs/tasarim.md v4.2).

StudyoPenceresi(olay_klasoru, proje=None, parent=None)
  sinyaller: yorumlar_guncellendi(dict)  -> kapanırken güncel proje["yorumlar"] (Bitti / Kaydet ve kapat)
             kapandi()                   -> pencere her kapandığında
Animasyon önizlemesi YALNIZCA olayani.medya.yorum_anim.konum ile hesaplanır; 60 fps QTimer; görünmezken durur."""
from __future__ import annotations

import copy
import subprocess
import threading
import sys
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QApplication, QScrollArea, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import BosDurum, DiyalogTaban, Onay, dugme_kilitle, ikon_dugme
from arayuz.ortak.f5_adim import SekmeSeridi
from arayuz.edit.edit_depo import ik as ikon           # Edit'in kendi ikonları (undo/redo dahil) önce, yoksa ortak set
from olayani.medya import edit_proje, yorum_anim as ya
from .alan import AlanGorunumu, KutuOgesi, SAHNE, H, W, TUR_AD, YON_AD
from .galeri import Galeri
from .havuz import HavuzSeridi, havuz_oku
from .model import NICK_RENKLERI, StudyoModel, gorunen_metin, nick_rengi_sec
from .sablon import SablonDiyalogu, SablonSeridi, ad_sor
from .zaman import ZamanSeridi, sn_metni


# --------------------------------------------------------------------------- arka plan işleri (arayüzü dondurmaz)
class _Sinyal(QObject):
    png = Signal(str, object, str, float, float)       # kimlik, anahtar, yol, w, h
    arka = Signal(QImage)


class _PngIsi(QRunnable):
    def __init__(self, sinyal, klasor, oge, iptal):
        super().__init__()
        self.s, self.klasor, self.oge, self.iptal = sinyal, klasor, oge, iptal
        self.setAutoDelete(True)

    def run(self):
        if self.iptal.is_set():
            return
        try:
            from olayani.medya import edit_render
            o = edit_render.yorum_png_hazirla(self.klasor, self.oge)
            yol = o.get("_png_yol")
            if yol and not self.iptal.is_set():
                self.s.png.emit(self.oge["id"], KutuOgesi.anahtar(self.oge), yol, float(o["w"]), float(o["h"]))
        except Exception:               # noqa — yedek kutu görünür kalır, kayıt render sırasında yeniden denenir
            pass


class _ArkaIsi(QRunnable):
    """Kısa kesitin son bölüm anındaki karesi (Short kırpmasıyla) — soluk zemin."""

    def __init__(self, sinyal, video, sn, kutu, iptal):
        super().__init__()
        self.s, self.video, self.sn, self.kutu, self.iptal = sinyal, video, sn, kutu, iptal

    def run(self):
        if self.iptal.is_set():
            return
        try:
            x, y, w, h = self.kutu
            from olayani import sistem as _sis
            komut = [_sis.arac_bul("ffmpeg") or "ffmpeg", "-v", "error", "-nostdin", "-ss", f"{self.sn:.3f}", "-i", str(self.video), "-frames:v", "1",
                     "-vf", f"crop={w}:{h}:{x}:{y},scale=360:640", "-f", "image2pipe", "-vcodec", "png", "-"]
            komut = _sis.dusuk_oncelik_oneki(15) + komut
            r = subprocess.run(komut, capture_output=True, timeout=25, creationflags=_sis.dusuk_oncelik_bayragi())
            im = QImage.fromData(r.stdout) if r.returncode == 0 and r.stdout else QImage()
            if not im.isNull() and not self.iptal.is_set():
                self.s.arka.emit(im)
        except Exception:               # noqa
            pass


class _UcDugmeli(DiyalogTaban):
    """Kaydedilmemiş değişiklik onayı: [Kaydet ve kapat] · [Kaydetmeden kapat] · [Vazgeç]."""

    def __init__(self, parent):
        super().__init__(parent, 480, "Kaydedilmemiş değişikliklerin var")
        m = QLabel("Kapatırsan son kaydettiğinden sonraki işlemler kaybolur.")
        m.setWordWrap(True)
        m.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')};")
        self.govde.addWidget(m)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        self.sonuc = "vazgec"
        b1 = dugme_kilitle(Dugme("Vazgeç", "ikincil", None, 40))
        b2 = dugme_kilitle(Dugme("Kaydetmeden kapat", "tehlike", None, 40))
        b3 = dugme_kilitle(Dugme("Kaydet ve kapat", "birincil", None, 40))
        satir.addStretch(1)
        for b in (b1, b2, b3):
            satir.addWidget(b)
        self.govde.addLayout(satir)
        b1.clicked.connect(self.reject)
        b2.clicked.connect(lambda: self._bitir("at"))
        b3.clicked.connect(lambda: self._bitir("kaydet"))
        b3.setDefault(True)
        b3.setFocus()

    def _bitir(self, s):
        self.sonuc = s
        self.accept()


def _etiket(m, tip="govde", renk="metin1"):
    """Renk belirteç adıdır; QSS genel kuraldan gelir (tema değişince kendiliğinden yenilenir)."""
    l = QLabel(m)
    l.setProperty("tip", tip)
    l.setProperty("renk", renk)
    return l


class StudyoPenceresi(QWidget):
    yorumlar_guncellendi = Signal(dict)
    kapandi = Signal()

    def __init__(self, olay_klasoru, proje=None, parent=None, sablon_klasoru=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setObjectName("Zemin")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("Yorum Animasyon Stüdyosu")
        self.setMinimumSize(800, 600)
        self._klasor = Path(olay_klasoru)
        self._sablon_klasoru = sablon_klasoru
        if proje is None:
            proje = edit_proje.oku(self._klasor) if (self._klasor / "edit" / "proje.json").is_file() else edit_proje.varsayilan_proje()
            proje = proje[0] if isinstance(proje, tuple) else proje
        self._proje = edit_proje.dogrula(proje)[0]
        yo = self._proje["yorumlar"]
        self.model = StudyoModel(yo.get("ogeler"), yo.get("sablon_id"), yo.get("ust_uste", True), self)
        self._oynuyor = False
        self._t = None
        self._saat = QElapsedTimer()
        self._zaman = QTimer(self)
        self._zaman.setInterval(16)
        self._zaman.setTimerType(Qt.PreciseTimer)
        self._zaman.timeout.connect(self._kare)
        self._once = None                        # sürükleme öncesi anlık görüntü
        self._png_onbellek = {}
        self._bekleyen = set()
        self._havuz = []
        self._buyuk = True
        self._kapaniyor = False
        self._ikonlu = []
        self._iptal = threading.Event()
        self._isler = QThreadPool(self)            # kendi havuzumuz: kapanışta beklenir
        self._isler.setMaxThreadCount(2)
        self._sinyal = _Sinyal(self)
        if QApplication.instance() is not None:
            QApplication.instance().aboutToQuit.connect(self._isleri_durdur)    # süreç kapanırken işler beklenir
        self._sinyal.png.connect(self._png_geldi)
        self._sinyal.arka.connect(self._arka_geldi)
        self._havuz = havuz_oku(self._klasor)
        self._kur()
        self.model.degisti.connect(self._degisti)
        self.model.secim_degisti.connect(self._secim)
        self.model.gecmis_degisti.connect(self._gecmis_gor)
        self._tam_esitle()
        self.havuz_seridi.ata(self._havuz, self._yerlesenler())
        self._arka_iste()
        self._duzen_ayarla()
        self._ilk_sablon()

    # ------------------------------------------------------------------ kurulum
    def _kur(self):
        self.galeri = Galeri()
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)
        self.panel = self._panel()               # sağ sütun (_baslik'tan önce: düğmeler burada yaratılır)
        kok.addWidget(self._baslik())
        govde = QHBoxLayout()
        govde.setContentsMargins(0, 0, 0, 0)
        govde.setSpacing(0)
        kok.addLayout(govde, 1)
        self.galeri.giris_secildi.connect(self._giris_tur)
        self.galeri.cikis_secildi.connect(self._cikis_tur)
        self.galeri.yon_secildi.connect(self._yon_sec)
        self.galeri.sure_degisti.connect(self._sure)
        self.galeri.gecikme_degisti.connect(self._gecikme)
        self.galeri.kalis_degisti.connect(self._kalis)
        self.galeri.ust_uste_degisti.connect(self._ust_uste)
        self.galeri.oynat_istendi.connect(self._oynat_dugme)
        self.galeri.basa_sar_istendi.connect(self._basa_sar)
        self.galeri.ust_uste_ata(self.model.ust_uste)
        # SOL: kare + havuz + zaman şeridi
        sol = QVBoxLayout()
        sol.setContentsMargins(16, 16, 16, 0)
        sol.setSpacing(12)
        self.alan = AlanGorunumu(self._klasor)
        self.alan.kutu_secildi.connect(self._kutu_sec)
        self.alan.kutu_tasindi.connect(self._tasi)
        self.alan.kutu_olcek.connect(self._olcekle)
        self.alan.kutu_duzenlendi.connect(self._metin_yaz)
        self.alan.yon_istendi.connect(self._ok_yon)
        self.alan.havuzdan_birakildi.connect(self._havuzdan)
        self.alan.bos_tiklandi.connect(lambda: (self._durdur(), self.model.sec("")))
        sol.addWidget(self.alan, 1)
        self.havuz_seridi = HavuzSeridi()
        self.havuz_seridi.ekle_istendi.connect(self._havuz_ekle)
        self.havuz_seridi.yeni_istendi.connect(self._yeni_yorum)
        sol.addWidget(self.havuz_seridi)
        self.zaman_cerceve = QFrame()
        self.zaman_cerceve.setObjectName("ZamanCerceve")
        zv = QVBoxLayout(self.zaman_cerceve)
        zv.setContentsMargins(0, 0, 0, 0)
        zv.setSpacing(0)
        self.zaman = ZamanSeridi(self.model)
        self.zaman.secildi.connect(self._kutu_sec)
        self.zaman.zaman_istendi.connect(self._zamana_git)
        self.zaman.suruklendi.connect(self._zaman_surukle)
        zv.addWidget(self.zaman)
        sol.addWidget(self.zaman_cerceve)
        sol.addSpacing(16)
        govde.addLayout(sol, 1)
        self.ayrac_dikey = QFrame()
        self.ayrac_dikey.setFixedWidth(1)
        govde.addWidget(self.ayrac_dikey)
        govde.addWidget(self.panel)
        self.bildirim = QLabel(self)
        self.bildirim.hide()
        self._bil_zaman = QTimer(self)
        self._bil_zaman.setSingleShot(True)
        self._bil_zaman.timeout.connect(self.bildirim.hide)
        self.bos_ipucu = None
        self._boya()
        T.temaDegisti.connect(lambda *_: self._boya())

    # ---- tema: elle konmuş stiller + setIcon ikonları
    def _ik(self, b, ad, tk="metin1"):
        b._ikon_ad, b._ikon_tk = ad, tk
        b.setIcon(ikon(ad, 18, T.tok(tk)))
        b.setIconSize(QSize(18, 18))
        self._ikonlu.append(b)
        return b

    def _ikonlari_boya(self):
        for b in self._ikonlu:
            b.setIcon(ikon(b._ikon_ad, 18, T.tok(b._ikon_tk)))

    @staticmethod
    def _renk_qss(r):
        return (f"QPushButton {{ min-height:0; padding:0; border-radius:12px; background:{r}; border:2px solid {T.tok('zemin')}; }}"
                f"QPushButton:checked {{ border:2px solid {T.tok('vurgu')}; }} QPushButton:hover {{ border:2px solid {T.tok('metin2')}; }}")

    def _boya(self):
        if not hasattr(self, "ayrac_dikey"):
            return
        self.setStyleSheet(f"QWidget#Zemin {{ background:{T.tok('zemin')}; }}")
        self._baslik_cubugu.setStyleSheet(f"QFrame#StudyoBaslik {{ background:{T.tok('yuzey1')}; border:none; border-bottom:1px solid {T.tok('ayrac')}; }}")
        self.baslik_et.setStyleSheet(f"{T.tip_qss('govde_k')} color:{T.tok('metin1')}; background:transparent;")
        self.sure_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; margin-left:12px;")
        self.ayrac_dikey.setStyleSheet(f"background:{T.tok('ayrac')}; border:none;")
        self.zaman_cerceve.setStyleSheet(f"QFrame#ZamanCerceve {{ background:transparent; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        self.panel.setStyleSheet(f"QFrame#StudyoPanel {{ background:{T.tok('yuzey1')}; border:none; }}")
        self.p_bos.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')}; background:transparent; padding:4px 0;")
        self.anim_bos.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')}; background:transparent; padding:4px 0;")
        self.ozet.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; padding:8px 0 0 0;")
        for r, b in self.renkler:
            b.setStyleSheet(self._renk_qss(r))
        self._ikonlari_boya()

    def _baslik(self):
        b = QFrame()
        b.setObjectName("StudyoBaslik")
        b.setFixedHeight(48)
        h = QHBoxLayout(b)
        h.setContentsMargins(16, 0, 8, 0)
        h.setSpacing(4)
        self.baslik_et = QLabel("")
        self.baslik_et.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.baslik_et.setMinimumWidth(40)
        h.addWidget(self.baslik_et, 1)
        self.sure_et = QLabel("")
        h.addWidget(self.sure_et)
        h.addSpacing(8)
        self.b_geri = self._ust("Geri al", "undo", "Geri al (Ctrl+Z)")
        self.b_ileri = self._ust("Yinele", "redo", "Yinele (Ctrl+Y)")
        self.b_geri.clicked.connect(self.geri_al)
        self.b_ileri.clicked.connect(self.yinele)
        h.addWidget(self.b_geri)
        h.addWidget(self.b_ileri)
        h.addSpacing(8)
        h.addWidget(self.galeri.b_basa)
        h.addWidget(self.galeri.b_oynat)
        self._ik(self.galeri.b_basa, "rotate-ccw")
        h.addStretch(0)
        h.addSpacing(8)
        self.b_bitti = dugme_kilitle(Dugme("Bitti", "birincil", "check", 40))
        self.b_bitti.setToolTip("Yorumları Edit Konsoluna uygula ve kapat")
        self.b_bitti.clicked.connect(self._bitti)
        h.addWidget(self.b_bitti)
        h.addSpacing(8)
        self.b_kucult = self._pencere_dugmesi("minus", "Küçült")
        self.b_boyut = self._pencere_dugmesi("minimize-2", "Küçük pencere")
        self.b_kapat = self._pencere_dugmesi("x", "Kapat")
        self.b_kucult.clicked.connect(self.showMinimized)
        self.b_boyut.clicked.connect(self._boyut_degistir)
        self.b_kapat.clicked.connect(self.kapat_iste)
        for x in (self.b_kucult, self.b_boyut, self.b_kapat):
            h.addWidget(x)
        self._baslik_cubugu = b
        return b

    def _ust(self, metin, ikon_ad, ipucu):
        """Edit Konsolu üst çubuğuyla aynı: ikon + kısa yazı, kenarlıksız (hayalet)."""
        d = QPushButton(" " + metin)
        d.setProperty("tur", "hayalet")
        d.setFixedHeight(40)
        d.setCursor(Qt.PointingHandCursor)
        d.setFocusPolicy(Qt.NoFocus)
        d.setToolTip(ipucu)
        d.setAccessibleName(ipucu)
        d._metin = " " + metin
        d.setMinimumWidth(d.sizeHint().width() + 6)
        self._ik(d, ikon_ad)
        return d

    def _pencere_dugmesi(self, ikon_ad, ipucu):
        d = QPushButton()
        d.setProperty("tur", "hayalet")
        d.setFixedSize(40, 40)
        d.setCursor(Qt.PointingHandCursor)
        d.setFocusPolicy(Qt.NoFocus)
        d.setToolTip(ipucu)
        d.setAccessibleName(ipucu)
        self._ik(d, ikon_ad)
        return d

    def _panel(self):
        """Sağ sütun (Edit Konsolundaki gibi): sekmeler Kutu · Animasyon · Şablonlar; içerik kendi sütununu doldurur."""
        p = QFrame()
        p.setObjectName("StudyoPanel")
        p.setFixedWidth(352)
        v = QVBoxLayout(p)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.sekmeler = SekmeSeridi(["Kutu", "Animasyon", "Şablonlar"], esit=True)
        self.sekmeler.setContentsMargins(8, 0, 8, 0)
        v.addWidget(self.sekmeler)
        ay = QFrame(); ay.setObjectName("Ayrac")
        v.addWidget(ay)
        self.yigin = QStackedWidget()
        self.yigin.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)      # sayfa yüksekliği sekme şeridini ezmesin (içerik kendi içinde kayar)
        v.addWidget(self.yigin, 1)
        self.sekmeler.secildi.connect(self.yigin.setCurrentIndex)
        self.yigin.addWidget(self._sayfa_kutu())
        self.yigin.addWidget(self._sayfa_animasyon())
        self.yigin.addWidget(self._sayfa_sablon())
        self.sekmeler.sec(0, False)
        self.sekmeler.d[0].setChecked(True)
        return p

    @staticmethod
    def _kaydirilan(w):
        k = QScrollArea()
        k.setWidgetResizable(True)
        k.setFrameShape(QFrame.NoFrame)
        k.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        k.setStyleSheet("QScrollArea { background:transparent; border:none; } QScrollArea > QWidget > QWidget { background:transparent; }")
        k.setWidget(w)
        return k

    def _sayfa_kutu(self):
        sayfa = QWidget()
        v = QVBoxLayout(sayfa)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(8)
        self.p_bos = QLabel("Kutu seçilmedi.\nKareden bir kutuya tıkla ya da alttaki havuzdan kareye bir yorum sürükle.")
        self.p_bos.setWordWrap(True)
        self.p_bos.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.p_bos.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        v.addWidget(self.p_bos)
        self.p_ic = QWidget()
        pv = QVBoxLayout(self.p_ic)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(12)
        ic_w = QWidget()
        iv = QVBoxLayout(ic_w)
        iv.setContentsMargins(0, 0, 8, 0)
        iv.setSpacing(8)
        self.p_kay = self._kaydirilan(ic_w)
        pv.addWidget(self.p_kay, 1)
        iv.addWidget(_etiket("Yorum metni", "kucuk", "metin2"))
        self.e_metin = QLineEdit()
        self.e_metin.setMaxLength(200)
        self.e_metin.setMinimumHeight(40)
        self.e_metin.setPlaceholderText("Yorumu yaz…")
        self.e_metin.textEdited.connect(lambda t: self._alan_yaz("Yorum metnini değiştir", lambda o: o.update(metin=t), f"metin:{self.model.secili}"))
        iv.addWidget(self.e_metin)
        iv.addWidget(_etiket("Kullanıcı adı (nick)", "kucuk", "metin2"))
        self.e_nick = QLineEdit()
        self.e_nick.setMaxLength(24)
        self.e_nick.setMinimumHeight(40)
        self.e_nick.textEdited.connect(lambda t: self._alan_yaz("Nick'i değiştir", lambda o: o.update(nick=t), f"nick:{self.model.secili}"))
        iv.addWidget(self.e_nick)
        iv.addWidget(_etiket("Nick rengi", "kucuk", "metin2"))
        sw = QHBoxLayout()
        sw.setSpacing(8)
        self.renkler = []
        for r in NICK_RENKLERI:
            b = QPushButton()
            b.setFixedSize(24, 24)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName("Nick rengi " + r)
            b.setToolTip("Nick rengi")
            b.clicked.connect(lambda _=False, r=r: self._alan_yaz("Nick rengini değiştir", lambda o: o.update(nick_renk=r)))
            sw.addWidget(b)
            self.renkler.append((r, b))
        sw.addStretch(1)
        iv.addLayout(sw)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        self.sp_olcek = QDoubleSpinBox()
        self.sp_olcek.setRange(0.3, 3.0)
        self.sp_olcek.setSingleStep(0.05)
        self.sp_olcek.setDecimals(2)
        self.sp_olcek.setSuffix(" ×")
        self.sp_olcek.setMinimumHeight(40)
        self.sp_olcek.setFixedWidth(112)
        self.sp_olcek.valueChanged.connect(lambda x: self._alan_yaz("Boyutu değiştir", lambda o: o.update(olcek=float(x)), f"olcek:{self.model.secili}"))
        c = QVBoxLayout(); c.setSpacing(4)
        c.addWidget(_etiket("Boyut", "kucuk", "metin2")); c.addWidget(self.sp_olcek)
        satir.addLayout(c)
        self.b_one = ikon_dugme("arrow-up-down", "Katmanı öne getir", "ikincil", 40)
        self.b_one.clicked.connect(lambda: self._katman(+1))
        self.b_arka = ikon_dugme("arrow-down", "Katmanı arkaya al", "ikincil", 40)
        self.b_arka.clicked.connect(lambda: self._katman(-1))
        self._ik(self.b_one, "arrow-up-down", "metin2")
        self._ik(self.b_arka, "arrow-down", "metin2")
        satir.addStretch(1)
        satir.addWidget(self.b_arka, 0, Qt.AlignBottom)
        satir.addWidget(self.b_one, 0, Qt.AlignBottom)
        iv.addLayout(satir)
        self.ozet = QLabel("")
        self.ozet.setWordWrap(True)
        iv.addWidget(self.ozet)
        iv.addStretch(1)
        bs = QHBoxLayout()
        bs.setSpacing(8)
        self.b_cogalt = dugme_kilitle(Dugme("Çoğalt", "ikincil", "copy", 40))
        self.b_sil = dugme_kilitle(Dugme("Sil", "tehlike", "trash-2", 40))
        self.b_cogalt.clicked.connect(self.cogalt)
        self.b_sil.clicked.connect(self.sil)
        bs.addWidget(self.b_cogalt); bs.addWidget(self.b_sil); bs.addStretch(1)
        pv.addLayout(bs)
        v.addWidget(self.p_ic, 1)
        self.p_ic.hide()
        return sayfa

    def _sayfa_animasyon(self):
        sayfa = QWidget()
        v = QVBoxLayout(sayfa)
        v.setContentsMargins(16, 16, 8, 16)
        v.setSpacing(8)
        self.anim_bos = QLabel("Önce bir kutu seç. Sonra nereden, nasıl geleceğini buradan ayarlarsın.")
        self.anim_bos.setWordWrap(True)
        v.addWidget(self.anim_bos)
        self.galeri.setContentsMargins(0, 0, 8, 0)
        v.addWidget(self._kaydirilan(self.galeri), 1)
        return sayfa

    def _sayfa_sablon(self):
        sayfa = QWidget()
        v = QVBoxLayout(sayfa)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(12)
        self.sablon_seridi = SablonSeridi(self._sablon_klasoru)
        self.sablon_seridi.secili_ata(self.model.sablon_id)
        self.sablon_seridi.uygula_istendi.connect(lambda sid: self._sablon_uygula(sid, not self.model.ogeler))
        v.addWidget(self.sablon_seridi, 1)
        ay = QFrame(); ay.setObjectName("Ayrac")
        v.addWidget(ay)
        self.b_sablon_kaydet = dugme_kilitle(Dugme("Şablon olarak kaydet", "ikincil", "save", 40))
        self.b_sablon_kaydet.setToolTip("Bu düzeni sonraki videolarda kullanmak için sakla")
        self.b_sablon_kaydet.clicked.connect(self._sablon_kaydet)
        self.b_sablon_ac = dugme_kilitle(Dugme("Şablonları yönet…", "metin", "layout-grid", 40))
        self.b_sablon_ac.setToolTip("Şablonları çoğalt, adlandır ya da sil")
        self.b_sablon_ac.clicked.connect(self._sablon_ac)
        self.b_sifirla = dugme_kilitle(Dugme("Bu düzeni sıfırla", "metin", "trash-2", 40))
        self.b_sifirla.setToolTip("Karedeki bütün kutuları sil (Geri al ile döner)")
        self.b_sifirla.clicked.connect(self._hepsini_sil)
        v.addWidget(self.b_sablon_kaydet)
        sat = QHBoxLayout(); sat.setSpacing(8)
        sat.addWidget(self.b_sablon_ac); sat.addWidget(self.b_sifirla); sat.addStretch(1)
        v.addLayout(sat)
        return sayfa

    # ------------------------------------------------------------------ duyarlılık
    def _duzen_ayarla(self):
        dar = self.width() < 1100
        kisa = self.height() <= 780
        self.panel.setFixedWidth(320 if dar else 352)
        self.sure_et.setVisible(self.width() >= 1180)
        yazili = self.width() >= 1000
        for b in (self.b_geri, self.b_ileri):
            b.setText(b._metin if yazili else "")
            b.setMinimumWidth(b.sizeHint().width() + 6 if yazili else 40)
        self.galeri.kompakt(dar or kisa)
        self.sablon_seridi.kompakt(dar or kisa)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._duzen_ayarla()
        if self.bildirim.isVisible():
            self._bildirim_yerlestir()

    # ------------------------------------------------------------------ yardımcılar
    def _yerlesenler(self):
        return {o.get("metin") for o in self.model.ogeler if o.get("metin")}

    def _oge_ad(self):
        return self._klasor.name

    def _toast(self, metin, hata=False):
        self.bildirim.setText(metin)
        self.bildirim.setStyleSheet(f"background:{T.karisim('hata', 'yuzey1', .16) if hata else T.tok('yuzey2')}; color:{T.tok('hata') if hata else T.tok('metin1')}; "
                                    f"border:1px solid {T.tok('hata') if hata else T.tok('ayrac_guclu')}; border-radius:{T.R_KART}px; padding:12px 16px; {T.tip_qss('govde')}")
        self.bildirim.adjustSize()
        self._bildirim_yerlestir()
        self.bildirim.show()
        self.bildirim.raise_()
        self._bil_zaman.start(3800)

    def _bildirim_yerlestir(self):
        self.bildirim.move((self.width() - self.bildirim.width()) // 2, self.height() - self.bildirim.height() - 90)

    def _slot_hedef(self):
        return self.model.oge(self.model.secili)

    # ------------------------------------------------------------------ model → görünüm
    def _tam_esitle(self):
        self._degisti("yapi")
        self._secim(self.model.secili)
        self._gecmis_gor()

    def _png_uygula(self):
        for o in self.model.ogeler:
            if o.get("metin"):
                k = KutuOgesi.anahtar(o)
                if k in self._png_onbellek:
                    _y, w, h = self._png_onbellek[k]
                    o["w"], o["h"] = w, h
                elif k not in self._bekleyen:
                    self._bekleyen.add(k)
                    self._isler.start(_PngIsi(self._sinyal, str(self._klasor), copy.deepcopy(o), self._iptal))

    def _png_geldi(self, kimlik, anahtar, yol, w, h):
        self._bekleyen.discard(anahtar)
        self._png_onbellek[anahtar] = (yol, w, h)
        for o in self.model.ogeler:
            if KutuOgesi.anahtar(o) == anahtar and o.get("metin"):
                o["w"], o["h"] = w, h
        self.alan.esitle(self.model.ogeler, self.model.secili)
        for o in self.model.ogeler:
            if KutuOgesi.anahtar(o) == anahtar and o.get("metin"):
                k = self.alan.kutular.get(o["id"])
                if k:
                    k.png_ata(yol, anahtar)

    def _png_dagit(self):
        for o in self.model.ogeler:
            k = self.alan.kutular.get(o["id"])
            a = KutuOgesi.anahtar(o)
            if k and o.get("metin") and a in self._png_onbellek:
                k.png_ata(self._png_onbellek[a][0], a)

    def _degisti(self, tur="alan"):
        self._png_uygula()
        if self._t is not None and not self._oynuyor:
            self._t = None
            self.zaman.oynatma_ata(None)
        if self._oynuyor:
            self.alan.esitle(self.model.ogeler, self.model.secili)
        else:
            self.alan.esitle(self.model.ogeler, self.model.secili)
        self._png_dagit()
        self._panel_yenile()
        self.havuz_seridi.yerlesenleri_guncelle(self._yerlesenler())
        self.galeri.ust_uste_ata(self.model.ust_uste)
        self.sablon_seridi.secili_ata(self.model.sablon_id)
        self._baslik_yaz()
        self._bos_ipucu()

    def _secim(self, kimlik):
        self.alan.secim_ata(kimlik)
        self.alan.oklari_guncelle(self.model.ogeler, kimlik)
        self._panel_yenile()
        self.zaman.update()

    def _gecmis_gor(self):
        g, i = self.model.geri_adi(), self.model.ileri_adi()
        self.b_geri.setEnabled(bool(g)); self.b_ileri.setEnabled(bool(i))
        self.b_geri.setToolTip(f"Geri al: {g}" if g else "Geri al")
        self.b_ileri.setToolTip(f"Yinele: {i}" if i else "Yinele")
        self._baslik_yaz()

    def _baslik_yaz(self):
        self.baslik_et.setText(f"Yorum Animasyon Stüdyosu · {self._oge_ad()}" + (" ●" if self.model.kirli_mi() else ""))
        n = len(self.model.ogeler)
        t = self._t if self._t is not None else 0.0
        self.sure_et.setText(f"{n} kutu · {sn_metni(t)} / {sn_metni(self.model.sure())}" + ("  ·  Çok fazla yorum; video yoğun görünebilir." if n > 40 else ""))

    def _panel_yenile(self):
        o = self._slot_hedef()
        self.p_bos.setVisible(o is None)
        self.p_ic.setVisible(o is not None)
        self.galeri.oge_goster(o)
        if not o:
            return
        for w in (self.e_metin, self.e_nick, self.sp_olcek):
            w.blockSignals(True)
        if not self.e_metin.hasFocus():
            self.e_metin.setText(o.get("metin") or "")
        if not self.e_nick.hasFocus():
            self.e_nick.setText(o.get("nick") or "")
        self.sp_olcek.setValue(o.get("olcek", 1.0))
        for w in (self.e_metin, self.e_nick, self.sp_olcek):
            w.blockSignals(False)
        for r, b in self.renkler:
            b.setChecked((o.get("nick_renk") or "").lower() == r.lower())
        g, c = o["giris"], o["cikis"]
        gt = f"{TUR_AD[g['tur']]}" + (f" · {YON_AD[g['yon']]}" if g.get("yon") and g["tur"] in ("ekran_disindan", "kayarak") else "") + f" · {g['sure']:.1f} sn".replace(".", ",")
        ct = {"yok": "Kalıcı", "solarak": "Kaybol", "kayarak": "Kay", "ansizin": "Işınlan"}[c["tur"]]
        self.ozet.setText(f"Giriş: {gt}\nÇıkış: {ct}\nZaman: {sn_metni(o['gecikme'])}")

    def _bos_ipucu(self):
        self.alan.ipucu_ata(not self.model.ogeler)

    def _ilk_sablon(self):
        """Hiç kutu yokken açılışta «Her yönden» şablonu havuzun en çok yazılanlarıyla dolar (tek geri alınabilir adım)."""
        if self.model.ogeler or not self._havuz:
            return
        try:
            self._sablon_uygula("her_yonden", True)
            self.model.kaydedildi()          # varsayılan örnek "değişiklik" sayılmaz; Geri al ile kaldırılabilir
            self._baslik_yaz()
        except Exception:               # noqa
            pass

    # ------------------------------------------------------------------ düzenleme işlemleri
    def _duzen_modu(self):
        """Düzenlemeye başlarken oynatma durur, kutular asıl yerine döner."""
        if self._oynuyor or self._t is not None:
            self._durdur()

    def _kutu_sec(self, kimlik):
        self._duzen_modu()
        self.model.sec(kimlik)

    def _alan_yaz(self, ad, fn, birlestir=None, kimlik=None):
        k = kimlik or self.model.secili
        if not k:
            return
        def f(m):
            o = m.oge(k)
            if o:
                fn(o)
        self.model.degistir(ad, f, "alan", birlestir)

    def _hedefler(self, ad):
        """Seçili kutu; yoksa 'hepsine uygula' sorusu. [] = uygulanacak kutu yok."""
        if self.model.secili:
            return [self.model.secili]
        if not self.model.ogeler:
            self._toast("Önce kareye bir yorum bırak; sonra animasyonunu seçebilirsin.")
            return []
        if Onay.sor(self, "Hepsine uygulansın mı?", f"Hiçbir kutu seçili değil. «{ad}» bütün yorum kutularına uygulansın mı?", "Vazgeç", "Hepsine uygula"):
            return [o["id"] for o in self.model.ogeler]
        return []

    def _uygula(self, ad, fn, birlestir=None):
        ids = self._hedefler(ad)
        if not ids:
            return
        def f(m):
            for k in ids:
                o = m.oge(k)
                if o:
                    fn(o)
                    o.update({a: v for a, v in ya.normallestir(o).items() if a in ("giris", "cikis", "kalis", "gecikme", "olcek")})
        self.model.degistir(ad, f, "alan", birlestir)

    def _giris_tur(self, tur):
        def f(o):
            g = o["giris"]
            g["tur"] = tur
            g["sure"] = ya.VARSAYILAN_SURE[tur]
            if tur in ("ekran_disindan", "kayarak") and g.get("yon") not in ya.YONLER:
                g["yon"] = "sag" if tur == "ekran_disindan" else "sol"
        self._uygula(f"Giriş: {TUR_AD[tur]}", f)

    def _cikis_tur(self, tur):
        def f(o):
            c = o["cikis"]
            c["tur"] = tur
            if tur == "yok":
                o["kalis"] = None
            else:
                c["sure"] = 0.0 if tur == "ansizin" else 0.35
                if o.get("kalis") is None:
                    o["kalis"] = 1.5
                if tur == "kayarak" and c.get("yon") not in ya.YONLER:
                    c["yon"] = "sol"
        self._uygula({"yok": "Çıkış: kalsın", "solarak": "Çıkış: kaybol", "kayarak": "Çıkış: kay", "ansizin": "Çıkış: ışınlan"}[tur], f)

    def _yon_sec(self, hedef, yon):
        def f(o):
            o["giris" if hedef == "giris" else "cikis"]["yon"] = yon
        self._uygula("Yönü değiştir", f)

    def _sure(self, v):
        self._uygula("Giriş süresini değiştir", lambda o: o["giris"].update(sure=0.0 if o["giris"]["tur"] == "ansizin" else float(v)), "sure")

    def _gecikme(self, v):
        self._uygula("Giriş zamanını değiştir", lambda o: o.update(gecikme=float(v)), "gecikme")

    def _kalis(self, v):
        def f(o):
            o["kalis"] = v
            if v is not None and o["cikis"]["tur"] == "yok":
                o["cikis"].update(tur="solarak", sure=0.35)
        self._uygula("Kalış süresini değiştir", f, "kalis")

    def _ust_uste(self, a):
        def f(m):
            m.ust_uste = bool(a)
            if not a:
                t = None
                for o in sorted(m.ogeler, key=lambda o: o["gecikme"]):
                    t = o["gecikme"] if t is None else t
                    o["gecikme"] = round(t, 2)
                    b = ya.bitis_sn(o)
                    t = (b if b is not None else o["gecikme"] + o["giris"]["sure"]) + 0.15
        self.model.degistir("Üst üste binme: " + ("açık" if a else "kapalı, sırayla"), f, "yapi")

    def _tasi(self, kimlik, x, y, bitti):
        self._duzen_modu()
        x = max(SAHNE.left() + 100, min(SAHNE.right() - 100, x))
        y = max(SAHNE.top() + 100, min(SAHNE.bottom() - 100, y))
        if self._once is None:
            self._once = self.model.anlik()
        self.model.canli(lambda m: (m.oge(kimlik).update(x=round(x, 1), y=round(y, 1)) if m.oge(kimlik) else None))
        if bitti:
            self.model.gecmise_yaz("Kutuyu taşı", self._once)
            self._once = None

    def _olcekle(self, kimlik, deger, bitti):
        self._duzen_modu()
        if self._once is None:
            self._once = self.model.anlik()
        self.model.canli(lambda m: (m.oge(kimlik).update(olcek=round(deger, 2)) if m.oge(kimlik) else None))
        if bitti:
            self.model.gecmise_yaz("Kutuyu boyutlandır", self._once)
            self._once = None

    def _ok_yon(self, kimlik, yon, bitti):
        if self._once is None:
            self._once = self.model.anlik()
        self.model.canli(lambda m: (m.oge(kimlik)["giris"].update(yon=yon) if m.oge(kimlik) else None))
        if bitti:
            self.model.gecmise_yaz("Giriş yönünü değiştir", self._once)
            self._once = None

    def _zaman_surukle(self, kimlik, alan, deger, bitti):
        self._duzen_modu()
        if self._once is None:
            self._once = self.model.anlik()
        def f(m):
            o = m.oge(kimlik)
            if o:
                if alan == "gecikme":
                    o["gecikme"] = deger
                else:
                    o["giris"]["sure"] = deger
        self.model.canli(f, "zaman")
        if bitti:
            self.model.gecmise_yaz("Giriş zamanını değiştir" if alan == "gecikme" else "Giriş süresini değiştir", self._once)
            self._once = None

    def _metin_yaz(self, kimlik, metin):
        self._alan_yaz("Yorum metnini değiştir", lambda o: o.update(metin=metin), None, kimlik)

    def _katman(self, d):
        o = self._slot_hedef()
        if not o:
            return
        zs = [x["z"] for x in self.model.ogeler]
        yeni = (max(zs) + 1) if d > 0 else (min(zs) - 1)
        self._alan_yaz("Katmanı değiştir", lambda x: x.update(z=yeni))

    # ---- ekle / sil / çoğalt
    def _yeni_oge(self, metin, x=None, y=None):
        m = self.model
        son = None
        if m.secili and m.oge(m.secili):
            son = m.oge(m.secili)
        elif m.ogeler:
            son = max(m.ogeler, key=lambda o: o["gecikme"])
        n = len(m.ogeler)
        o = {"id": m.yeni_kimlik(), "metin": metin, "nick": "izleyici", "nick_renk": nick_rengi_sec(metin),
             "w": 900.0, "h": 150.0, "x": x if x is not None else 540.0, "y": y if y is not None else 760.0 + (n % 6) * 160.0,
             "z": (max([q["z"] for q in m.ogeler]) + 1) if m.ogeler else 0,
             "gecikme": round((max(q["gecikme"] for q in m.ogeler) + 0.6) if m.ogeler else 0.4, 2),
             "giris": copy.deepcopy(son["giris"]) if son else {"tur": "ekran_disindan", "yon": "sag", "sure": 0.4},
             "cikis": copy.deepcopy(son["cikis"]) if son else {"tur": "yok"},
             "kalis": son["kalis"] if son else None, "olcek": 1.0, "aci": 0}
        return ya.normallestir(o) | {k: o[k] for k in ("id", "metin", "nick", "nick_renk")}

    def _ekle(self, metin, x=None, y=None, ad="Yorum ekle"):
        self._duzen_modu()
        if len(self.model.ogeler) >= 40:
            self._toast("Çok fazla yorum; video yoğun görünebilir.")
        o = self._yeni_oge(metin, x, y)
        def f(m):
            m.ogeler.append(StudyoModel._hazir(o, len(m.ogeler)))
            m.secili = o["id"]
        self.model.degistir(ad, f, "yapi")
        self.model.secim_degisti.emit(o["id"])

    def _havuzdan(self, i, x, y):
        if 0 <= i < len(self._havuz):
            self._ekle(self._havuz[i]["metin"], round(max(60, min(W - 60, x)), 1), round(y, 1), "Yorumu kareye bırak")

    def _havuz_ekle(self, i):
        if 0 <= i < len(self._havuz):
            self._ekle(self._havuz[i]["metin"], ad="Yorumu ekle")

    def _yeni_yorum(self):
        m = ad_sor(self, "Yeni yorum", "", "Ekle")
        if m:
            self._ekle(m[:200], ad="Yeni yorum yaz")

    def sil(self):
        k = self.model.secili
        if not k:
            return
        def f(m):
            m.ogeler = [o for o in m.ogeler if o["id"] != k]
            m.secili = ""
        self.model.degistir("Kutuyu sil", f, "yapi")
        self.model.secim_degisti.emit("")

    def cogalt(self):
        o = self._slot_hedef()
        if not o:
            return
        yeni = copy.deepcopy(o)
        yeni["id"] = self.model.yeni_kimlik()
        yeni["x"], yeni["y"] = o["x"] + 40, o["y"] + 70
        yeni["gecikme"] = round(o["gecikme"] + 0.5, 2)
        yeni["z"] = max(q["z"] for q in self.model.ogeler) + 1
        def f(m):
            m.ogeler.append(yeni)
            m.secili = yeni["id"]
        self._duzen_modu()
        self.model.degistir("Kutuyu çoğalt", f, "yapi")
        self.model.secim_degisti.emit(yeni["id"])

    def _hepsini_sil(self):
        if not self.model.ogeler:
            return
        if Onay.sor(self, "Bütün kutular silinsin mi?", "Geri al ile döndürebilirsin.", "Vazgeç", "Hepsini sil", True):
            def f(m):
                m.ogeler = []
                m.secili = ""
                m.sablon_id = None
            self._duzen_modu()
            self.model.degistir("Bütün kutuları sil", f, "yapi")

    # ---- şablon
    def _sablon_ac(self):
        d = SablonDiyalogu(self, self._sablon_klasoru, self.model.sablon_id)
        d.uygula_istendi.connect(self._sablon_uygula)
        d.hata.connect(lambda m: self._toast(m, True))
        d.exec()
        self.sablon_seridi.yenile(self.model.sablon_id)

    def _sablon_uygula(self, sid, doldur):
        try:
            s = ya.yukle(sid, self._sablon_klasoru)
        except KeyError as e:
            self._toast(str(e), True)
            return
        mevcut = list(self.model.ogeler)
        if doldur and self._havuz:
            kaynak = [{"metin": h["metin"], "nick": "izleyici", "nick_renk": nick_rengi_sec(h["metin"])} for h in self._havuz]
        elif mevcut:
            kaynak = [{k: o[k] for k in ("metin", "png", "w", "h", "nick", "nick_renk") if k in o and o[k] is not None} for o in mevcut]
        elif self._havuz:
            kaynak = [{"metin": h["metin"], "nick": "izleyici", "nick_renk": nick_rengi_sec(h["metin"])} for h in self._havuz]
        else:
            self._toast("Şablonu uygulamak için önce en az bir yorum ekle.", True)
            return
        kaynak = kaynak[:max(len(s["slotlar"]), len(mevcut) or 0) or len(s["slotlar"])]
        yeni = ya.sablondan_ogeler(s, kaynak, self.model.sure(8.0))
        for i, (o, k) in enumerate(zip(yeni, kaynak)):
            for a in ("metin", "png", "nick", "nick_renk"):
                if k.get(a) is not None:
                    o[a] = k[a]
            o["id"] = f"y{i + 1}"
            o.setdefault("nick", "izleyici")
            o.setdefault("nick_renk", nick_rengi_sec(o.get("metin", "")))
        def f(m):
            m.ogeler = [StudyoModel._hazir(o, i) for i, o in enumerate(yeni)]
            m.sablon_id = sid
            m.secili = ""
        self._duzen_modu()
        self.model.degistir(f"Şablon: {s['ad']}", f, "yapi")
        self.model.secim_degisti.emit("")
        self.alan.uyar()
        self._toast(f"«{s['ad']}» uygulandı. Geri al ile döndürebilirsin.")

    def _sablon_kaydet(self):
        if not self.model.ogeler:
            self._toast("Kaydedilecek kutu yok. Önce kareye yorum yerleştir.", True)
            return
        ad = ad_sor(self, "Şablon adı", "", "Kaydet")
        if not ad:
            return
        sure = self.model.sure(8.0)
        yay = max(0.1, sure - 0.3 - 1.2)
        slotlar = []
        for o in sorted(self.model.ogeler, key=lambda o: o["gecikme"]):
            n = ya.normallestir(o)
            slotlar.append({"x": round(n["x"] / W, 4), "y": round(n["y"] / H, 4), "giris": n["giris"], "cikis": n["cikis"],
                            "bas": round(min(1.0, max(0.0, (n["gecikme"] - 0.3) / yay)), 4), "kalis": n["kalis"], "olcek": n["olcek"], "aci": n["aci"], "z": n["z"]})
        try:
            sid = ya.kaydet({"id": ad, "ad": ad, "aciklama": f"{len(slotlar)} kutu · kendi şablonun", "slotlar": slotlar}, self._sablon_klasoru)
            self.model.degistir("Şablon olarak kaydet", lambda m: setattr(m, "sablon_id", sid), "alan")
            self.sablon_seridi.yenile(sid)
            self._toast(f"«{ad}» şablon olarak kaydedildi.")
        except (OSError, ValueError) as e:
            self._toast(f"Şablon kaydedilemedi: {e}", True)

    # ------------------------------------------------------------------ oynatma (yorum_anim.konum)
    def _oynat_dugme(self):
        if self._oynuyor:
            self._duraklat()
        else:
            self._baslat()

    def _baslat(self):
        if not self.model.ogeler:
            self._toast("Oynatmak için önce kareye yorum yerleştir.")
            return
        self.alan.metin_duzenle_bitir(False)
        son = self.model.sure()
        if self._t is None or self._t >= son - 0.02:
            self._t = 0.0
        self._ofset = self._t
        self._oynuyor = True
        self._saat.start()
        self._zaman.start()
        self.galeri.oynuyor_ata(True)
        self.model.sec("")

    def _duraklat(self):
        self._zaman.stop()
        self._oynuyor = False
        self.galeri.oynuyor_ata(False)

    def _durdur(self):
        """Oynatmayı bırak, düzenleme görünümüne dön."""
        self._zaman.stop()
        self._oynuyor = False
        self._t = None
        self.galeri.oynuyor_ata(False)
        self.zaman.oynatma_ata(None)
        self.alan.zamani_goster(None, self.model.ogeler)
        self._baslik_yaz()

    def _basa_sar(self):
        self._durdur()

    def _kare(self):
        if not self.isVisible() or self.isMinimized():
            self._duraklat()
            return
        t = self._ofset + self._saat.elapsed() / 1000.0
        son = self.model.sure()
        if t >= son:
            t = son
            self._duraklat()
        self._t = t
        self.alan.zamani_goster(t, self.model.ogeler)
        self.zaman.oynatma_ata(t)
        self._baslik_yaz()

    def _zamana_git(self, t):
        """Cetvele tıklama: oynatma noktasını koy, o andaki görüntüyü göster."""
        self._duraklat()
        self._t = t
        self.model.sec("")
        self.alan.zamani_goster(t, self.model.ogeler)
        self.zaman.oynatma_ata(t)
        self._baslik_yaz()

    # ------------------------------------------------------------------ arka plan karesi
    def _arka_iste(self):
        try:
            k = self._proje["kaynak"]
            dosya = self._klasor / str(k.get("dosya") or "kesit.mp4")
            if not dosya.is_file():
                return
            son = self._proje["bolumler"]["son"]
            sn = float(son["bas"]) if son["bit"] > son["bas"] else max(0.0, float(self._proje["bolumler"]["ana"]["bit"]) - 1.0)
            kutu = edit_proje.kirpma_kutusu(self._proje, sn, int(k.get("genislik") or 1920), int(k.get("yukseklik") or 1080))
            self._isler.start(_ArkaIsi(self._sinyal, dosya, sn, kutu, self._iptal))
        except Exception:               # noqa — zemin yalnız süs
            pass

    def _arka_geldi(self, im):
        self.alan.arka_ata(QPixmap.fromImage(im))

    # ------------------------------------------------------------------ geri al / kapanış
    def geri_al(self):
        if self.alan.duzenleniyor():
            return
        self._duzen_modu()
        self.model.geri_al()

    def yinele(self):
        if self.alan.duzenleniyor():
            return
        self._duzen_modu()
        self.model.yinele()

    def yorumlar(self):
        """Güncel proje['yorumlar'] sözlüğü."""
        return self.model.yorumlar_sozlugu(self._proje.get("yorumlar"))

    def _bitti(self):
        self._kapat("kaydet")

    def kapat_iste(self):
        if self.model.kirli_mi():
            d = _UcDugmeli(self)
            if d.exec() != d.DialogCode.Accepted:
                return
            self._kapat(d.sonuc)
        else:
            self._kapat("at")

    def _kapat(self, nasil):
        self._kapaniyor = True
        self._zaman.stop()
        if nasil == "kaydet":
            self.model.kaydedildi()
            self.yorumlar_guncellendi.emit(self.yorumlar())
        self.close()

    def closeEvent(self, e):
        if not self._kapaniyor and self.model.kirli_mi():
            e.ignore()                       # kaydedilmemiş değişiklik: onay sor (olay döngüsü dönünce)
            QTimer.singleShot(0, self.kapat_iste)
            return
        self._zaman.stop()
        self._isleri_durdur()
        self.kapandi.emit()
        super().closeEvent(e)

    def _isleri_durdur(self):
        """Arka plan işleri: iptal bayrağı + en çok 2 sn bekle; sonra sinyaller kesilir (yıkımda yarış olmasın)."""
        try:
            self._iptal.set()
            self._isler.clear()
        except RuntimeError:
            return
        self._isler.waitForDone(2000)
        for sg in (self._sinyal.png, self._sinyal.arka):
            try:
                sg.disconnect()
            except (RuntimeError, TypeError):
                pass

    def _boyut_degistir(self):
        self._buyuk = not self._buyuk
        self.b_boyut._ikon_ad = "minimize-2" if self._buyuk else "maximize-2"
        self._ikonlari_boya()
        self.b_boyut.setToolTip("Küçük pencere" if self._buyuk else "Tam ekran")
        self._yerlestir()

    def _yerlestir(self):
        ekran = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        if self._buyuk:
            self.setGeometry(ekran)
        else:
            w, h = int(ekran.width() * 0.8), int(ekran.height() * 0.8)
            self.setGeometry(ekran.x() + (ekran.width() - w) // 2, ekran.y() + (ekran.height() - h) // 2, w, h)

    def goster(self):
        self._yerlestir()
        self.show()
        self.raise_()
        self.activateWindow()
        self.alan.uyar()

    def changeEvent(self, e):
        if self.isMinimized() and self._oynuyor:
            self._duraklat()
        super().changeEvent(e)

    def hideEvent(self, e):
        if self._oynuyor:
            self._duraklat()
        super().hideEvent(e)

    # ---- klavye
    def keyPressEvent(self, e):
        k = e.key()
        odak = QApplication.focusWidget()
        yazi = isinstance(odak, (QLineEdit, QDoubleSpinBox))
        if k == Qt.Key_Escape:
            if self.alan.duzenleniyor():
                self.alan.metin_duzenle_bitir(False)
            elif self._oynuyor or self._t is not None:
                self._durdur()
            elif yazi:
                odak.clearFocus()
            elif self.model.secili:
                self.model.sec("")
            elif not self._buyuk:
                self._boyut_degistir()
            e.accept()
            return
        if k in (Qt.Key_Delete, Qt.Key_Backspace) and not yazi and self.model.secili:
            self.sil()
            e.accept()
            return
        if k == Qt.Key_Space and not yazi:
            self._oynat_dugme()
            e.accept()
            return
        if e.modifiers() & Qt.ControlModifier and not yazi:
            if k == Qt.Key_Z:
                (self.yinele if e.modifiers() & Qt.ShiftModifier else self.geri_al)()
                e.accept(); return
            if k == Qt.Key_Y:
                self.yinele(); e.accept(); return
            if k == Qt.Key_D:
                self.cogalt(); e.accept(); return
        super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < 52 and self.windowHandle() and not self._buyuk:
            self.windowHandle().startSystemMove()
        super().mousePressEvent(e)
