"""Edit Konsolu penceresi (v5.2). Kendi üst düzey penceresi: tam ekran açılır; küçült / büyüt-küçült / kapat.
Esc önce seçimi bırakır, sonra Short tam ekranından, açık panelden, tam ekrandan çıkarır; Esc HİÇBİR ZAMAN uygulamayı kapatmaz.

    EditPenceresi(olay_klasoru, parent=None, tam_ekran=True).show()

Düzen: başlık (48) / şerit (48) / [SOLDA ham 16:9 düzenleme · SAĞDA Short CANLI önizleme · en sağda özellik sütunu] / zaman çizelgesi.
Oynat ham ve önizlemeyi birlikte sürer (render gerekmez). `Dışa aktar` -> tam render (edit/son.mp4) -> Kapak adımı -> Dışa aktar sihirbazı.
`Son halini dosya olarak gör` hızlı render'ı AYRI küçük pencerede açar; ana pencereye dokunmaz."""
from __future__ import annotations

import inspect
import logging
import weakref
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSizeGrip, QSizePolicy, QSplitter, QStackedWidget,
                               QVBoxLayout, QWidget)

from arayuz.edit import kisayollar
from arayuz.edit.edit_depo import EditDepo, ik, olay_adi, tarih_no
from arayuz.edit.komutlar import Islemler, yorum_sonucunu_uygula
from arayuz.edit.onizleme import Onizleme
from arayuz.edit.sag_sutun import SagSutun
from arayuz.edit.serit import Serit
from arayuz.edit.zaman_cizelgesi import ZamanCizelgesi
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import BosDurum, DiyalogTaban, HataPaneli, Iskelet, Onay
from arayuz.ortak.v3_bilesenler import KuyrukSatiri
from olayani.medya import edit_proje as ep

log = logging.getLogger("olayani.arayuz.edit")
_SAKLI_ISLER = []          # pencere kapanınca süren yapay zekâ işleri bitene dek canlı tutulur
_ACIK = []                 # açık pencereleri canlı tut (arayuz Qt sahipsiz pencereyi silmesin)
RAY_ESIK = 1100            # bu genişlikten dar pencerede sağ panel ikon rayında başlar
PANEL_EN = {"L": 360, "M": 320, "S": 280}
_ayar = lambda: QSettings("OlayAni", "arayuz")      # noqa


class _KapatSor(DiyalogTaban):
    sonuc = "vazgec"

    def __init__(self, parent):
        super().__init__(parent, 460, "Kaydedilmemiş değişikliklerin var")
        m = QLabel("Kapatırsan son kaydettiğinden sonraki işlemler kaybolur.")
        m.setWordWrap(True)
        m.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')}; background:transparent;")
        self.govde.addWidget(m)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        satir.addStretch(1)
        dugmeler = []
        for metin, ad, stil in (("Vazgeç", "vazgec", "ikincil"), ("Kaydetmeden kapat", "kapat", "tehlike"), ("Kaydet ve kapat", "kaydet", "birincil")):
            b = QPushButton(metin)
            b.setProperty("tur", stil)
            b.setMinimumHeight(40)
            b.setCursor(Qt.PointingHandCursor)
            b.ensurePolished()
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(metin) + 56)        # iç boşluk dahil: metin asla kesilmez
            b.clicked.connect(lambda _=False, a=ad: self._bitir(a))
            satir.addWidget(b)
            dugmeler.append(b)
            if ad == "kaydet":
                b.setDefault(True)
                b.setFocus()
        # kutu, üç düğme yan yana sığacak kadar geniş olur (düğmeler üst üste binmez)
        gerekli = sum(b.minimumWidth() for b in dugmeler) + satir.spacing() * 2 + 48 + 8
        self.kutu.setFixedWidth(max(460, gerekli))
        self.govde.addLayout(satir)

    def _bitir(self, ad):
        self.sonuc = ad
        self.accept()



class _Toast(QFrame):
    """Alt ortada kısa bildirim; isteğe bağlı tek eylem düğmesi (örn. [Tekrar dene])."""

    def __init__(self, ust):
        super().__init__(ust)
        self.setObjectName("EditToast")
        self._boya()
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 8, 8, 8)
        h.setSpacing(8)
        self.et = QLabel()
        self.et.setWordWrap(True)
        self.b = QPushButton()
        self.b.setProperty("tur", "metin")
        self.b.setCursor(Qt.PointingHandCursor)
        h.addWidget(self.et, 1)
        h.addWidget(self.b)
        self._eylem = None
        self.yer = None                  # yer(ust, genislik, yukseklik) -> QPoint: balonun konumu (varsayılan alt orta)
        self.b.clicked.connect(self._tikla)
        self.hide()
        self._z = QTimer(self)
        self._z.setSingleShot(True)
        self._z.timeout.connect(self.hide)
        T.temaDegisti.connect(self._tema_sinyali)

    def _tema_sinyali(self, *_):
        self._boya()

    def _boya(self):
        self.setStyleSheet(f"QFrame#EditToast {{ background:{T.tok('yuzey2')}; border:1px solid {T.tok('ayrac_guclu')}; border-radius:{T.R_KART}px; }}"
                           f"QLabel {{ color:{T.tok('metin1')}; background:transparent; border:none; {T.tip_qss('govde')} }}")

    def _tikla(self):
        self.hide()
        if self._eylem:
            self._eylem()

    def goster(self, metin, sure=2800, eylem=None):
        self.et.setText(metin)
        self._eylem = eylem[1] if eylem else None
        self.b.setVisible(bool(eylem))
        if eylem:
            self.b.setText(eylem[0])
            sure = max(sure, 7000)
        ust = self.parentWidget()
        self.setMaximumWidth(max(240, min(560, ust.width() - 40)))
        self.setFixedWidth(self.maximumWidth())
        self.adjustSize()
        nokta = None
        if callable(self.yer):
            try:
                nokta = self.yer(ust, self.width(), self.height())
            except RuntimeError:
                nokta = None
        if nokta is None:
            nokta = QPoint((ust.width() - self.width()) // 2, ust.height() - self.height() - 28)
        self.move(nokta)
        self.show()
        self.raise_()
        self._z.start(sure)


class _ElideEtiket(QLabel):
    """Sığmayınca sondan "…" ile kısalan etiket; tam metin ipucunda."""

    def paintEvent(self, e):
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, p.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))


class _Baslik(QFrame):
    """Kendi başlık çubuğu: tutup sürükle (küçük pencerede), çift tık büyüt/küçült."""

    def __init__(self, pencere):
        super().__init__(pencere)
        self.p = pencere

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.p.isFullScreen():
            h = self.p.windowHandle()
            if h is not None:
                h.startSystemMove()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.p.tam_degistir()




