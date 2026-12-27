"""YouTube ekranı (tasarım v4.5 + v3.3): kanal sayfası (banner, avatar, sekmeler, Shorts/video kartları, Analiz), video detayı, ikinci planda katlanır
Kuyruk · Kota · Güvence şeridi. Parametre: ac(olay=(tarih, no) | Olay, dosya="kesit"|"oto_edit"|<yol>).
Otomatik yükleme yalnız Ayarlar > YouTube'dan açılırsa çalışır; yüklemeler Gizli başlar. Ağ/disk işleri iş parçacığında; çizim yalnız veri değişince."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ekranlar.youtube_detay import VideoDetayi
from arayuz.ekranlar.youtube_duzenleyici import YuklemeDuzenleyici
from arayuz.ekranlar.youtube_kanal import KanalSayfasi
from arayuz.ekranlar.youtube_kuyruk import YuklemeKuyrugu, ZamanlaDiyalogu
from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import duz_bolum as _duz_bolum
from arayuz.ortak.bilesenler import Rozet, SayacKutusu
from arayuz.ortak.bilesenler2 import BosDurum, Dugme, HataPaneli, Iskelet, KisaEtiket, Onay, dugme_kilitle, etiket
from arayuz.ortak.ikon import piksel
from arayuz.ortak.kartlar import Sayfa
from arayuz.ortak.v3_bilesenler import HesapYokKarti, SahteVeriBandi, SinirKutusu

YOKLA_MS = 20_000
KUYRUK_MS = 2_000
GUVENCE = "Bütün yüklemeler Gizli başlar; herkese açmak her zaman sana kalır. Bu program YouTube'dan hiçbir şey silmez."


class _Kart(QFrame):
    def __init__(self, baslik="", sag: QWidget | None = None, ic=16):
        super().__init__()
        _duz_bolum(self)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(ic, 14, ic, ic)
        self.v.setSpacing(10)
        if baslik or sag:
            h = QHBoxLayout()
            h.setSpacing(8)
            self.baslik = etiket(baslik.upper(), "kucuk", T.YAZI2)
            h.addWidget(self.baslik)
            h.addStretch(1)
            if sag is not None:
                h.addWidget(sag)
            self.v.addLayout(h)


class _Guvence(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("Guvence")
        self.setMinimumHeight(28)
        self.setStyleSheet(f"QFrame#Guvence {{ background:{T.CANLI_SOLUK}; border:1px solid {T.rgba(T.CANLI, .3)}; border-radius:{T.R_GIRIS}px; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 4, 12, 4)
        h.setSpacing(8)
        ik = QLabel()
        ik.setPixmap(piksel("shield-check", 16, T.CANLI))
        ik.setFixedSize(16, 16)
        ik.setStyleSheet("background:transparent; border:none;")
        h.addWidget(ik, 0, Qt.AlignTop)
        t = QLabel(GUVENCE)
        t.setWordWrap(True)
        t.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.YAZI}; background:transparent; border:none;")
        t.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        h.addWidget(t, 1)


class _Serit(QFrame):
    """Sayfanın en altında katlanır ikinci plan şeridi: 'Kuyruk (2) · Kota 100/10.000 · Güvence ▾'. Varsayılan katlı; iş/hata varsa sarı nokta."""
    def __init__(self):
        super().__init__()
        _duz_bolum(self)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 4, 8, 4)
        v.setSpacing(0)
        self.b = QPushButton("Kuyruk (0) · Kota · Güvence ▾")
        self.b.setCheckable(True)
        self.b.setCursor(Qt.PointingHandCursor)
        self.b.setFixedHeight(40)
        self.b.setStyleSheet(f"QPushButton {{ border:none; background:transparent; color:{T.YAZI2}; font-weight:600; text-align:left; padding:0 8px; }}"
                             f"QPushButton:hover {{ color:{T.YAZI}; }} QPushButton:focus {{ color:{T.SARI}; }}")
        self.b.toggled.connect(self._ac)
        self.nokta = QLabel(self.b)
        self.nokta.setFixedSize(8, 8)
        self.nokta.setStyleSheet(f"background:{T.SARI}; border-radius:4px;")
        self.nokta.hide()
        v.addWidget(self.b)
        self.icerik = QWidget()
        self.icerik_l = QVBoxLayout(self.icerik)
        self.icerik_l.setContentsMargins(8, 8, 8, 12)
        self.icerik_l.setSpacing(16)
        self.icerik.hide()
        v.addWidget(self.icerik)
        self._metin = ""

    def _ac(self, a):
        self.icerik.setVisible(a)
        self.b.setText(self._metin + (" ▴" if a else " ▾"))

    def ata(self, metin, vurgu):
        self._metin = metin
        self.b.setText(metin + (" ▴" if self.b.isChecked() else " ▾"))
        self.nokta.setVisible(vurgu)
        self.nokta.move(self.b.width() - 24, 16)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.nokta.move(self.b.width() - 24, 16)

    def ac(self):
        self.b.setChecked(True)


class YouTubeEkrani(Sayfa):
    def __init__(self, depo=None, pencere=None):
        super().__init__(depo, pencere)
        self.setObjectName("YouTubeEkrani")
        self.veri: dict = {}
        self._yukleniyor = False
        self._kuyruk_okuyor = False
        self._baglaniyor = False
        self._istek = None                      # ac(olay=…) ile gelen yükleme isteği
        self._detayda = False
        self.kok.setSpacing(16)
        self._kur()
        self._t = QTimer(self); self._t.setInterval(YOKLA_MS); self._t.timeout.connect(self.yukle)
        self._tk = QTimer(self); self._tk.setInterval(KUYRUK_MS); self._tk.timeout.connect(self._kuyruk_yokla)
        self._bg = QTimer(self); self._bg.setInterval(1000); self._bg.timeout.connect(self._baglan_yokla)
        self.sinif_degisti.connect(lambda s: self._uyum())
        self._uyum_t = QTimer(self); self._uyum_t.setSingleShot(True); self._uyum_t.timeout.connect(self._uyum)
        Y.zamanlayicilari_baslat(self)

    # ------------------------------------------------------------ sayfa kancaları
    def baslik(self):
        return "YouTube"

    def yol(self):
        return ["YouTube", self.detay.video.get("baslik") or "Video"] if self._detayda else []

    def ac(self, olay=None, dosya=None, **kw):
        if olay is not None:
            self._istek = (olay, dosya)
        self.yukle()
        self._istek_isle()

    def gorundu(self):
        self._t.start()
        self._tk.start()
        self.yukle()
        self.kanal.analiz.gorunur_ata(self.kanal.sekmeler.i == 4 and not self._detayda)

    def gizlendi(self):
        self._t.stop()
        self._tk.stop()
        self._bg.stop()
        self.detay.birak()
        self.kanal.birak()

    # ------------------------------------------------------------ kurulum
    def _kur(self):
        self.sahte = SahteVeriBandi()
        self.sahte.hide()
        self.kok.addWidget(self.sahte)
        self.uyari_yer = QVBoxLayout()
        self.uyari_yer.setSpacing(8)
        self.kok.addLayout(self.uyari_yer)
        self.hesap_yer = QVBoxLayout()
        self.kok.addLayout(self.hesap_yer)
        # kanal sayfası + video detayı (biri görünür)
        self.kanal = KanalSayfasi()
        self.kanal.video_ac.connect(self._video_ac)
        self.kanal.kesit_sec.connect(self._kesit_sec)
        self.kanal.kanal_ac.connect(self._kanal_ac)
        self.kanal.baglantiyi_kes.connect(self._baglantiyi_kes)
        self.kanal.olaylara_git.connect(lambda: self.pencere is not None and self.pencere.gezin("olaylar"))
        self.kanal.kuyruk_ac.connect(self._kuyruk_ac)
        self.kanal.izin_ver.connect(self._baglan_baslat)
        self.detay = VideoDetayi()
        self.detay.geri.connect(self._kanala_don)
        self.detay.izin_ver.connect(self._baglan_baslat)
        self.detay.hide()
        self.kok.addWidget(self.kanal)
        self.kok.addWidget(self.detay)
        self.yuk_iskelet = Iskelet(None, 220)
        self.kok.addWidget(self.yuk_iskelet)
        self.hata_yer = QVBoxLayout()
        self.kok.addLayout(self.hata_yer)
        # ikinci plan şeridi: kuyruk · kota · güvence
        self.serit = _Serit()
        self.guvence = _Guvence()
        self.serit.icerik_l.addWidget(self.guvence)
        self.kuyruk_k = _Kart("Yükleme kuyruğu")
        self.kuyruk_not = etiket("Zamanlama yalnız bu programda tutulur. Saat gelince program açık olmalı.", "kucuk", T.YAZI2, kelime=True)
        self.oto_et = etiket("", "kucuk", T.YAZI2, kelime=True)
        self.kuyruk_k.v.addWidget(self.oto_et)
        self.kuyruk_k.v.addWidget(self.kuyruk_not)
        self.kuyruk = YuklemeKuyrugu()
        self.kuyruk.eylem.connect(self._kuyruk_eylem)
        self.kuyruk_k.v.addWidget(self.kuyruk)
        self.serit.icerik_l.addWidget(self.kuyruk_k)
        self.kota_k = _Kart("Kota")
        self.kota_cubuk = QFrame()
        self.kota_cubuk.setFixedHeight(8)
        self.kota_dolu = QFrame(self.kota_cubuk)
        self.kota_cubuk.setStyleSheet(f"background:{T.YUKSELTILMIS}; border-radius:4px;")
        self.kota_et = etiket("", "kucuk", T.YAZI2, kelime=True)
        self.kota_k.v.addWidget(self.kota_cubuk)
        self.kota_k.v.addWidget(self.kota_et)
        self.serit.icerik_l.addWidget(self.kota_k)
        self.sinir = None
        self.kok.addWidget(self.serit)
        self.kok.addStretch(1)
        self._serit_yaz([], {})
        self._uyum()

    def _uyum(self):
        w = self.icerik_genislik()
        self.kanal.uyum(w)
        self.detay._yerlestir(w)
        self.kuyruk.dar_ata(w < 960)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.icerik.setMinimumWidth(min(self.viewport().width(), T.ICERIK_EN_COK))
        self._uyum_t.start(0)

    # ------------------------------------------------------------ veri
    def yukle(self, yenile=False):
        if self._yukleniyor:
            return
        try:
            if self.window().isMinimized():
                return
        except RuntimeError:
            return
        self._yukleniyor = True
        if not self.veri:
            self.yuk_iskelet.show()
            self.kanal.hide()
        D.arka(Y.ekran_oku, yenile, ok=self._geldi, hata=self._hata)

    def _hata(self, e):
        self._yukleniyor = False
        self.yuk_iskelet.hide()
        if self.veri:
            return
        self._temizle(self.hata_yer)
        self.hata_yer.addWidget(HataPaneli("Kanal bilgisi alınamadı.", D.hata_metni(e), [("Tekrar dene", self.yukle)]))
        self.kanal.hide()

    @staticmethod
    def _temizle(l):
        while l.count():
            w = l.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _geldi(self, v):
        self._yukleniyor = False
        self.yuk_iskelet.hide()
        self._temizle(self.hata_yer)
        self.veri = v
        self._yaz()
        self._istek_isle()

    def _yaz(self):
        v = self.veri
        d = v.get("durum") or {}
        kanal = v.get("kanal") or {}
        bagli = bool(d.get("bagli"))
        taklit = bool(d.get("taklit") or kanal.get("taklit") or Y.taklit_mi() or (not bagli and kanal.get("ad") and not kanal.get("hata")))
        self.sahte.setVisible(taklit)
        self._temizle(self.uyari_yer)
        if d.get("durum") == "yeniden_baglan":
            self.uyari_yer.addWidget(self._uyari("YouTube bağlantının süresi doldu.", "Yeniden bağla", self._baglan_baslat))
        elif bagli and not d.get("taklit") and d.get("kalan_gun") is not None and d["kalan_gun"] <= 2:
            self.uyari_yer.addWidget(self._uyari(f"Bağlantın {max(1, round(d['kalan_gun']))} gün içinde sona erecek.", "Şimdi yenile", self._baglan_baslat))
        self._temizle(self.hesap_yer)
        if not bagli and not self._baglaniyor:
            self.hesap_yer.addWidget(self._hesap_yok(d))
        sorun = not kanal.get("ad") and (kanal.get("hata") or not kanal)
        self._temizle(self.hata_yer)
        if sorun:
            self.hata_yer.addWidget(HataPaneli("Kanal bilgisi alınamadı.", "İnternetini kontrol edip tekrar dene.", [("Tekrar dene", lambda: self.yukle(True))]))
        self.kanal.setVisible(not sorun and not self._detayda)
        if not sorun:
            self.kanal.ata(v, len(v.get("kuyruk") or []), ayrilabilir=bagli and not d.get("taklit"))
        if self._detayda:
            self.detay.perf_ata(v.get("perf"))
        self._kuyruk_yaz(v.get("kuyruk") or [])
        self._kota_yaz()
        self._sinir_yaz()
        self._yokla_ayari()
        self._uyum()

    def _serit_yaz(self, isler, kota):
        sinir = (kota or {}).get("sinir") or 10_000
        kul = (kota or {}).get("kullanilan") or 0
        hata = any(i.get("durum") in ("hata", "kesildi") for i in isler)
        aktif = any(i.get("durum") in ("yukleniyor", "zamanli") for i in isler)
        self.serit.ata(f"Kuyruk ({len(isler)}) · Kota {Y.sayi(kul)}/{Y.sayi(sinir)} · Güvence", hata or aktif)

    # ---- video detayı
    def _video_ac(self, v):
        self._detayda = True
        self.kanal.hide()
        self.detay.show()
        self.detay.ata(v, self.veri.get("perf"))
        self.kanal.analiz.gorunur_ata(False)
        self._uyum()
        if self.pencere is not None and hasattr(self.pencere, "yol_guncelle"):
            self.pencere.yol_guncelle()
        self.verticalScrollBar().setValue(0)

    def _kanala_don(self):
        self._detayda = False
        self.detay.birak()
        self.detay.hide()
        self.kanal.setVisible(bool(self.veri.get("kanal")))
        self.kanal.analiz.gorunur_ata(self.kanal.sekmeler.i == 4)
        self._uyum()

    def _kuyruk_ac(self):
        self.serit.ac()
        QTimer.singleShot(50, lambda: self.ensureWidgetVisible(self.serit, 0, 40))

    def _uyari(self, metin, dugme, cb):
        f = QFrame()
        f.setObjectName("Uyari")
        f.setStyleSheet(f"QFrame#Uyari {{ background:{T.UYARI_SOLUK}; border:1px solid {T.UYARI_CERCEVE}; border-left:3px solid {T.UYARI}; border-radius:{T.R_GIRIS}px; }}")
        h = QHBoxLayout(f)
        h.setContentsMargins(12, 8, 12, 8)
        t = QLabel(metin)
        t.setWordWrap(True)
        t.setStyleSheet(f"{T.tip_qss('govde')} color:{T.YAZI}; background:transparent; border:none;")
        h.addWidget(t, 1)
        b = Dugme(dugme, "ikincil", "refresh-cw", 36)
        b.clicked.connect(cb)
        h.addWidget(dugme_kilitle(b))
        return f

    # ---- hesap yok / bağlantı
    def _hesap_yok(self, d):
        k = QWidget()
        v = QVBoxLayout(k)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        kart = HesapYokKarti("YouTube hesabın bağlı değil",
                             "Videoları buradan yükleyebilmek ve kanal bilgilerini görmek için Google'dan indirdiğin anahtar dosyasını seç, sonra hesabını bağla.",
                             ("Google dosyasını seç", self._dosya_sec))
        v.addWidget(kart)
        self._adim = etiket("", "kucuk", T.YAZI2, kelime=True)
        if d.get("istemci_gizli_var"):
            self._adim.setText("Dosya kaydedildi ✓ Şimdi hesabını bağla.")
        v.addWidget(self._adim, 0, Qt.AlignHCenter)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        satir.addStretch(1)
        self.b_bagla = Dugme("YouTube'u bağla", "birincil" if d.get("istemci_gizli_var") else "ikincil", "youtube", 40)
        self.b_bagla.setEnabled(bool(d.get("istemci_gizli_var")))
        self.b_bagla.setToolTip("" if d.get("istemci_gizli_var") else "Önce Google dosyasını seç.")
        self.b_bagla.clicked.connect(self._baglan_baslat)
        yardim = Dugme("Nereden alırım?", "hayalet", "circle-help", 40)
        yardim.clicked.connect(self._yardim)
        for b in (self.b_bagla, yardim):
            satir.addWidget(dugme_kilitle(b))
        satir.addStretch(1)
        v.addLayout(satir)
        v.addWidget(SinirKutusu("Test modunda bağlantı 7 günde bir yenilenir.", katlanir=False))
        return k

    def _yardim(self):
        kok = Path(__file__).resolve().parents[2] / "docs" / "SENIN_YAPACAKLARIN.md"
        metin = ("1) Google Cloud'da bir proje aç ve 'YouTube Data API v3'ü etkinleştir.\n2) 'Kimlik bilgileri' bölümünden 'OAuth istemci kimliği' (Masaüstü uygulaması) oluştur.\n"
                 "3) JSON dosyasını indir ve buradaki 'Google dosyasını seç' ile göster.")
        if kok.is_file():
            if Onay.sor(self, "Google dosyasını nereden alırım?", metin, "Kapat", "Ayrıntılı notu aç"):
                D.dosya_ac(kok)
        else:
            Onay.sor(self, "Google dosyasını nereden alırım?", metin, "Kapat", "Tamam")

    def _dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Google anahtar dosyasını seç", str(Path.home()), "JSON dosyası (*.json)")
        if not yol:
            return

        def ok(r):
            if r.get("ok"):
                self._adim.setText("Dosya kaydedildi ✓ Şimdi hesabını bağla.")
                self.b_bagla.setEnabled(True)
                self.b_bagla.setToolTip("")
                self.b_bagla.setProperty("tur", "birincil"); self.b_bagla.style().unpolish(self.b_bagla); self.b_bagla.style().polish(self.b_bagla)
            else:
                self._adim.setText(r.get("neden") or "Bu dosya Google anahtar dosyasına benzemiyor. Doğru JSON dosyasını seçtiğinden emin ol.")
        D.arka(Y.istemci_dosyasi_kaydet, yol, ok=ok, hata=lambda e: self._adim.setText(D.hata_metni(e)))

    def _baglan_baslat(self):
        if self._baglaniyor:
            return

        def ok(basladi):
            if not basladi:
                self._toast("hata", "Bağlantı başlatılamadı", "Önce Google dosyasını seçmelisin.")
                return
            self._baglaniyor = True
            self._bag_bekle()
            self._bg.start()
        D.arka(Y.baglan_baslat, ok=ok, hata=lambda e: self._toast("hata", "Bağlantı başlatılamadı", D.hata_metni(e)))

    def _bag_bekle(self):
        self._temizle(self.hesap_yer)
        k = QFrame()
        k.setObjectName("Bekle")
        k.setStyleSheet(f"QFrame#Bekle {{ background:{T.BILGI_SOLUK}; border:1px solid {T.rgba(T.BILGI, .4)}; border-radius:{T.R_GIRIS}px; }}")
        h = QHBoxLayout(k)
        h.setContentsMargins(16, 12, 16, 12)
        t = QLabel("Tarayıcıda izin ver, sonra buraya dön…")
        t.setStyleSheet(f"{T.tip_qss('govde')} color:{T.YAZI}; background:transparent; border:none;")
        h.addWidget(t, 1)
        b = Dugme("Vazgeç", "ikincil", None, 36)
        b.clicked.connect(self._baglan_vazgec)
        h.addWidget(dugme_kilitle(b))
        self.hesap_yer.addWidget(k)

    def _baglan_vazgec(self):
        self._baglaniyor = False
        self._bg.stop()
        self.yukle()

    def _baglan_yokla(self):
        def ok(r):
            if not self._baglaniyor or r.get("calisiyor"):
                return
            self._baglaniyor = False
            self._bg.stop()
            if r.get("hata"):
                self._toast("hata", "YouTube bağlanamadı", f"{r['hata']} Tekrar dene; sürerse Google dosyasını yeniden seç.")
            else:
                self._toast("basari", "YouTube bağlandı", "Kanal bilgilerin birazdan görünecek.")
            self.veri = {}
            self.yukle()
        D.arka(Y.baglan_isi, ok=ok, hata=lambda e: None)

    def _baglantiyi_kes(self):
        if not Onay.sor(self, "Bağlantıyı kesmek istiyor musun?", "Bağlantı yalnız bu bilgisayardan kaldırılır. YouTube'daki videoların etkilenmez.", "Vazgeç", "Bağlantıyı kes", tehlikeli=True):
            return
        D.arka(Y.baglantiyi_kes, ok=lambda _: (self._toast("bilgi", "Bağlantı kesildi", "İstediğin zaman yeniden bağlayabilirsin."), self.yukle()),
               hata=lambda e: self._toast("hata", "Bağlantı kesilemedi", D.hata_metni(e)))

    def _kanal_ac(self):
        k = self.veri.get("kanal") or {}
        h = str(k.get("handle") or "").strip()
        if h:
            QDesktopServices.openUrl(QUrl(f"https://www.youtube.com/{h if h.startswith('@') else '@' + h}"))
        elif k.get("kanal_id"):
            QDesktopServices.openUrl(QUrl(f"https://www.youtube.com/channel/{k['kanal_id']}"))

    # ---- bölümler
    def _kuyruk_yaz(self, isler):
        kota = self.veri.get("kota") or {}
        dolu = (kota.get("kalan") if kota.get("kalan") is not None else 10_000) < 100
        self.kuyruk_k.baslik.setText(f"YÜKLEME KUYRUĞU ({len(isler)})")
        self.kuyruk.ata(isler, dolu, self._kota_saati(kota))
        self.oto_et.setText(Y.otomatik_ozeti(self.veri.get("otomatik")))
        self._serit_yaz(isler, kota)

    def _kota_saati(self, kota):
        s = kota.get("sifirlanma")
        try:
            return datetime.fromisoformat(str(s)).strftime("%H:%M")
        except Exception:       # noqa
            return ""

    def _kota_yaz(self):
        k = self.veri.get("kota") or {}
        sinir = k.get("sinir") or 10_000
        kul = k.get("kullanilan") or 0
        oran = min(1.0, kul / sinir)
        renk = T.UYARI if oran >= .8 else T.MARKA
        self.kota_dolu.setStyleSheet(f"background:{renk}; border-radius:4px;")
        self._kota_oran = oran
        self.kota_dolu.setGeometry(0, 0, max(6 if kul else 0, int(self.kota_cubuk.width() * oran)), 8)
        self.kota_et.setText(f"Bugün yaklaşık {Y.sayi(kul)} / {Y.sayi(sinir)} birim kullanıldı"
                             + (f" · sıfırlanma {self._kota_saati(k)}" if self._kota_saati(k) else ""))

    def _sinir_yaz(self):
        m = self.veri.get("sinirlar")
        if not m or self.sinir is not None:
            return
        self.sinir = SinirKutusu("Sınırlar", [m.get(k, "") for k in ("gizli_kilit", "kota", "token_7_gun", "analytics_gecikme", "otomatik_yok") if m.get(k)])
        self.serit.icerik_l.addWidget(self.sinir)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._kota_yaz)

    # ------------------------------------------------------------ kuyruk eylemleri
    def _kuyruk_yokla(self):
        if self._kuyruk_okuyor or not self.veri:
            return
        self._kuyruk_okuyor = True

        def ok(isler):
            self._kuyruk_okuyor = False
            self.veri["kuyruk"] = isler
            self._kuyruk_yaz(isler)
        D.arka(Y.kuyruk_liste, ok=ok, hata=lambda e: setattr(self, "_kuyruk_okuyor", False))

    def _yokla_ayari(self):
        self._tk.setInterval(KUYRUK_MS if any(i.get("durum") == "yukleniyor" for i in self.veri.get("kuyruk") or []) else 5000)

    def _toast(self, tur, baslik, metin="", eylemler=None):
        if self.pencere is not None and hasattr(self.pencere, "toast"):
            self.pencere.toast(tur, baslik, metin, eylemler)

    def _kuyruk_eylem(self, ne, i):
        id_ = i["id"]

        def bitti(_=None):
            self._kuyruk_yokla()

        def hata(e):
            self._toast("hata", "İşlem yapılamadı", D.hata_metni(e))
        if ne == "yukle":
            self._yukle_dene(i)
        elif ne == "simdi" or ne == "devam":
            self._yukle_dene(i, onay_gerekmez=ne == "devam")
        elif ne == "durdur":
            D.arka(Y.yukle_durdur, id_, ok=bitti, hata=hata)
        elif ne == "zamanla" or ne == "yeni_saat":
            dlg = ZamanlaDiyalogu(self)
            if dlg.exec() == dlg.DialogCode.Accepted:
                D.arka(Y.zamanla, id_, dlg.saat_iso(), ok=bitti, hata=hata)
        elif ne == "zamani_kaldir":
            D.arka(Y.zamani_kaldir, id_, ok=bitti, hata=hata)
        elif ne == "cikar":
            if Onay.sor(self, "Kuyruktan çıkarılsın mı?", "Video YouTube'dan silinmez; yalnız bu listeden kalkar.", "Vazgeç", "Kuyruktan çıkar", tehlikeli=True):
                D.arka(Y.iptal, id_, ok=bitti, hata=hata)
        elif ne == "duzenle":
            self._duzenle(i)
        elif ne == "ac" and i.get("video_url"):
            QDesktopServices.openUrl(QUrl(i["video_url"]))

    def _yukle_dene(self, i, onay_gerekmez=False):
        g = i.get("gizlilik") or "private"
        if g != "private" and not onay_gerekmez and not i.get("gizlilik_onay"):
            ad = "Herkese açık" if g == "public" else "Listelenmemiş"
            if not Onay.sor(self, "Bu video herkese açık olacak" if g == "public" else "Bu video listelenmemiş olacak",
                            f"Yükleme bittiğinde video YouTube'da {ad} olarak görünür. Emin misin?", "Gizli bırak", f"Evet, {ad} yükle"):
                D.arka(Y.gizlilik_ayarla, i["id"], "private", ok=lambda _: self._kuyruk_yokla(), hata=lambda e: None)
                return

        def ok(r):
            if isinstance(r, dict) and not r.get("ok", True):
                self._toast("hata", "Yükleme başlamadı", r.get("neden") or "Bilinmeyen sorun. Tekrar dene.")
            self._kuyruk_yokla()
        D.arka(Y.yukle_baslat, i["id"], ok=ok, hata=lambda e: self._toast("hata", "Yükleme başlamadı", D.hata_metni(e)))

    def _duzenle(self, i=None, video=None, olay_klasoru=None):
        dlg = YuklemeDuzenleyici(self, video=video or "", olay_klasoru=olay_klasoru, is_=i)
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.sonuc:
            self._toast("basari", dlg.sonuc["mesaj"], "")
            self._kuyruk_yokla()

    def _kesit_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Yüklenecek kesiti seç", str(Path.home()), "Video (*.mp4 *.mov *.mkv)")
        if yol:
            self._duzenle(video=yol)

    # ------------------------------------------------------------ olaydan gelen istek
    def _istek_isle(self):
        """Olay Detay'daki [YouTube'a hazırla]: olayın seçilen dosyasıyla düzenleyici açılır (hiçbir şey yüklenmez)."""
        if self._istek is None:
            return
        olay, dosya = self._istek
        self._istek = None
        try:
            if isinstance(olay, (tuple, list)):
                tarih, no = olay
                olay = next((o for o in D.sv.olaylari_getir(tarih) if o.no == int(no)), None)
            klasor = Path(olay.klasor_yolu) if olay is not None else None
        except Exception:       # noqa
            klasor = None
        if klasor is None:
            return
        yol = Path(str(dosya)) if dosya and Path(str(dosya)).suffix else klasor / ("oto_edit.mp4" if dosya == "oto_edit" else "kesit.mp4")
        if not yol.is_file():
            self._toast("hata", "Video dosyası bulunamadı", f"{yol.name} bu olayın klasöründe yok. Önce kesit inmeli ya da oto edit hazırlanmalı.")
            return
        QTimer.singleShot(150, lambda: self._duzenle(video=str(yol), olay_klasoru=str(klasor)))
