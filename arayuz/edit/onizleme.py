"""Edit Konsolu önizleme alanı (v5.2): SOLDA ham 16:9 düzenleme yüzeyi, SAĞDA Short'un CANLI hali; altta tek oynatma satırı.
Tek oynatıcı (`CanliCekirdek`): Oynat ikisini birlikte sürer, render gerekmez.

Dışarıya eski `Onizleme` arayüzünü verir: t() (kaynak sn), git(ks), oynat_duraklat, duraklat, adim, hiz_ata, sessiz_degistir, oynuyor();
sinyaller: konum_degisti(kaynak sn), oynama_degisti, secildi(tur, idx), tam_istek, hata."""
from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QSplitter, QSplitterHandle, QVBoxLayout, QWidget)

from arayuz.edit.canli import CanliCekirdek
from arayuz.edit.edit_depo import ik, sure_yaz
from arayuz.edit.ham_yuzey import HamYuzey
from arayuz.edit.short_yuzey import ShortYuzey
from arayuz.ortak import tema as T
from arayuz.ortak.f5_adim import KisaEtiket
from olayani.medya import edit_proje as ep

log = logging.getLogger("olayani.arayuz.edit.onizleme")

HAM_ORAN_VARSAYILAN = 60          # %
HAM_ORAN_ARALIK = (35, 75)
_ayar = lambda: QSettings("OlayAni", "arayuz")      # noqa