class EditPenceresi(QWidget):
    kapandi = Signal()
    bitti = Signal(str)                         # tam render dosya yolu

    def __init__(self, olay_klasoru, parent=None, tam_ekran=True):
        super().__init__(None)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setObjectName("EditPenceresi")
        self.setStyleSheet(f"QWidget#EditPenceresi {{ background:{T.tok('zemin')}; }}")
        self.setMinimumSize(800, 560)
        self.klasor = Path(olay_klasoru)
        self._ust_ebeveyn = parent
        self._tam_istek = bool(tam_ekran)
        self._sinema = False
        self._bitir_akisi = False
        self._kapaniyor = False
        self._ray_elle = None
        self._dar_ray_onceki = None
        self._dosya_pencere = None
        self._yorum_dlg = None
        self._acik_baglantilar = []
        self._ai_isler = {}
        self.setWindowTitle(f"Edit Konsolu · {olay_adi(self.klasor)}")
        self.depo = EditDepo(self.klasor, self)
        self.islem = Islemler(self.depo)
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)
        self.baslik = self._baslik_kur()
        kok.addWidget(self.baslik)
        self.yigin = QStackedWidget()
        kok.addWidget(self.yigin, 1)
        self._yukleniyor_sayfasi()
        self._kapak = self._disa = self._studyo_pencere = None
        self.toast_et = _Toast(self)
        self.toast_et.yer = self._toast_yeri
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(16, 16)
        self.grip.hide()
        _ACIK.append(self)
        T.temaDegisti.connect(self._tema_sinyali)
        QTimer.singleShot(0, self._yukle)


    # ------------------------------------------------------------ iskelet sayfaları
    def _yukleniyor_sayfasi(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(12)
        for en, boy in ((420, 18), (320, 18), (380, 18)):
            v.addWidget(Iskelet(en, boy), 0, Qt.AlignCenter)
        t = QLabel("Edit açılıyor…")
        t.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')};")
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        self.yigin.addWidget(w)
        self.yigin.setCurrentWidget(w)
        self._yuk_sayfa = w

    def _yukle(self):
        d = self.depo.yukle()
        if d == "kaynak_yok":
            self._hata_sayfasi(BosDurum("film", "Uzun kesit henüz inmedi.", "Kesit inince Edit Konsolu burada açılır.", ("Olaya dön", self.close)))
            return
        if d == "bozuk":
            kutu = QWidget()
            v = QVBoxLayout(kutu)
            v.setAlignment(Qt.AlignCenter)
            h = HataPaneli("Edit dosyası okunamadı.", "Dosya bozulmuş olabilir. Sıfırlarsan oto edit'in ilk önerisiyle yeniden başlar; eski dosya yedeklenir.",
                           [("Sıfırla (oto edit'e dön)", self._bozuk_sifirla), ("Olaya dön", self.close)], self.depo.hata)
            h.setMaximumWidth(560)
            v.addWidget(h)
            self._hata_sayfasi(kutu)
            return
        self._ana_kur()

    def _hata_sayfasi(self, w):
        self.yigin.addWidget(w)
        self.yigin.setCurrentWidget(w)
        self._kapat_sayfa = w

    def _bozuk_sifirla(self):
        if self.depo.bozuk_sifirla() == "tamam":
            self._ana_kur()
        else:
            self.toast("Edit sıfırlanamadı. Olay Detay'dan kesiti kontrol et.")

    # ------------------------------------------------------------ ana arayüz
    def _ana_kur(self):
        self.ana = QWidget()
        v = QVBoxLayout(self.ana)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        # render kartı: üst katmanda kayan kart (yerleşimi İTMEZ)
        self.kuyruk = KuyrukSatiri("film", "Video hazırlanıyor…", ("", "gri"), 0, "", [("Vazgeç", self._render_iptal, "ikincil")], parent=self.ana)
        self.kuyruk.hide()
        self.serit = Serit()
        v.addWidget(self.serit)
        self.bolme = QSplitter(Qt.Vertical)
        self.bolme.setChildrenCollapsible(False)
        self.bolme.setHandleWidth(8)
        self.bolme.setStyleSheet(f"QSplitter::handle {{ background:transparent; }} QSplitter::handle:hover {{ background:{T.tok('yuzey3')}; }}")
        self.ust_alan = QWidget()
        self.ust_h = QHBoxLayout(self.ust_alan)
        self.ust_h.setContentsMargins(8, 8, 0, 8)
        self.ust_h.setSpacing(8)
        self.onizleme = Onizleme(self.depo)
        self.ust_h.addWidget(self.onizleme, 1)
        self.sutun = SagSutun(self.depo, self.islem, self)
        self.panel = self.sutun
        self.sutun.toast_ata(self.toast)
        self.sutun.zaman_ata(self.onizleme.t)
        self.ust_h.addWidget(self.sutun)
        self.b_panel = QPushButton(" Panel")
        self.b_panel.setProperty("tur", "hayalet")
        self.b_panel.setCursor(Qt.PointingHandCursor)
        self.b_panel.setFixedHeight(40)
        self.b_panel.setFocusPolicy(Qt.NoFocus)
        self.b_panel.setToolTip("Özellik panelini daralt / genişlet (Ctrl+\\)")
        self.b_panel.setAccessibleName("Özellik panelini daralt")
        self.b_panel.clicked.connect(self.panel_daralt_ac)
        self.onizleme.ek_alan.addWidget(self.b_panel)
        self.cizelge = ZamanCizelgesi(self.depo)
        self.bolme.addWidget(self.ust_alan)
        self.bolme.addWidget(self.cizelge)
        self.bolme.setStretchFactor(0, 5)
        self.bolme.setStretchFactor(1, 3)
        self.ust_alan.setMinimumHeight(250)
        self.cizelge.setMinimumHeight(120)
        self.bolme.splitterMoved.connect(self._bolme_tasindi)
        self.bolme.installEventFilter(self)
        v.addWidget(self.bolme, 1)
        self.yigin.addWidget(self.ana)
        self.yigin.setCurrentWidget(self.ana)
        # bağlantılar
        self.onizleme.konum_degisti.connect(self.cizelge.konum_ata)
        self.onizleme.secildi.connect(self._sec)
        self.onizleme.cift_tik.connect(self.onizleme.oynat_duraklat)
        self.onizleme.tam_istek.connect(self.sinema_degistir)
        self.onizleme.hata.connect(self.toast)
        self.onizleme.oynama_degisti.connect(self._oynama)
        self.onizleme.ham_oran_degisti.connect(lambda *_: None)
        self.cizelge.ara.connect(self._cizgi_ara)
        self.cizelge.secildi.connect(self._sec)
        self.cizelge.bolum_ekle.connect(lambda n: self._bolum_ekle(("kanca", "ana", "son")[n]))
        self.serit.eylem.connect(self._eylem)
        self.serit.yerlesim_istendi.connect(self.onizleme.yerlesim_ayarla)
        self.serit.kadraj_istendi.connect(lambda: self._ai_istendi("kadraj"))
        self.serit.ai_istendi.connect(self._ai_istendi)
        self.serit.yuz_istendi.connect(lambda: self.onizleme.yuzu_bul())
        self.serit.ipucu_ver.connect(self.toast)
        self.sutun.animasyon.connect(self._animasyon)
        self.sutun.ipucu_ver.connect(self.toast)
        self.sutun.istek.connect(self._panel_istek)
        self.sutun.secim_istegi.connect(self._sec_panelden)
        self.sutun.mod_degisti.connect(lambda *_: self._panel_dugmesi())
        self.sutun.cekmece_degisti.connect(lambda *_: QTimer.singleShot(0, self._bolme_uygula))
        self.depo.kirli_degisti.connect(self._kirli)
        self.depo.kaydedildi.connect(self._kaydedildi)
        self.depo.render_ilerledi.connect(self._render_ilerledi)
        self.depo.render_bitti.connect(self._render_bitti)
        self.depo.yigin.canUndoChanged.connect(self._geri_durum)
        self.depo.yigin.canRedoChanged.connect(self._geri_durum)
        self.depo.yigin.undoTextChanged.connect(self._geri_durum)
        self.depo.yigin.redoTextChanged.connect(self._geri_durum)
        self.depo.degisti.connect(self._baslik_yaz)
        self.depo.degisti.connect(self._serit_durumu)
        kisayollar.kur(self)
        self.sutun.goster("proje")
        self.onizleme.kaynak_ata()
        self.cizelge.ilk_kur()
        self._baslik_yaz()
        self._geri_durum()
        self._kirli(False)
        self._serit_durumu()
        self._duzen(zorla=True)
        QTimer.singleShot(0, self._bolme_uygula)
        QTimer.singleShot(150, self._bolme_uygula)
        self.depo.dalga_iste()
        if self.depo.taslak_bulundu:
            QTimer.singleShot(250, self._taslak_sor)

    def _taslak_sor(self):
        if Onay.sor(self, "Kaydedilmemiş edit bulundu.", "Önceki oturumdan kalan değişiklikler var. Geri yüklemek ister misin?", "At", "Geri yükle"):
            self.depo.taslak_yukle()
        else:
            self.depo.taslak_at()

    def _serit_durumu(self):
        if self.depo.proje is None or not hasattr(self, "serit"):
            return
        from arayuz.edit import koprusu
        self.serit.kamera_ata(ep.kamera_aktif(self.depo.proje), bool((self.depo.proje["kirpma"].get("ust_alt") or {}).get("kamera")), koprusu.chat_acik(self.depo.proje))
        self.serit.kanca_var_ata(koprusu.bolum_var(self.depo.proje, "kanca"))

    # ------------------------------------------------------------ başlık çubuğu
    def _baslik_kur(self):
        b = _Baslik(self)
        b.setObjectName("EditBaslik")
        b.setFixedHeight(48)
        b.setStyleSheet(f"QFrame#EditBaslik {{ background:{T.tok('yuzey1')}; border-bottom:1px solid {T.tok('ayrac')}; }}")
        h = QHBoxLayout(b)
        h.setContentsMargins(16, 0, 8, 0)
        h.setSpacing(4)
        self.ad_et = _ElideEtiket("")
        self.ad_et.setStyleSheet(f"{T.tip_qss('govde_k')} color:{T.tok('metin1')}; background:transparent;")
        self.ad_et.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.ad_et.setMinimumWidth(40)
        h.addWidget(self.ad_et, 1)
        self.b_geri = self._tb("Geri al", "undo", "Geri al (Ctrl+Z)")
        self.b_geri.clicked.connect(self.geri_al)
        self.b_ileri = self._tb("Yinele", "redo", "Yinele (Ctrl+Y)")
        self.b_ileri.clicked.connect(self.yinele)
        self.b_kaydet = self._tb("Kaydet", "save", "Kaydet (Ctrl+S)")
        self.b_kaydet.clicked.connect(self.kaydet)
        for x in (self.b_geri, self.b_ileri, self.b_kaydet):
            h.addWidget(x)
        h.addStretch(1)
        self.b_bitir = QPushButton(" Dışa aktar")
        self.b_bitir.setIcon(ik("chevron-right", 18, T.tok("vurgu_ustu")))
        self.b_bitir.setProperty("tur", "birincil")
        self.b_bitir.setFixedHeight(40)
        self.b_bitir.setCursor(Qt.PointingHandCursor)
        self.b_bitir.setToolTip("Videoyu hazırla, kapak seç ve dışa aktar (Ctrl+E)")
        self.b_bitir.setMinimumWidth(self.b_bitir.sizeHint().width() + 14)
        self.b_bitir.clicked.connect(self.bitir)
        self.b_menu = QPushButton()
        self.b_menu.setIcon(ik("chevron-down", 18, T.tok("metin1")))
        self.b_menu.setProperty("tur", "ikincil")
        self.b_menu.setFixedSize(40, 40)
        self.b_menu.setCursor(Qt.PointingHandCursor)
        self.b_menu.setToolTip("Daha fazla dışa aktarma seçeneği")
        self.b_menu.setAccessibleName("Dışa aktarma seçenekleri")
        self.b_menu.clicked.connect(self._disa_menu)
        h.addWidget(self.b_bitir)
        h.addWidget(self.b_menu)
        h.addSpacing(8)
        self.b_kucult = self._pb("minus", "Küçült")
        self.b_kucult.clicked.connect(self.showMinimized)
        self.b_boyut = self._pb("minimize-2", "Küçük pencere")
        self.b_boyut.clicked.connect(self.tam_degistir)
        self.b_kapat = self._pb("x", "Kapat")
        self.b_kapat.clicked.connect(self.close)
        for x in (self.b_kucult, self.b_boyut, self.b_kapat):
            h.addWidget(x)
        self._tb_metin = {x: x.text() for x in (self.b_geri, self.b_ileri, self.b_kaydet)}
        return b

    def _tb(self, metin, ikon_ad, ip):
        b = QPushButton(" " + metin)
        b.setIcon(ik(ikon_ad, 18, T.tok("metin1")))
        b.setIconSize(QSize(18, 18))
        b.setToolTip(ip)
        b.setAccessibleName(ip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedHeight(40)
        b.setProperty("tur", "hayalet")
        b.setFocusPolicy(Qt.NoFocus)
        b.setMinimumWidth(b.sizeHint().width() + 6)
        b._ikon_ad = ikon_ad
        return b

    def _pb(self, ikon_ad, ip):
        b = QPushButton()
        b.setIcon(ik(ikon_ad, 18, T.tok("metin1")))
        b.setFixedSize(40, 40)
        b.setToolTip(ip)
        b.setAccessibleName(ip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.setProperty("tur", "hayalet")
        b._ikon_ad = ikon_ad
        return b

    def _tema_sinyali(self, *_):
        self.setStyleSheet(f"QWidget#EditPenceresi {{ background:{T.tok('zemin')}; }}")
        if hasattr(self, "b_panel"):
            self._ikonlari_boya()

    def _ikonlari_boya(self):
        for b in (self.b_geri, self.b_ileri, self.b_kaydet, self.b_kucult, self.b_kapat):
            b.setIcon(ik(b._ikon_ad, 18, T.tok("metin1")))
        self.b_bitir.setIcon(ik("chevron-right", 18, T.tok("vurgu_ustu")))
        self.b_menu.setIcon(ik("chevron-down", 18, T.tok("metin1")))
        self._boyut_dugmesi()
        self._panel_dugmesi()

    def _baslik_yaz(self):
        kirli = self.depo.kirli if self.depo.proje is not None else False
        self.ad_et.setText(f"{olay_adi(self.klasor)} · Oto edit" + (" ●" if kirli else ""))
        self.ad_et.setToolTip(f"{olay_adi(self.klasor)} · Oto edit" + ("\nKaydedilmemiş değişiklik var" if kirli else ""))

    def _kirli(self, k):
        self._baslik_yaz()

    def _geri_durum(self, *_):
        if self._kapaniyor:
            return
        y = self.depo.yigin
        self.b_geri.setEnabled(y.canUndo())
        self.b_ileri.setEnabled(y.canRedo())
        self.b_geri.setToolTip(y.geri_ipucu())
        self.b_ileri.setToolTip(y.yinele_ipucu())

    def _disa_menu(self):
        m = QMenu(self)
        m.addAction("Son halini dosya olarak gör", self.dosya_olarak_gor)
        m.addAction("Dışa aktar (kapak ve yükleme adımları)  Ctrl+E", self.bitir)
        m.addSeparator()
        m.addAction("Kısayollar (F1)", self.kisayol_listesi)
        m.exec(self.b_menu.mapToGlobal(self.b_menu.rect().bottomLeft()))

    # ------------------------------------------------------------ pencere durumu
    def show(self):
        if self._tam_istek and not self.isVisible():
            self.showFullScreen()
        else:
            super().show()

    def tam_degistir(self):
        if self.isFullScreen():
            self.kucuk_pencere()
        else:
            self.showFullScreen()
        self._boyut_dugmesi()

    def kucuk_pencere(self):
        ekran = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.showNormal()
        w, h = int(ekran.width() * 0.8), int(ekran.height() * 0.8)
        self.resize(max(800, w), max(560, h))
        self.move(ekran.center().x() - self.width() // 2, ekran.center().y() - self.height() // 2)
        self._boyut_dugmesi()

    def _boyut_dugmesi(self):
        tam = self.isFullScreen()
        self.b_boyut.setIcon(ik("minimize-2" if tam else "maximize-2", 18, T.tok("metin1")))
        self.b_boyut.setToolTip("Küçük pencere" if tam else "Tam ekran")
        self.grip.setVisible(not tam)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.WindowStateChange and self.isMinimized() and hasattr(self, "onizleme"):
            self.onizleme.duraklat()                    # küçülünce video durur

    def hideEvent(self, e):
        super().hideEvent(e)
        if hasattr(self, "onizleme"):
            self.onizleme.duraklat()

    def showEvent(self, e):
        super().showEvent(e)
        self._boyut_dugmesi()
        self._duzen()

    def esc(self):
        """Esc sırası: seçimi bırak -> Short tam ekranı -> açık ray paneli -> tam ekran penceresi. Uygulamayı ASLA kapatmaz."""
        if not hasattr(self, "onizleme"):
            return
        if self.cizelge.secim[0] or self.onizleme.short.secili[0] or self.onizleme.ham.secili:
            self._sec("", -1)
        elif self._sinema:
            self.sinema_degistir()
        elif self.sutun.kapat_cekmece():
            pass
        elif self.isFullScreen():
            self.kucuk_pencere()

    # ------------------------------------------------------------ duyarlı yerleşim
    def _sinif(self):
        w = self.width()
        return "L" if w >= 1500 else ("M" if w >= 1200 else "S")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grip.move(self.width() - 18, self.height() - 18)
        self.grip.raise_()
        self._duzen()
        self._kuyruk_yerlestir()

    def _duzen(self, zorla=False):
        if not hasattr(self, "sutun"):
            return
        w = self.width()
        dar = w < 1180
        for x, m in self._tb_metin.items():
            x.setText("" if (dar and x in (self.b_geri, self.b_ileri)) or (x is self.b_kaydet and w < 900) else m)
            x.setMinimumWidth(40 if not x.text() else x.sizeHint().width() + 6)
        self.sutun.genislik_ata(PANEL_EN[self._sinif()])
        # ray: pencere <1100 ise ray'da başla; kullanıcı elle değiştirdiyse onun seçimi korunur (eşik geçilince yeniden otomatik)
        dar_ray = w < RAY_ESIK
        if zorla or dar_ray != self._dar_ray_onceki:
            self._dar_ray_onceki = dar_ray
            self._ray_elle = None
            self.sutun.ray_ata(dar_ray)
        self.sutun.konum_guncelle()
        self._panel_dugmesi()
        self.cizelge.setMinimumHeight(120)
        QTimer.singleShot(0, self._bolme_uygula)

    def _cizelge_yuk(self):
        """Çizelgenin istenen yüksekliği: kullanıcı ayırıcıyı çektiyse o (kayıtlı), yoksa izlerin gerçek yüksekliği; kalan üst bölüme gider."""
        toplam = self.bolme.height()
        if toplam <= 0:
            return None
        k = _ayar().value("edit/cizelge_yuk")
        try:
            ist = int(k) if k not in (None, "") else (self.cizelge.dogal_yukseklik() if toplam >= 560 else min(self.cizelge.dogal_yukseklik(), max(160, int(toplam * 0.42))))   # çok alçak pencerede (<560) video alanı çizelgeyle ezilmez (izler kayar)
        except (TypeError, ValueError):
            ist = self.cizelge.dogal_yukseklik()
        if self.sutun.ray and self.sutun.acik:         # ray çekmecesi açıkken panel kullanılabilsin: çizelge en aza iner (kapanınca eski yüksekliği döner)
            return 120
        ust_min = self.ust_alan.minimumHeight() + self.bolme.handleWidth()
        return max(120, min(ist, toplam - ust_min))

    def eventFilter(self, o, e):
        if hasattr(self, "bolme") and o is self.bolme and e.type() == QEvent.Resize:
            QTimer.singleShot(0, self._bolme_uygula)      # ayırıcı yeni boyutta: çizelge istenen yüksekliğe oturur
        return False

    def _bolme_uygula(self):
        if not hasattr(self, "bolme") or self._sinema:
            return
        c = self._cizelge_yuk()
        if c is not None:
            self._bolme_kilit = True
            self.bolme.setSizes([self.bolme.height() - c - self.bolme.handleWidth(), c])
            self._bolme_kilit = False

    def _bolme_tasindi(self, *_):
        if getattr(self, "_bolme_kilit", False):
            return
        _ayar().setValue("edit/cizelge_yuk", int(self.bolme.sizes()[1]))

    def _panel_dugmesi(self):
        if not hasattr(self, "b_panel"):
            return
        ray = self.sutun.ray
        self.b_panel.setIcon(ik("panel-right", 18, T.tok("metin1")))
        dar = self.width() < 1180               # dar alanda yalnız simge (ipucu kalır)
        self.b_panel.setText("" if dar else (" Panel »" if not ray else " Panel «"))
        if dar:
            self.b_panel.setFixedWidth(40)
        else:
            self.b_panel.setMinimumWidth(0)
            self.b_panel.setMaximumWidth(16777215)
        self.b_panel.setToolTip("Özellik panelini daralt (Ctrl+\\)" if not ray else "Özellik panelini genişlet (Ctrl+\\)")
        self.b_panel.setAccessibleName("Özellik panelini daralt" if not ray else "Özellik panelini genişlet")

    def panel_daralt_ac(self):
        """Ctrl+\\ : paneli ikon rayına daralt / geri aç (kullanıcı seçimi pencere boyutundan önce gelir)."""
        if not hasattr(self, "sutun"):
            return
        self._ray_elle = not self.sutun.ray
        self.sutun.ray_ata(self._ray_elle)
        self._panel_dugmesi()

    def yerlesimi_sifirla(self):
        """Ctrl+0: ham boyutu, ayırıcıları ve panel durumunu varsayılana döndür."""
        if not hasattr(self, "onizleme"):
            return
        self.onizleme.ham_oran_ata(60)
        _ayar().remove("edit/cizelge_yuk")
        self._bolme_uygula()
        self._ray_elle = None
        self.sutun.ray_ata(self.width() < RAY_ESIK)
        self._panel_dugmesi()
        self.toast("Yerleşim sıfırlandı.")

    def sinema_degistir(self):
        """Short önizlemesini büyüt (F): şerit, çizelge, panel, ham alan gizlenir; yerel pencere yok (Wayland güvenli)."""
        if not hasattr(self, "onizleme"):
            return
        self._sinema = not self._sinema
        for w in (self.serit, self.cizelge):
            w.setVisible(not self._sinema)
        self.sutun.setVisible(not self._sinema)
        self.baslik.setVisible(not self._sinema)
        self.onizleme.sinema_ata(self._sinema)
        if self._sinema:
            self.sutun.kapat_cekmece()

    # ------------------------------------------------------------ seçim ve eylemler
    def _toast_yeri(self, ust, w, h):
        """Balon zaman çizelgesinin ÜSTÜNDE çıkar (izleri örtmez); çizelge gizliyse (sinema) altta."""
        try:
            if hasattr(self, "cizelge") and self.cizelge.isVisible():
                y = self.cizelge.mapTo(self, QPoint(0, 0)).y() - h - 8
                return QPoint((ust.width() - w) // 2, max(self.baslik.height() + 8, y))
        except RuntimeError:
            pass
        return None

    def toast(self, metin, eylem=None):
        self.toast_et.goster(metin, eylem=eylem)

    def _sec(self, tur, idx):
        """Tek seçim yolu: önizleme, çizelge ve panel hep buradan geçer."""
        if tur in ("kadraj", "kamera", "chat") or tur in ("altyazi", "yazi", "yorum", "klip", "kesilen", "bolum", "ses"):
            self.cizelge.secim = (tur, idx) if tur not in ("kamera", "chat") else ("", -1)
        else:
            self.cizelge.secim = ("", -1)
        self.cizelge.tuval.update()
        self.sutun.goster(tur or "proje", idx)
        if tur in ("altyazi", "yazi", "yorum", "kadraj", "kamera", "chat") or not tur:
            self.onizleme.sec_ata(tur, idx)
        yorum = tur == "yorum" and idx >= 0
        giris = self.depo.proje["yorumlar"]["ogeler"][idx].get("giris", {}).get("tur") if yorum and idx < len(self.depo.proje["yorumlar"]["ogeler"]) else None
        self.serit.yorum_secili(yorum, giris)
        self.sutun.yorum_secili(yorum, giris)

    def _sec_panelden(self, tur, idx):
        self.cizelge.sec(tur, idx)
        if tur in ("altyazi", "yorum", "yazi"):
            ar = self._oge_zamani(tur, idx)
            if ar is not None:
                self.onizleme.git(ar)
        self.onizleme.sec_ata(tur, idx)

    def _oge_zamani(self, tur, idx):
        p = self.depo.proje
        try:
            if tur == "altyazi":
                return p["altyazi"]["parcalar"][idx]["bas"]
            if tur == "yazi":
                return p["yazilar"][idx]["bas"]
            if tur == "yorum":
                return p["bolumler"]["son"]["bas"] + p["yorumlar"]["ogeler"][idx].get("gecikme", 0.0) + 0.4
        except (IndexError, KeyError):
            return None

    def _cizgi_ara(self, t):
        self.onizleme.git(t)

    def _oynama(self, a):
        self.cizelge.oynuyor = a
        if a:
            self.cizelge.serbest = False

    def _sonuc(self, r):
        msg, sec = r
        if msg:
            self.toast(msg)
        if sec:
            self.cizelge.sec(*sec)
            self.onizleme.sec_ata(*sec)
            if self.sutun.ray and sec[0]:
                self.sutun.sekme_ata("oge")
                self.sutun.cekmece_ac(True)               # öğe eklenince ray paneli açılır

    def _eylem(self, ad):
        t = self.onizleme.t()
        if ad == "bol":
            self.bol()
        elif ad == "sil":
            self.sil()
        elif ad == "cogalt":
            self.cogalt()
        elif ad == "altyazi_ekle":
            self._sonuc(self.islem.altyazi_ekle(t))
        elif ad == "yazi_ekle":
            self._sonuc(self.islem.yazi_ekle(t))
        elif ad == "yorum_ekle":
            self.yorum_ekle_ac()
        elif ad == "kanca_ekle":
            self._bolum_ekle("kanca")

    def _animasyon(self, giris, cikis):
        tur, idx = self.cizelge.secim
        if tur != "yorum" or idx < 0:
            self.toast("Önce bir yorum seç.")
            return

        def fn(p):
            o = p["yorumlar"]["ogeler"][idx]
            g = dict(giris)
            eski = o.get("giris", {})
            if g.get("tur") in ("ekran_disindan", "kayarak") and eski.get("yon"):
                g["yon"] = eski["yon"]
            o["giris"] = g
            o["cikis"] = dict(cikis)
            if cikis.get("tur") != "yok" and o.get("kalis") is None:
                o["kalis"] = 1.5
        if self.depo.uygula("Animasyonu değiştir", fn):
            self.serit.yorum_secili(True, giris.get("tur"))
            self.sutun.yorum_secili(True, giris.get("tur"))
            ar = self._oge_zamani("yorum", idx)       # kısa önizleme: yorumun girişinden oynat
            if ar is not None:
                self.onizleme.git(max(0.0, ar - 0.4))
                self.onizleme.oynat_duraklat()

    def _panel_istek(self, ad, idx):
        t = self.onizleme.t()
        if ad == "studyo":
            self._studyo()
        elif ad == "sifirla":
            if Onay.sor(self, "Oto edit'e sıfırla", "Yaptığın bütün değişiklikler oto edit'in ilk önerisine döner. Geri alabilirsin.", "Vazgeç", "Sıfırla"):
                self.depo.sifirla()
                self._sec("", -1)
        elif ad == "sil":
            tur = self.cizelge.secim[0]
            self._sonuc(self.islem.sil(tur, idx if idx >= 0 else self.cizelge.secim[1], t))
        elif ad == "sil_secili":
            self.sil()
        elif ad == "cogalt":
            self.cogalt()
        elif ad == "anahtar_ekle":
            self.onizleme.anahtar_ekle()
        elif ad == "ortala":
            self.onizleme.kadraji_ortala()
        elif ad == "altyazi_ekle":
            self._sonuc(self.islem.altyazi_ekle(t))
        elif ad == "yazi_ekle":
            self._sonuc(self.islem.yazi_ekle(t))
        elif ad == "yorum_ekle":
            self.yorum_ekle_ac()
        elif ad == "kanca_ekle":
            self._bolum_ekle("kanca")
        elif ad == "bolum_ekle":
            self._bolum_ekle(("kanca", "ana", "son")[max(0, min(2, idx))])
        elif ad == "ai":
            self._ai_istendi(("altyazi", "yazi", "yorum", "kanca", "kadraj")[max(0, min(4, idx))])
        elif ad == "kamera_ac":
            self.onizleme.kamera_ayarla(bool(idx))
        elif ad == "yerlesim":
            self.onizleme.yerlesim_ayarla(bool(idx & 1), bool(idx & 2))
        elif ad == "yuz_bul":
            self.onizleme.yuzu_bul()
        elif ad == "guvenli":
            self.onizleme.guvenli_alan_ata(bool(idx))

    # ------------------------------------------------------------ bölüm ekleme + yapay zekâ üretimi
    BOLUM_AD = {"kanca": "Kanca", "ana": "Ana akış", "son": "Son"}
    AI_AD = {"altyazi": "Altyazı", "yazi": "Yazı", "yorum": "Yorumlar", "kanca": "Kanca", "kadraj": "Oyun kadrajı"}

    def _bolum_ekle(self, ad):
        """Silinen kanca / ana akış / son bölümünü oynatma çizgisinden başlayarak geri ekler (tek geri alınabilir adım)."""
        from arayuz.edit import koprusu
        p = self.depo.proje
        if p is None:
            return
        if koprusu.bolum_var(p, ad):
            self.toast(f"{self.BOLUM_AD[ad]} zaten var. Çizelgede kenarlarını sürükleyerek düzenleyebilirsin.")
            self._sec("bolum", ("kanca", "ana", "son").index(ad))
            return
        t = self.onizleme.t()
        try:
            koprusu.bolum_ekle(ep.kopya(p), ad, t)
        except ValueError as e:
            self.toast(str(e))
            return
        self.depo.uygula(f"{self.BOLUM_AD[ad]} ekle", lambda q: koprusu.bolum_ekle(q, ad, t))
        self._sec("bolum", ("kanca", "ana", "son").index(ad))
        self.toast(f"{self.BOLUM_AD[ad]} eklendi. Geri almak için Ctrl+Z.")

    def _ai_istendi(self, tur):
        """✦ düğmesi: o öğeyi arka planda otomatik üretir (arayüz donmaz). Bitince tek geri alınabilir adım olarak projeye yazılır."""
        from arayuz.edit.ai_is import AiIs
        if self.depo.proje is None or tur in self._ai_isler:
            return
        self.onizleme.duraklat()
        self.serit.ai_calisiyor(tur, True)
        self.toast(f"{self.AI_AD[tur]} hazırlanıyor… Bu birkaç saniye sürebilir; bu sırada edit etmeye devam edebilirsin.")
        is_ = AiIs(tur, self.klasor, ep.kopya(self.depo.proje), self.onizleme.t())
        is_.bitti.connect(self._ai_bitti)
        # İş parçacığı ancak GERÇEKTEN bitince (finished) silinir; bitti sinyali run() dönmeden gelir — o an silmek Qt'yi
        # "Destroyed while thread is still running" ile çökertir (Windows CI 0xC0000409). Bitene dek _SAKLI_ISLER canlı tutar.
        _SAKLI_ISLER.append(is_)
        is_.finished.connect(lambda i=is_: (_SAKLI_ISLER.remove(i) if i in _SAKLI_ISLER else None, i.deleteLater()))
        self._ai_isler[tur] = is_
        is_.start(QThread.LowPriority)

    def _ai_bitti(self, tur, sonuc, hata):
        from arayuz.edit import koprusu
        self._ai_isler.pop(tur, None)          # silme finished'de (yukarı bak)
        if self._kapaniyor or not hasattr(self, "serit"):
            return
        self.serit.ai_calisiyor(tur, False)
        if hata:
            self.toast(hata)
            return
        t = self.onizleme.t()
        try:
            koprusu.ai_uygula(ep.kopya(self.depo.proje), tur, sonuc, t)
        except ValueError as e:
            self.toast(str(e))
            return
        if self.depo.uygula(f"{self.AI_AD[tur]} (otomatik)", lambda q: koprusu.ai_uygula(q, tur, sonuc, t)):
            self.toast(f"{self.AI_AD[tur]} otomatik eklendi. Beğenmezsen geri al (Ctrl+Z).")
        else:
            self.toast(f"{self.AI_AD[tur]} için yeni bir şey bulunamadı.")

    # ------------------------------------------------------------ yorum ekle (v5.3) — diyalog frontend-2'nin
    def yorum_ekle_ac(self):
        """`arayuz.edit.yorum_ekle.YorumEkleDiyalogu(proje, t, kapat_cb)` tembel içe aktarılır; sonuç projeye tek geri alınabilir adım olarak yazılır.
        Diyalog yoksa eski hızlı yol: oynatma çizgisine 'Yeni yorum' eklenir."""
        t = self.onizleme.t()
        if self.depo.proje is None:
            return
        self.onizleme.duraklat()
        try:
            from arayuz.edit.yorum_ekle import YorumEkleDiyalogu
        except Exception as ex:      # noqa
            log.info("yorum ekle diyaloğu yok, hızlı yol: %s", ex)
            self._sonuc(self.islem.yorum_ekle(t))
            return
        try:
            self._adim_kapat("_yorum_dlg")
            d = YorumEkleDiyalogu(ep.kopya(self.depo.proje), t, self._yorum_sonucu, parent=self)
            self._yorum_dlg = d
            (d.open if hasattr(d, "open") else d.show)()
        except Exception as ex:      # noqa
            log.warning("yorum ekle diyaloğu açılamadı: %s", ex)
            self.toast("Yorum ekleme penceresi açılamadı. Hızlı yorum eklendi.")
            self._sonuc(self.islem.yorum_ekle(t))

    def _yorum_sonucu(self, sonuc=None, *_):
        """Diyalog kapanırken çağrılır. None = vazgeçildi."""
        if not sonuc or not isinstance(sonuc, dict):
            return
        once = len(self.depo.proje["yorumlar"]["ogeler"])
        hata = []

        def fn(p):
            try:
                yorum_sonucunu_uygula(p, sonuc)
            except ValueError as ex:
                hata.append(str(ex))
        self.depo.uygula("Yorum ekle", fn)
        if hata:
            self.toast(hata[0])
        n = len(self.depo.proje["yorumlar"]["ogeler"])
        if n > once:
            self._sec("yorum", n - 1)
            ar = self._oge_zamani("yorum", n - 1)
            if ar is not None:
                self.onizleme.git(max(0.0, ar - 0.3))

    # ------------------------------------------------------------ kısayol yöntemleri
    def oynat_duraklat(self):
        if hasattr(self, "onizleme"):
            self.onizleme.oynat_duraklat()

    def duraklat(self):
        if hasattr(self, "onizleme"):
            self.onizleme.duraklat()

    def sar(self, sn):
        if hasattr(self, "onizleme"):
            self.onizleme.adim(sn)

    def ileri_hizli(self):
        if not hasattr(self, "onizleme"):
            return
        o = self.onizleme
        if not o.oynuyor():
            o.hiz_ata(1.0)
            o.oynat_duraklat()
            return
        o.hiz_ata({1.0: 2.0, 2.0: 4.0}.get(o._hiz, 4.0 if o._hiz >= 4 else 2.0))

    def adim(self, k):
        if not hasattr(self, "onizleme"):
            return
        fps = float(self.depo.proje["kaynak"]["fps"] or 30)
        self.onizleme.adim(k / fps if abs(k) == 1 else (1.0 if k > 0 else -1.0))

    def basa(self):
        self.onizleme.git_cikti(0.0)

    def sona(self):
        self.onizleme.git_cikti(self.onizleme.sure_out())

    def sessiz_degistir(self):
        self.onizleme.sessiz_degistir()

    def kamera_sec(self):
        """K: kamera (mavi) kutusunu seç."""
        if hasattr(self, "onizleme"):
            if not self.onizleme.kamera_acik():
                self.toast("Kamera kapalı. Şeritten Kamera anahtarını aç.")
                return
            self.onizleme.ham.sec("mavi")

    def sari_sec(self):
        """G: sarı Short kutusunu seç."""
        if hasattr(self, "onizleme"):
            self.onizleme.ham.sec("sari")

    def bol(self):
        self._sonuc(self.islem.bol(self.onizleme.t()))

    def sil(self):
        tur, idx = self.cizelge.secim
        if not tur or tur in ("bolum", "ses"):
            self.toast("Bir bölümü silmek yerine kenarlarından kısaltabilirsin." if tur == "bolum"
                       else "Silmek için önce çizelgede ya da önizlemede bir öğe seç.")
            return
        self._sonuc(self.islem.sil(tur, idx, self.onizleme.t()))

    def cogalt(self):
        tur, idx = self.cizelge.secim
        if tur:
            self._sonuc(self.islem.cogalt(tur, idx))
        else:
            self.toast("Çoğaltmak için önce bir altyazı, yazı ya da yorum seç.")

    def geri_al(self):
        if self.depo.yigin.canUndo():
            self.depo.yigin.undo()

    def yinele(self):
        if self.depo.yigin.canRedo():
            self.depo.yigin.redo()

    def kisayol_listesi(self):
        kisayollar.KisayolDiyalogu(self).exec()

    def kaydet(self):
        if self.depo.proje is None:
            return
        self.depo.kaydet()

    def _kaydedildi(self, hata):
        if hata:
            self.toast(f"Edit kaydedilemedi: {hata}")
            return
        self.toast("Kaydedildi.")

    # ------------------------------------------------------------ yorum stüdyosu
    def _studyo(self):
        try:
            from arayuz.yorum_studyo import StudyoPenceresi
        except Exception:        # noqa
            self.toast("Yorum Animasyon Stüdyosu açılamadı. Programı yeniden başlatmayı dene.")
            return
        try:
            self._adim_kapat("_studyo_pencere")
            w = self._olustur(StudyoPenceresi, parent=None)
            w.yorumlar_guncellendi.connect(self._studyo_yorumlar)
            self._studyo_pencere = w
            self._adim_ac(w, "Yorum Animasyon Stüdyosu")
        except Exception as e:      # noqa
            log.warning("stüdyo açılamadı: %s", e)
            self.toast("Stüdyo açılamadı. Edit'ini kaydet ve tekrar dene.")

    def _studyo_yorumlar(self, yorumlar):
        """Stüdyodan gelen yorumlar -> projeye, geri alınabilir tek adım."""
        if not isinstance(yorumlar, dict):
            return

        def fn(p):
            aktif = p["yorumlar"].get("aktif", True)
            p["yorumlar"] = {**yorumlar, "aktif": yorumlar.get("aktif", aktif)}
        self.depo.uygula("Stüdyodan yorumlar", fn)

    def _olustur(self, sinif, **ek):
        """Henüz kesinleşmemiş imzalara uyum: parametre adlarına göre doldurur."""
        t, no = tarih_no(self.klasor)
        deger = {"olay_klasoru": self.klasor, "klasor": self.klasor, "olay": self.klasor, "tarih": t, "no": no, "sira": no, "sira_no": no, "parent": self,
                 "ebeveyn": self, "proje": self.depo.proje, "video": str(self.depo.edit_klasoru / "son.mp4"), "video_yolu": str(self.depo.edit_klasoru / "son.mp4"),
                 "kapat_cb": None}
        deger.update(ek)
        try:
            ps = inspect.signature(sinif).parameters
        except (TypeError, ValueError):
            return sinif(self.klasor)
        kw, poz = {}, []
        for ad, pr in ps.items():
            if ad in deger:
                kw[ad] = deger[ad]
            elif pr.default is inspect.Parameter.empty and pr.kind in (pr.POSITIONAL_ONLY, pr.POSITIONAL_OR_KEYWORD):
                poz.append(ad)
        if poz:                                     # tanınmayan zorunlu parametre: (tarih, no, proje) / (klasor) sırası dene
            for deneme in ((t, no, self.depo.proje), (self.klasor, self.depo.proje), (self.klasor,)):
                try:
                    return sinif(*deneme)
                except TypeError:
                    continue
        return sinif(**kw)

    # ------------------------------------------------------------ render ve bitiş
    # ------------------------------------------------------------ render ve bitiş
    def dosya_olarak_gor(self):
        """`Son halini dosya olarak gör`: hızlı, düşük kalite render; bitince AYRI küçük pencerede açılır. Düzenleme kilitlenmez."""
        if self.depo.render_calisiyor():
            self.toast("Bir video zaten hazırlanıyor. Bitince tekrar dene.")
            return
        self._bitir_akisi = False
        self._render_goster("Önizleme dosyası hazırlanıyor…")
        self.depo.render_basla(True)

    onizleme_render = dosya_olarak_gor            # eski ad

    def bitir(self):
        if self.depo.proje is None:
            return
        if self.depo.render_calisiyor():
            self.toast("Bir video zaten hazırlanıyor. Bitince tekrar dene.")
            return
        if self.depo.kirli:
            self.depo.kaydet()
        self.onizleme.duraklat()
        self._bitir_akisi = True
        self._render_goster("Video hazırlanıyor…")
        self.depo.render_basla(False)

    def _render_goster(self, baslik):
        self.kuyruk.ayarla("film", baslik, ("Hazırlanıyor", "bilgi"), 0, "Düzenlemeye devam edebilirsin.", [("Vazgeç", self._render_iptal, "ikincil")])
        self._kuyruk_yerlestir()
        self.kuyruk.show()
        self.kuyruk.raise_()

    def _kuyruk_yerlestir(self):
        if not hasattr(self, "kuyruk") or not hasattr(self, "ana"):
            return
        oz = self.onizleme.geometry()                           # kart görüntü alanının üstünde ortalı kayar (sağ panelin sekmelerini örtmez)
        g = max(240, min(520, oz.width() - 16, self.ana.width() - 24))
        self.kuyruk.setFixedWidth(g)
        x = self.ust_alan.mapTo(self.ana, oz.topLeft()).x() + (oz.width() - g) // 2
        self.kuyruk.move(max(8, x), self.serit.geometry().bottom() + 8)

    def _render_iptal(self):
        self.depo.render_iptal()

    def _render_ilerledi(self, adim, yuzde):
        self.kuyruk.ayarla("film", ("Video hazırlanıyor… %" + str(yuzde)) if self._bitir_akisi else f"Önizleme dosyası hazırlanıyor… %{yuzde}",
                           ("Hazırlanıyor", "bilgi"), yuzde, "Düzenlemeye devam edebilirsin.", [("Vazgeç", self._render_iptal, "ikincil")])

    def _render_bitti(self, s, tur):
        self.kuyruk.hide()
        durum = s.get("durum")
        if durum == "iptal":
            self._bitir_akisi = False
            self.toast("Vazgeçildi.")
            return
        if durum != "tamam":
            self._bitir_akisi = False
            neden = "; ".join(s.get("hatalar") or []) or "bilinmeyen sorun"
            if tur == "onizleme":
                self.toast(f"Önizleme dosyası hazırlanamadı: {neden}", eylem=("Tekrar dene", self.dosya_olarak_gor))
            else:
                self.toast("Video hazırlanamadı: " + neden + ". Edit'ini kontrol edip tekrar dene.")
            return
        if tur == "onizleme":
            self._dosya_penceresi_ac(s["dosya"])
            return
        self.bitti.emit(str(s["dosya"]))
        if self._bitir_akisi:
            self._bitir_akisi = False
            self._adim_kapat("_disa")          # yeni render: eski Dışa aktar (eski video) kalmasın
            self._kapak_adimi()

    def _dosya_penceresi_ac(self, yol):
        """Ayrı küçük pencere; kapanınca ana pencere olduğu gibi kalır."""
        self._dosya_kapat()
        try:
            from arayuz.edit.dosya_onizleme import DosyaOnizleme
            w = DosyaOnizleme(yol)
        except Exception as ex:      # noqa
            log.warning("dosya önizleme penceresi açılamadı: %s", ex)
            self.toast(f"Önizleme dosyası hazırlanamadı: pencere açılamadı ({ex})", eylem=("Tekrar dene", self.dosya_olarak_gor))
            return
        self._dosya_pencere = w
        w.kapandi.connect(lambda: setattr(self, "_dosya_pencere", None))
        w.show()
        w.raise_()

    def _dosya_kapat(self):
        w = self._dosya_pencere
        self._dosya_pencere = None
        if w is not None:
            try:
                w.close()
            except RuntimeError:
                pass

    def _adim_ac(self, w, baslik):
        w.setWindowFlag(Qt.Window, True)
        w.setWindowTitle(baslik)
        w.resize(min(1000, int(self.width() * 0.85)), min(760, int(self.height() * 0.9)))
        w.show()
        w.raise_()
        return w

    def _adim_kapat(self, ad):
        w = getattr(self, ad, None)
        if w is not None:
            try:
                if hasattr(w, "kapat"):
                    w.kapat()
                if hasattr(w, "close"):
                    w.close()
                if hasattr(w, "deleteLater"):
                    w.deleteLater()
            except (RuntimeError, AttributeError):
                pass
        setattr(self, ad, None)

    def _kapak_adimi(self, donus=False):
        """Kapak adımı -> (kapak seçilince ya da kapaksız devam) Dışa aktar sihirbazı.
        donus=True: Dışa aktar'dan "Kapağı değiştir / Geri" ile gelindi; Dışa aktar (başlık, açıklama…) silinmez, yalnız gizlenir."""
        self._adim_kapat("_kapak")
        try:
            from arayuz.kapak.kapak_adimi import KapakAdimi
            self._kapak = self._olustur(KapakAdimi, parent=None)
        except Exception as e:  # noqa
            log.warning("kapak adımı açılamadı: %s", e)
            self.toast("Kapak adımı açılamadı; dışa aktarmaya geçiyorum.")
            self._disa_aktar()
            return
        k = self._kapak
        k.kapak_secildi.connect(lambda yol: self._disa_aktar(yol))
        k.kapaksiz_devam.connect(lambda: self._disa_aktar(None, kapaksiz=True))
        k.geri_istendi.connect(self._kapaktan_geri)
        self._adim_ac(k, "Kapak")

    def _kapaktan_geri(self):
        """Kapak'tan Geri / X: Dışa aktar'dan gelindiyse ona, yoksa Edit'e dönülür (akış sessizce bitmez)."""
        self._adim_kapat("_kapak")
        d = self._disa
        if d is not None:
            try:
                d.show()
                d.raise_()
                d.activateWindow()
                return
            except RuntimeError:
                self._disa = None
        self.raise_()
        self.activateWindow()
        self.toast("Kapak seçilmedi. Dışa aktarmak için Dışa aktar'a tekrar bas.")

    def _disa_aktar(self, kapak_yolu=None, kapaksiz=False):
        d = self._disa
        if d is not None:                          # Kapak değiştirildi: mevcut Dışa aktar'a dön, yazılanlar korunur
            try:
                if kapak_yolu:
                    d.kapak_ata(kapak_yolu)
                elif kapaksiz:
                    d.kapak_ata(None)
                self._adim_kapat("_kapak")
                d.show()
                d.raise_()
                d.activateWindow()
                return
            except RuntimeError:
                self._disa = None
        try:
            from arayuz.yukle.disa_aktar_adimi import DisaAktarSihirbazi
            self._disa = self._olustur(DisaAktarSihirbazi, parent=None, kapak_yolu=kapak_yolu)
        except Exception as e:  # noqa
            log.warning("dışa aktar açılamadı: %s", e)
            self.toast("Dışa aktarma açılamadı. Video edit/son.mp4 olarak hazır.")
            return
        d = self._disa
        self._adim_kapat("_kapak")
        d.geri_istendi.connect(self._disadan_geri)
        d.kapak_degistir_istendi.connect(lambda: self._kapak_adimi(donus=True))
        d.youtube_baglan_istendi.connect(self._youtube_baglan)
        self._adim_ac(d, "Dışa aktar")

    def _disadan_geri(self):
        """Dışa aktar'ın Geri düğmesi bir önceki adıma (Kapak) döner."""
        d = self._disa
        if d is not None:
            try:
                d.hide()
            except RuntimeError:
                self._disa = None
        self._kapak_adimi(donus=True)

    def _youtube_baglan(self):
        """Dışa aktar'daki [YouTube'u bağla]: ana pencerede YouTube sekmesini öne getirir (Google dosyası + hesap bağlama orada)."""
        ana = None
        for w in QApplication.topLevelWidgets():
            if callable(getattr(w, "gezin", None)) and w is not self and w.isWindow() and w.__class__.__name__ == "AnaPencere":
                ana = w
                break
        if ana is None:
            self.toast("YouTube'u bağlamak için ana pencerede YouTube sekmesini aç ve «YouTube'u bağla»ya bas.")
            return
        try:
            ana.showNormal() if ana.isMinimized() else ana.show()
            ana.gezin("youtube")
            ana.raise_()
            ana.activateWindow()
            if self._disa is not None:
                self._disa.lower()
            self.toast("YouTube sekmesinde hesabını bağla; sonra Dışa aktar'a dön.")
        except Exception as ex:      # noqa
            log.warning("youtube sekmesi açılamadı: %s", ex)
            self.toast("YouTube sekmesi açılamadı. Ana pencereden YouTube'u aç ve hesabını bağla.")


    def closeEvent(self, e):
        if self._kapaniyor:
            e.accept()
            return
        if hasattr(self, "depo") and self.depo.proje is not None and self.depo.kirli:
            d = _KapatSor(self)
            d.exec()
            if d.sonuc == "vazgec":
                e.ignore()
                return
            if d.sonuc == "kaydet" and not self.depo.kaydet():
                e.ignore()
                return
        self._kapaniyor = True
        self._temizle()
        e.accept()
        self.kapandi.emit()
        if self in _ACIK:
            _ACIK.remove(self)
        self.deleteLater()

    def _temizle(self):
        try:
            self._dosya_kapat()
            if hasattr(self, "onizleme"):
                self.onizleme.birak()
            for ad in ("_studyo_pencere", "_kapak", "_disa", "_yorum_dlg"):
                self._adim_kapat(ad)
            for is_ in list(self._ai_isler.values()):          # sürüyorsa sonucu yok say; iş kendi bitince silinir
                try:
                    is_.bitti.disconnect()
                except (RuntimeError, TypeError):
                    pass
            self._ai_isler.clear()
            self.depo.kapat()
        except Exception as ex:      # noqa
            log.warning("edit temizlik: %s", ex)