class _Tutamac(QSplitterHandle):
    """Ham/önizleme ayırıcısı: 8 px görünür, tıklama alanı 24 px; çift tık varsayılan orana döner."""
    cift = Signal()

    def paintEvent(self, e):
        p = QPainter(self)
        sec = self.underMouse() or self.splitter().property("surukleniyor")
        if sec:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.tok("yuzey3")))
            p.drawRoundedRect(self.width() // 2 - 3, 8, 6, max(0, self.height() - 16), 3, 3)
        p.setPen(QColor(T.tok("vurgu") if sec else T.tok("ayrac")))
        p.drawLine(self.width() // 2, 0, self.width() // 2, self.height())

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()

    def mouseDoubleClickEvent(self, e):
        self.cift.emit()


class AyirSurukle(QSplitter):
    oran_degisti = Signal(int)
    cift_tik = Signal()

    def __init__(self, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.setHandleWidth(24)
        self.setChildrenCollapsible(False)
        self.setOpaqueResize(True)

    def createHandle(self):
        h = _Tutamac(self.orientation(), self)
        h.cift.connect(self.cift_tik)
        return h


class _Kart(QFrame):
    """Başlık etiketi + yüzey (kart çerçevesi yok; ayraçla ayrılır)."""

    def __init__(self, baslik, yuzey, ipucu=""):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.et = QLabel(baslik)
        self.et.setStyleSheet(f"{T.tip_qss('mikro')} color:{T.tok('metin3')}; background:transparent;")
        self.et.setToolTip(ipucu)
        self.baslik_satiri = QHBoxLayout()
        self.baslik_satiri.setContentsMargins(0, 0, 0, 0)
        self.baslik_satiri.setSpacing(12)
        self.baslik_satiri.addWidget(self.et)
        v.addLayout(self.baslik_satiri)
        v.addWidget(yuzey, 1)
        self.yuzey = yuzey


class Onizleme(QFrame):
    konum_degisti = Signal(float)          # kaynak sn
    oynama_degisti = Signal(bool)
    secildi = Signal(str, int)
    cift_tik = Signal()
    tam_istek = Signal()
    hata = Signal(str)
    ham_oran_degisti = Signal(int)

    def _tema_sinyali(self, *_):
        self._tema()

    def __init__(self, depo, parent=None):
        super().__init__(parent)
        self.depo = depo
        self.setObjectName("OnizlemeAlani")
        self.core = CanliCekirdek(depo, self)
        self.ham = HamYuzey(self.core, depo)
        self.short = ShortYuzey(self.core, depo)
        self._sinema = False
        self._xs_sekme = "ham"
        try:
            self._oran = int(_ayar().value("edit/ham_oran", HAM_ORAN_VARSAYILAN))
        except (TypeError, ValueError):
            self._oran = HAM_ORAN_VARSAYILAN
        self._oran = min(max(self._oran, HAM_ORAN_ARALIK[0]), HAM_ORAN_ARALIK[1])
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(8)
        # xs sekmeleri (800x600: ham/önizleme aynı anda biri)
        self.sekme_satiri = QWidget()
        sh = QHBoxLayout(self.sekme_satiri)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(8)
        self.b_sek_ham = self._sekme_dugme("Ham video", "ham")
        self.b_sek_short = self._sekme_dugme("Short önizlemesi", "short")
        sh.addWidget(self.b_sek_ham)
        sh.addWidget(self.b_sek_short)
        sh.addStretch(1)
        self.sekme_satiri.hide()
        self._sekme_boya()
        kok.addWidget(self.sekme_satiri)
        self.bolme = AyirSurukle()
        self.kart_ham = _Kart("Ham video", self.ham, "Sarı kutu: Short'ta görünecek yer. Mavi kutu: kamera.")
        self.kart_short = _Kart("Short önizlemesi", self.short)
        self.bolme.addWidget(self.kart_ham)
        self.bolme.addWidget(self.kart_short)
        self.bolme.splitterMoved.connect(self._bolme_tasindi)
        self.bolme.cift_tik.connect(lambda: self.ham_oran_ata(HAM_ORAN_VARSAYILAN))
        kok.addWidget(self.bolme, 1)
        # kılavuz yazısı (yalnız ilk açılışta): videonun ÜSTÜNE değil, kartın başlık satırına (tutamaçları örtmez)
        self.kilavuz = QFrame()
        self.kilavuz.setObjectName("EditKilavuz")
        kl = QHBoxLayout(self.kilavuz)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(8)
        self.kilavuz_et = KisaEtiket("Sarı kutu = Short'ta görünecek yer. Mavi kutu = kamera. İkisini de sürükleyebilirsin.")
        self.b_anladim = QPushButton("Anladım")
        self.b_anladim.setProperty("tur", "metin")
        self.b_anladim.setCursor(Qt.PointingHandCursor)
        self.b_anladim.setFixedHeight(24)
        self.b_anladim.clicked.connect(self._kilavuzu_kapat)
        kl.addWidget(self.kilavuz_et, 1)
        kl.addWidget(self.b_anladim)
        self.kart_ham.baslik_satiri.addWidget(self.kilavuz, 1)
        self._kilavuz_boya()
        if _ayar().value("edit/kilavuz_goruldu", False, type=bool):
            self.kilavuz.hide()
        # oynatma satırı
        alt = QHBoxLayout()
        alt.setContentsMargins(0, 0, 0, 0)
        alt.setSpacing(4)
        self.b_basa = self._ikon_dugme("skip-back", "Başa git (Home)")
        self.b_basa.clicked.connect(lambda: self.git_cikti(0.0))
        self.b_oynat = self._ikon_dugme("play", "Oynat / duraklat (Boşluk)")
        self.b_oynat.clicked.connect(self.oynat_duraklat)
        self.b_sona = self._ikon_dugme("skip-forward", "Sona git (End)")
        self.b_sona.clicked.connect(lambda: self.git_cikti(self.sure_out()))
        self.sure_et = QLabel("0:00 / 0:00")
        self.sure_et.setStyleSheet(f"{T.tip_qss('mono')} color:{T.tok('metin2')}; background:transparent;")
        self.sure_et.setMinimumWidth(QFontMetrics(T.tip("mono")).horizontalAdvance("99:59 / 99:59") + 4)
        self.hiz_et = QLabel("")
        self.hiz_et.setStyleSheet(f"{T.tip_qss('mikro')} color:{T.tok('vurgu_metin')}; background:transparent;")
        self.b_ses = self._ikon_dugme("volume-2", "Sesi aç / kapat (M)")
        self.b_ses.clicked.connect(self.sessiz_degistir)
        self.s_ses = QSlider(Qt.Horizontal)
        self.s_ses.setRange(0, 100)
        self.s_ses.setValue(60)
        self.s_ses.setFixedWidth(80)
        self.s_ses.setToolTip("Ses seviyesi")
        self.s_ses.setAccessibleName("Ses seviyesi")
        self.s_ses.valueChanged.connect(lambda v: self.core.hacim_ata(v / 100.0))
        self.ham_ikon_k = QLabel()
        self.ham_ikon_b = QLabel()
        self.s_ham = QSlider(Qt.Horizontal)
        self.s_ham.setRange(*HAM_ORAN_ARALIK)
        self.s_ham.setValue(self._oran)
        self.s_ham.setFixedWidth(110)
        self.s_ham.setToolTip("Ham boyut: ham videoyu küçültüp yer aç")
        self.s_ham.setAccessibleName("Ham boyut")
        self.s_ham.valueChanged.connect(lambda v: self.ham_oran_ata(v))
        self.b_sinema = self._ikon_dugme("maximize-2", "Short'u tam ekran yap (F, Esc ile çık)")
        self.b_sinema.clicked.connect(self.tam_istek.emit)
        for w in (self.b_basa, self.b_oynat, self.b_sona, self.sure_et, self.hiz_et):
            alt.addWidget(w)
        alt.addSpacing(8)
        alt.addWidget(self.b_ses)
        alt.addWidget(self.s_ses)
        alt.addStretch(1)
        self.ham_et = QLabel("Ham boyut")
        self.ham_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin3')}; background:transparent;")
        alt.addWidget(self.ham_et)
        alt.addWidget(self.ham_ikon_k)
        alt.addWidget(self.s_ham)
        alt.addWidget(self.ham_ikon_b)
        alt.addSpacing(4)
        alt.addWidget(self.b_sinema)
        self.alt_satir = QWidget()
        self.alt_satir.setFixedHeight(44)
        self.alt_satir.setLayout(alt)
        kok.addWidget(self.alt_satir)
        self.ek_alan = alt                     # pencere buraya [Panel »] ekler
        self._ikonlari_boya()
        # bağlantılar
        self.core.konum_degisti.connect(self._konum)
        self.core.oynama_degisti.connect(self._oynama)
        self.core.plan_degisti.connect(self._yaz_sure)
        self.core.hata.connect(self.hata)
        self.ham.secildi.connect(self.secildi)
        self.short.secildi.connect(self.secildi)
        self.ham.cift_tik.connect(self.cift_tik)
        T.temaDegisti.connect(self._tema_sinyali)
        self._yaz_sure()

    # ------------------------------------------------------------ küçük yardımcılar
    def _ikon_dugme(self, ad, ipucu):
        b = QPushButton()
        b.setIcon(ik(ad, 18, T.tok("metin1")))
        b.setIconSize(QSize(18, 18))
        b.setFixedSize(40, 40)
        b.setToolTip(ipucu)
        b.setAccessibleName(ipucu)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.setProperty("tur", "hayalet")
        b._ikon_ad = ad
        return b

    def _sekme_dugme(self, metin, anahtar):
        b = QPushButton(metin)
        b.setCheckable(True)
        b.setProperty("tur", "ikincil")
        b.setFixedHeight(36)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self._xs_sec(anahtar))
        return b

    def _sekme_boya(self):
        """Dar modda seçili sekme belli olsun: vurgu çerçeve + vurgu metni + yumuşak dolgu."""
        qss = (f"QPushButton:checked {{ background:{T.rgba('vurgu', .14)}; color:{T.tok('vurgu_metin')}; border:1px solid {T.tok('vurgu')}; }}"
               f"QPushButton:!checked {{ color:{T.tok('metin2')}; }}")
        for b in (self.b_sek_ham, self.b_sek_short):
            b.setStyleSheet(qss)

    def _ikonlari_boya(self):
        for b in (self.b_basa, self.b_oynat, self.b_sona, self.b_ses, self.b_sinema):
            b.setIcon(ik(getattr(b, "_ikon_ad", "play"), 18, T.tok("metin1")))
        self.ham_ikon_k.setPixmap(ik("minimize-2", 16, T.tok("metin2")).pixmap(16, 16))
        self.ham_ikon_b.setPixmap(ik("maximize-2", 16, T.tok("metin2")).pixmap(16, 16))
        self.s_ses.setStyleSheet(self._kaydirici_stili())
        self.s_ham.setStyleSheet(self._kaydirici_stili())

    @staticmethod
    def _kaydirici_stili():
        return (f"QSlider::groove:horizontal {{ height:4px; background:{T.tok('ayrac')}; border-radius:2px; }}"
                f"QSlider::sub-page:horizontal {{ background:{T.tok('vurgu')}; border-radius:2px; }}"
                f"QSlider::handle:horizontal {{ background:{T.tok('vurgu')}; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}")

    def _kilavuz_boya(self):
        self.kilavuz.setStyleSheet(f"QFrame#EditKilavuz {{ background:transparent; border:none; }}"
                                   f"QLabel {{ color:{T.tok('metin2')}; background:transparent; border:none; {T.tip_qss('kucuk')} }}"
                                   f"QPushButton {{ min-height:0; padding:0 8px; {T.tip_qss('kucuk')} }}")

    def _tema(self):
        self._ikonlari_boya()
        self._kilavuz_boya()
        self._sekme_boya()
        self.sure_et.setStyleSheet(f"{T.tip_qss('mono')} color:{T.tok('metin2')}; background:transparent;")
        for k in (self.kart_ham, self.kart_short):
            k.et.setStyleSheet(f"{T.tip_qss('mikro')} color:{T.tok('metin3')}; background:transparent;")
        self.oynama_ikonu(self.core.oynuyor)
        self.bolme.update()

    def _kilavuzu_kapat(self):
        _ayar().setValue("edit/kilavuz_goruldu", True)
        self.kilavuz.hide()

    # ------------------------------------------------------------ kaynak ve oynatma (çekirdeğe aktarılır)
    def kaynak_ata(self):
        self.core.kaynak_ata()
        self._yaz_sure()

    def t(self):
        return self.core.ks

    def oynuyor(self):
        return self.core.oynuyor

    def sure_out(self):
        return self.core.plan.sure if self.core.plan is not None else self.depo.sure

    def git(self, ks):
        self.core.git(ks)

    def git_cikti(self, t):
        self.core.git_cikti(t)

    def adim(self, sn):
        self.core.adim(sn)

    def oynat_duraklat(self):
        self.core.oynat_duraklat()

    def duraklat(self):
        self.core.duraklat()

    def hiz_ata(self, h):
        self.core.hiz_ata(h)
        self.hiz_et.setText(f"{h:g}x" if h != 1.0 else "")

    @property
    def _hiz(self):
        return self.core.hiz

    def sessiz_degistir(self):
        self.core.sessiz_degistir()
        self.b_ses._ikon_ad = "volume-off" if self.core.sessiz else "volume-2"
        self.b_ses.setIcon(ik(self.b_ses._ikon_ad, 18, T.tok("metin1")))

    def _konum(self, ks):
        self._yaz_sure()
        self.konum_degisti.emit(ks)

    def _oynama(self, a):
        self.oynama_ikonu(a)
        if not a:
            self.hiz_et.setText("")
        self.short.update()
        self.oynama_degisti.emit(a)

    def oynama_ikonu(self, a):
        self.b_oynat._ikon_ad = "pause" if a else "play"
        self.b_oynat.setIcon(ik(self.b_oynat._ikon_ad, 18, T.tok("metin1")))

    def _yaz_sure(self, *_):
        self.sure_et.setText(f"{sure_yaz(self.core.t_out)} / {sure_yaz(self.sure_out())}")

    # ------------------------------------------------------------ yerleşim
    def ham_oran_ata(self, oran, kaydet=True):
        oran = min(max(int(oran), HAM_ORAN_ARALIK[0]), HAM_ORAN_ARALIK[1])
        self._oran = oran
        if self.s_ham.value() != oran:
            self.s_ham.blockSignals(True)
            self.s_ham.setValue(oran)
            self.s_ham.blockSignals(False)
        if kaydet:
            _ayar().setValue("edit/ham_oran", oran)
        self._boluyu_uygula()
        self.ham_oran_degisti.emit(oran)

    def _boluyu_uygula(self):
        toplam = self.bolme.width() - self.bolme.handleWidth()
        if toplam > 100 and not self._sinema:
            ham = int(toplam * self._oran / 100)
            self.bolme.setSizes([ham, toplam - ham])

    def _bolme_tasindi(self, *_):
        toplam = max(1, sum(self.bolme.sizes()))
        oran = round(self.bolme.sizes()[0] * 100 / toplam)
        oran = min(max(oran, HAM_ORAN_ARALIK[0]), HAM_ORAN_ARALIK[1])
        if oran != self._oran:
            self.ham_oran_ata(oran)

    def _xs_sec(self, ad):
        self._xs_sekme = ad
        self._xs_uygula()

    def _xs_uygula(self):
        xs = self.width() < 760 and not self._sinema
        self.sekme_satiri.setVisible(xs)
        if xs:
            self.b_sek_ham.setChecked(self._xs_sekme == "ham")
            self.b_sek_short.setChecked(self._xs_sekme == "short")
            self.kart_ham.setVisible(self._xs_sekme == "ham")
            self.kart_short.setVisible(self._xs_sekme == "short")
            self.bolme.handle(1).setVisible(False)
        else:
            self.kart_ham.setVisible(not self._sinema)
            self.kart_short.setVisible(True)
            self.bolme.handle(1).setVisible(not self._sinema)
        self.ham_et.setVisible(not xs)
        self.s_ham.setVisible(not xs)
        self.ham_ikon_k.setVisible(not xs)
        self.ham_ikon_b.setVisible(not xs)

    def sinema_ata(self, a):
        """Short'u tam ekran büyüt: ham kart gizlenir (yerel pencere yok: Wayland güvenli)."""
        self._sinema = bool(a)
        self._xs_uygula()
        self.b_sinema._ikon_ad = "minimize-2" if a else "maximize-2"
        self.b_sinema.setIcon(ik(self.b_sinema._ikon_ad, 18, T.tok("metin1")))
        if not a:
            self._boluyu_uygula()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._xs_uygula()
        self._boluyu_uygula()

    def showEvent(self, e):
        super().showEvent(e)
        self._boluyu_uygula()

    # ------------------------------------------------------------ düzenleme işlemleri (şerit / panel çağırır)
    def kamera_acik(self):
        return self.depo.proje is not None and ep.kamera_aktif(self.depo.proje)

    def kamera_ayarla(self, ac):
        """Kamera düzenini aç / kapat. Kutu korunur (acik=False); ilk açılışta varsayılan kutu konur ve yüz aranır."""
        pr = self.depo.proje
        if pr is None:
            return
        W, H = pr["kaynak"]["genislik"], pr["kaynak"]["yukseklik"]
        var = bool((pr["kirpma"].get("ust_alt") or {}).get("kamera"))

        def fn(p):
            kr = p["kirpma"]
            ua = dict(kr.get("ust_alt") or {})
            if ac and not ua.get("kamera"):
                w = min(max(96, int(W * 0.22) // 2 * 2), int(W * 0.6) // 2 * 2)
                h_ = min(max(64, int(w * 9 / 16) // 2 * 2), int(H * 0.6) // 2 * 2)
                ua["kamera"] = {"x": float(int(W * 0.02) // 2 * 2), "y": float(int(H * 0.04) // 2 * 2), "w": float(w), "h": float(h_)}
            ua["acik"] = bool(ac)
            if ac:
                kr["mod"] = "ust_alt"
            else:
                kr["mod"] = "tek"
            kr["ust_alt"] = ua if ua.get("kamera") else None
        if not self.depo.uygula("Kamera düzenini aç" if ac else "Kamera düzenini kapat", fn):
            return
        if ac and not var:
            self.yuzu_bul(sessiz=True)

    def yerlesim_ayarla(self, kamera, chat):
        """Yerleşim işaretleri: oyun her zaman; kamera ve chat bağımsız. Tek geri alınabilir adım. Kamera ilk kez açılırsa yüz aranır."""
        from arayuz.edit import koprusu
        pr = self.depo.proje
        if pr is None:
            return
        var = bool((pr["kirpma"].get("ust_alt") or {}).get("kamera"))
        ad = ("Kamera" if kamera else "") + (" + " if kamera and chat else "") + ("Chat" if chat else "")
        if not self.depo.uygula("Yerleşim: oyun" + (" + " + ad if ad else " (yalnız)"), lambda p: (koprusu.yerlesim_ata(p, kamera, chat), koprusu.cakismayi_gider(p) if (kamera and chat) else None)):
            return
        if kamera and not var:
            self.yuzu_bul(sessiz=True)

    def kamera_oran_ata(self, oran):
        def fn(p):
            ua = p["kirpma"].get("ust_alt")
            if ua:
                ua["ust_oran"] = round(min(0.5, max(0.15, float(oran))), 4)
        self.depo.uygula("Kamera yüksekliği", fn, "kamera_yukseklik")

    def yuzu_bul(self, sessiz=False):
        self._yuz_sessiz = sessiz
        self.depo.yuz_iste(self._yuz_geldi)

    def _yuz_geldi(self, r):
        if not r:
            if not getattr(self, "_yuz_sessiz", False):
                self.hata.emit("Yüz bulunamadı. Kutuyu elle yerleştir.")
            return

        def fn(p):
            kr = p["kirpma"]
            ua = dict(kr.get("ust_alt") or {})
            ua["kamera"] = {a: float(r[a]) for a in "xywh"}
            ua["acik"] = True
            kr["mod"], kr["ust_alt"] = "ust_alt", ua
        self.depo.uygula("Yüz kutusunu yerleştir", fn)
        self.hata.emit("Kamera kutusu yüze yerleştirildi. İstersen sürükleyip ayarla.")

    def anahtar_ekle(self):
        t = self.core.ks

        def fn(p):
            kr = p["kirpma"]["kareler"]
            if any(abs(k["t"] - t) <= 0.05 for k in kr):
                return
            W, H = float(p["kaynak"]["genislik"]), float(p["kaynak"]["yukseklik"])
            x, y, w, h = ep.kirpma_kutusu(p, t, int(W), int(H))
            kr.append({"t": round(t, 3), "cx": (x + w / 2) / W, "cy": (y + h / 2) / H, "olcek": max(1.0, H / h)})
            kr.sort(key=lambda k: k["t"])
        self.depo.uygula("Anahtar kare ekle", fn)

    def kadraji_ortala(self):
        self.ham.kadraji_ortala()

    def guvenli_alan_ata(self, a):
        self.short.guvenli_alan = bool(a)
        self.short.update()

    def sec_ata(self, tur, idx):
        """Pencere/çizelge seçimi: Short'taki seçim çerçevesi ve ham kutu seçimini eşler."""
        self.short.sec_ata(tur if tur in ("altyazi", "yazi", "yorum") else "", idx if tur in ("altyazi", "yazi", "yorum") else -1)
        self.ham.secili = "mavi" if tur == "kamera" else ("chat" if tur == "chat" else ("sari" if tur == "kadraj" else None))
        self.ham.update()

    # ------------------------------------------------------------ yaşam döngüsü
    def birak(self):
        self.core.birak()
