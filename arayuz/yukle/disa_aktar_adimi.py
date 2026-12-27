"""Dışa aktar + YouTube'a yükle adımı (tasarım v4.4). Edit Konsolu'nun son adımında açılır.

    DisaAktarSihirbazi(olay_klasoru, video_yolu, kapak_yolu=None, oneri_baslik="", oneri_kanca="", parent=None)   # QWidget
        olay_klasoru : output/<tarih>/<no>_<yayinci>_... klasörü (yayıncı adı ve tarih buradan çıkar)
        video_yolu   : Edit Konsolu'nun render ettiği video.mp4 (KOPYALANIR, kaynak değişmez)
        kapak_yolu   : Kapak adımının seçtiği kapak.jpg (None olabilir; "Kapağı değiştir" → kapak_degistir_istendi, yoksa dosya seçici)
        oneri_baslik : başlık önerisi (boş olabilir) · oneri_kanca : kanca cümlesi (açıklama şablonundaki {kanca})
    Sinyaller:
        geri_istendi()                 [Geri]: Edit Konsolu'na dön (iş arkada sürebilir)
        kapak_degistir_istendi()       [Kapağı değiştir]: bağlanırsa Kapak adımı açılır; bağlı değilse form kendi dosya seçicisini açar
        kaydedildi(dict)               yayin_hazirla özeti ({ad, yol, video, kapak, ...}) — yayinlar/atilmaya_hazir/<ad>
        yuklendi(dict)                 yükleme bitti (kuyruk işi; video_id, video_url) — klasör atilanlar/'a taşındı
        youtube_baglan_istendi()       hesap bağlı değil ve kullanıcı [YouTube'u bağla]'ya bastı (ana pencerede YouTube sekmesi)
    Yöntemler: kapak_ata(yol) · kapat() (zamanlayıcıyı durdurur; yükleme arkada sürer) · uyari_var_mi() -> bool (bitmemiş iş sorusu için)
Gizlilik her zaman Gizli (kilitli). Hiçbir şey kendiliğinden yayımlanmaz."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler import IkonEtiketi
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.f5_adim import AdimBasligi
from arayuz.ortak.bilesenler2 import Dugme, HataPaneli, Onay, dugme_kilitle, etiket
from arayuz.ortak.v3_bilesenler import KuyrukSatiri, SinirKutusu
from arayuz.yukle.yukle_formu import YukleFormu, sinyal_bagli

YOKLA_MS = 1000


def _yayinci_ve_tarih(olay_klasoru) -> tuple[str, str]:
    p = Path(str(olay_klasoru or ""))
    parca = p.name.split("_")
    return (parca[1] if len(parca) >= 3 else ""), (p.parent.name if len(p.parent.name) == 10 and p.parent.name[4] == "-" else "")


def _hiz_metni(bps: float) -> str:
    return f"{bps / (1 << 20):.1f} MB/sn".replace(".", ",") if bps >= 1 << 20 else f"{max(0, bps) / 1024:.0f} KB/sn"


class _UyariSatiri(QFrame):
    """Tek satırlık kalıcı uyarı (düzende ama en çok iki satır): sorunlar birleşik, bağlama düğmesi satır içinde."""

    def __init__(self, mesajlar, baglan_sinyali=None):
        super().__init__()
        self.setObjectName("DisaUyari")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 8, 8, 8)
        h.setSpacing(10)
        h.addWidget(IkonEtiketi("key-round" if baglan_sinyali is not None else "info", 18, "uyari"), 0, Qt.AlignTop)
        self.yazi = QLabel(" ".join(mesajlar))
        self.yazi.setWordWrap(True)
        self.yazi.setMinimumWidth(40)
        self.yazi.setToolTip("\n".join(mesajlar))
        self.yazi.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin1')}; background:transparent; border:none;")
        h.addWidget(self.yazi, 1)
        self.b_bagla = None
        if baglan_sinyali is not None:
            self.b_bagla = dugme_kilitle(Dugme("YouTube'u bağla", "birincil", "youtube", 32))
            self.b_bagla.clicked.connect(baglan_sinyali)
            h.addWidget(self.b_bagla)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self._boya()
        tema_izle(self, self._boya)

    def _boya(self):
        self.setStyleSheet(f"QFrame#DisaUyari {{ background:{T.karisim('uyari', 'zemin', .12)}; border:1px solid {T.rgba('uyari', .35)}; border-radius:{T.R_GIRIS}px; }}")


class DisaAktarSihirbazi(QWidget):
    geri_istendi = Signal()
    kapak_degistir_istendi = Signal()
    kaydedildi = Signal(dict)
    yuklendi = Signal(dict)
    youtube_baglan_istendi = Signal()

    def __init__(self, olay_klasoru, video_yolu, kapak_yolu=None, oneri_baslik="", oneri_kanca="", parent=None):
        super().__init__(parent)
        self.olay_klasoru, self.video_yolu = str(olay_klasoru or ""), str(video_yolu or "")
        self._yayinci, self._tarih = _yayinci_ve_tarih(olay_klasoru)
        self._hazir: dict | None = None
        self._hazir_imza = None
        self._is: dict | None = None
        self._yuklendi: dict | None = None
        self._calisiyor = False             # kaydet/yükle arka iş sürüyor
        self._okuyor = False
        self._son_bayt = (0, time.monotonic())
        self._hesap = {"bagli": True, "taklit": False}
        self._kota_dolu_saat = None
        self._ag_yok = False
        self._gecerli = (False, "Önce başlık yaz.")
        self._kapali = False
        self._toast_et = None               # kendi balonu (ana pencerenin bildirimi yoksa)
        kok = QVBoxLayout(self)
        kok.setContentsMargins(24, 0, 24, 16)
        kok.setSpacing(16)
        # başlık: Edit -> Kapak -> Yükle
        self.baslik = AdimBasligi("Yükle", 2)
        self.adim_et = self.baslik.alt_yazi              # durum yazısı: Bilgiler / Kaydediliyor / Yükleniyor / Yüklendi
        self.adim_et.setText("Bilgiler")
        kok.addWidget(self.baslik)
        # uyarılar: tek satır (düzende); ilerleme / sonuç / hata: ALT KATMANDA (formu itmez)
        self.uyari_yer = QVBoxLayout()
        self.uyari_yer.setSpacing(8)
        kok.addLayout(self.uyari_yer)
        self.katman = QFrame(self)
        self.katman.setObjectName("DisaKatman")
        kk = QVBoxLayout(self.katman)
        kk.setContentsMargins(0, 0, 0, 0)
        kk.setSpacing(8)
        self.ilerleme_yer = QVBoxLayout()
        kk.addLayout(self.ilerleme_yer)
        self.sonuc = QFrame()
        self.sonuc.setObjectName("Sonuc")
        sh = QHBoxLayout(self.sonuc)
        sh.setContentsMargins(14, 10, 14, 10)
        sh.setSpacing(10)
        self.sonuc_et = QLabel("")
        self.sonuc_et.setWordWrap(True)
        sh.addWidget(self.sonuc_et, 1)
        self.b_yt_ac = dugme_kilitle(Dugme("YouTube'da aç", "ikincil", "external-link", 36))
        self.b_yt_ac.clicked.connect(self._yt_ac)
        self.b_klasor_ac = dugme_kilitle(Dugme("Klasörü aç", "ikincil", "folder-open", 36))
        self.b_klasor_ac.clicked.connect(self._klasor_ac)
        self.b_sonuc_kapat = dugme_kilitle(Dugme("Kapat", "hayalet", "x", 36))
        self.b_sonuc_kapat.clicked.connect(self.sonuc.hide)
        sh.addWidget(self.b_yt_ac)
        sh.addWidget(self.b_klasor_ac)
        sh.addWidget(self.b_sonuc_kapat)
        self.sonuc.hide()
        kk.addWidget(self.sonuc)
        self.katman.hide()
        self.katman.installEventFilter(self)
        self.sonuc.installEventFilter(self)
        # form
        self.form = YukleFormu(self.video_yolu, kapak_yolu, oneri_baslik, self._yayinci, oneri_kanca, self._tarih, olay_klasoru=self.olay_klasoru or None)
        self.form.kapak_degistir_istendi.connect(self._kapak_iste)
        self.form.gecerlilik_degisti.connect(self._gecerlilik)
        kok.addWidget(self.form, 1)
        # alt çubuk: üstte ayraç; solda Geri, ortada sabit "Gizli" notu, sağda tek birincil
        self.alt_cubuk = QFrame()
        self.alt_cubuk.setObjectName("YukleAlt")
        alt = QHBoxLayout(self.alt_cubuk)
        alt.setContentsMargins(0, 12, 0, 0)
        alt.setSpacing(8)
        self.b_geri = dugme_kilitle(Dugme("Geri", "metin", "chevron-left", 40))
        self.b_geri.clicked.connect(self.geri_istendi)
        self.b_kaydet = dugme_kilitle(Dugme("Kaydet", "ikincil", "save", 40))
        self.b_kaydet.clicked.connect(self.kaydet)
        self.b_yukle = dugme_kilitle(Dugme("Gizli olarak yükle", "birincil", "lock", 40))
        self.b_yukle.clicked.connect(self.yukle)
        alt.addWidget(self.b_geri)
        alt.addStretch(1)
        self.gizli_not = QWidget()
        gh = QHBoxLayout(self.gizli_not)
        gh.setContentsMargins(0, 0, 0, 0)
        gh.setSpacing(8)
        gh.addWidget(IkonEtiketi("lock", 16, "metin2"))
        self.gizli_not_yazi = QLabel("Gizli yüklenir. Yayımlamayı YouTube'dan sen yaparsın.")
        self.gizli_not_yazi.hide()           # geniş pencerede resizeEvent gösterir (dar açılışta asgari genişliği şişirmez)
        gh.addWidget(self.gizli_not_yazi)
        self.gizli_not.setToolTip("Gizli yüklenir. Yayımlamayı YouTube'dan sen yaparsın.")
        alt.addWidget(self.gizli_not)
        alt.addSpacing(8)
        alt.addWidget(self.b_kaydet)
        alt.addWidget(self.b_yukle)
        kok.addWidget(self.alt_cubuk)
        self._boya()
        self.setMinimumWidth(0)
        tema_izle(self, self._boya)
        self._t = QTimer(self)
        self._t.setInterval(YOKLA_MS)
        self._t.timeout.connect(self._yokla)
        self._gecerlilik(*self.form.gecerli())
        QTimer.singleShot(0, self._hesap_oku)

    def _boya(self):
        self.alt_cubuk.setStyleSheet(f"QFrame#YukleAlt {{ background:transparent; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        self.gizli_not_yazi.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")
        self.sonuc.setStyleSheet(f"QFrame#Sonuc {{ background:{T.karisim('canli', 'yuzey1', .16)}; border:1px solid {T.rgba('canli', .4)}; border-radius:{T.R_GIRIS}px; }}")
        self.sonuc_et.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent; border:none;")
        self.katman.setStyleSheet(f"QFrame#DisaKatman {{ background:{T.tok('zemin')}; border:none; border-radius:{T.R_GIRIS}px; }}")

    # ------------------------------------------------------------ alt katman (formu itmez)
    def eventFilter(self, o, e):
        if o in (self.katman, self.sonuc) and e.type() in (QEvent.LayoutRequest, QEvent.Show, QEvent.Hide, QEvent.ChildAdded, QEvent.ChildRemoved):
            QTimer.singleShot(0, self._katman_yerlestir)
        return super().eventFilter(o, e)

    def _katman_yerlestir(self):
        if self._kapali:
            return
        gorunur = self.sonuc.isVisible() or any(self.ilerleme_yer.itemAt(i).widget() is not None for i in range(self.ilerleme_yer.count()))
        if not gorunur:
            self.katman.hide()
            return
        g = max(200, self.width() - 48)
        self.katman.setFixedWidth(g)
        self.katman.setFixedHeight(max(1, self.katman.layout().sizeHint().height()))
        self.katman.move(24, max(0, self.alt_cubuk.y() - self.katman.height() - 8))
        self.katman.show()
        self.katman.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.gizli_not_yazi.setVisible(self.width() >= 980)          # dar pencerede yalnız kilit simgesi (ipucu kalır)
        self._katman_yerlestir()

    def closeEvent(self, e):
        """X ile kapatınca zamanlayıcı gizli pencerede dönmesin; yükleme sürüyorsa kullanıcı bilgilenir (yükleme arkada sürer)."""
        if not self._kapali and self._is is not None and self._calisiyor:
            if not Onay.sor(self, "Yükleme sürüyor", "Pencereyi kapatsan da yükleme arkada devam eder. İlerlemeyi YouTube sekmesinden izleyebilirsin.", "Açık kalsın", "Pencereyi kapat"):
                e.ignore()
                return
        self.kapat()
        e.accept()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and not self._kapali and not (self._hesap.get("bagli") or self._hesap.get("taklit")):
            QTimer.singleShot(0, self._hesap_oku)         # YouTube sekmesinde bağlayıp döndüyse uyarı kalksın

    def _kapak_iste(self):
        if sinyal_bagli(self, self.kapak_degistir_istendi):
            self.kapak_degistir_istendi.emit()
        else:
            self.form.kapak_dosya_sec()

    # ------------------------------------------------------------ dış API
    def kapak_ata(self, yol):
        self.form.kapak_ata(yol)

    def uyari_var_mi(self) -> bool:
        return self._calisiyor

    def kapat(self):
        self._kapali = True
        self._t.stop()
        self.form.kapat()

    # ------------------------------------------------------------ durum
    def _toast(self, tur, baslik, metin="", eylemler=None):
        """Ana pencerenin bildirimi varsa onu kullanır; yoksa (Edit Konsolu'ndan açılan AYRI Dışa aktar penceresi) kendi
        penceresinin altında balon gösterir. Eskiden bu pencerede bütün bilgiler sessizce kayboluyordu ("Kaydet bir şey yapmadı")."""
        pen = self.window()
        f = getattr(pen, "toast", None)
        if callable(f):
            for args in ((tur, baslik, metin, eylemler), (tur, baslik, metin)):
                try:
                    f(*args)
                    return
                except TypeError:
                    continue
        if self._toast_et is None or self._toast_et.parentWidget() is not pen:
            from arayuz.edit.edit_penceresi import _Toast
            self._toast_et = _Toast(pen)
            self._toast_et.yer = self._toast_yeri
        yazi = f"{baslik}\n{metin}" if metin else baslik
        self._toast_et.goster(yazi, sure=4000, eylem=(eylemler[0] if eylemler else None))

    def _toast_yeri(self, ust, w, h):
        """Balon formun altında, düğmelerin ve (açıksa) sonuç katmanının hemen ÜSTÜNDE çıkar; hiçbir düğmeyi ya da uyarıyı örtmez."""
        alt = self.katman.y() if self.katman.isVisible() else self.alt_cubuk.y()
        return QPoint(max(8, (ust.width() - w) // 2), max(self.baslik.height() + 8, alt - h - 8))

    def _temizle(self, l):
        while l.count():
            w = l.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _gecerlilik(self, ok, neden):
        self._gecerli = (ok, neden)
        self._dugmeleri_yaz()

    def _dugmeleri_yaz(self):
        mesgul = self._calisiyor
        yukle_acik = self._hesap.get("bagli") or self._hesap.get("taklit")
        ok, neden = self._gecerli
        self.b_kaydet.setEnabled(not mesgul)
        self.b_geri.setEnabled(True)
        sebep = ""
        if not ok:
            sebep = neden
        elif not yukle_acik:
            sebep = "Önce YouTube'a bağlan."
        elif self._kota_dolu_saat:
            sebep = f"Bugünkü YouTube kotası doldu (yenilenme: {self._kota_dolu_saat})."
        self.b_yukle.setEnabled(not mesgul and not sebep)
        self.b_yukle.setToolTip(sebep)
        if mesgul:
            self.b_yukle.setToolTip("")
        self.form.kilitle(mesgul)

    def _hesap_oku(self):
        def is_():
            d = Y.durum()
            try:
                k = Y.kota()
            except Exception:       # noqa
                k = {}
            return d, k

        def ok(r):
            if self._kapali:
                return
            d, k = r
            self._hesap = {"bagli": bool(d.get("bagli")), "taklit": bool(d.get("taklit"))}
            self._temizle(self.uyari_yer)
            mesajlar = []
            bagli_degil = not (self._hesap["bagli"] or self._hesap["taklit"])
            if bagli_degil:
                mesajlar.append("YouTube'a bağlı değilsin. Kaydet çalışır; yüklemek için önce hesabını bağla.")
            if self._hesap["taklit"] and not self._hesap["bagli"]:
                mesajlar.append("Deneme verisi: yükleme taklit edilir.")
            kalan = k.get("kalan")
            self._kota_dolu_saat = None
            if kalan is not None and kalan < 100:
                s = k.get("sifirlanma")
                try:
                    from datetime import datetime
                    saat = datetime.fromisoformat(str(s)).strftime("%H:%M")
                except Exception:       # noqa
                    saat = "yarın"
                self._kota_dolu_saat = saat
                mesajlar.append(f"Bugünkü YouTube kotası doldu (yenilenme: {saat}). Videoyu Kaydet ile hazır tutabilirsin.")
            if mesajlar:
                self.uyari_yer.addWidget(_UyariSatiri(mesajlar, self.youtube_baglan_istendi if bagli_degil else None))
            self._dugmeleri_yaz()
        D.arka(is_, ok=ok, hata=lambda e: None)

    # ------------------------------------------------------------ kaydet
    def _imza(self):
        return (repr(sorted(self.form.alanlar().items(), key=lambda x: x[0])), self.form.kapak_yolu)

    def _meta(self) -> dict:
        a = self.form.alanlar()
        return {**a, "yayinci": self._yayinci, "tarih": self._tarih or time.strftime("%Y-%m-%d")}

    def _hazirla_is(self, meta, kapak):
        return Y.yayin_hazirla(self.olay_klasoru, self.video_yolu, kapak, meta)

    def _mesgul(self, ac: bool, adim=None):
        self._calisiyor = ac
        if adim:
            self.adim_et.setText(adim.lstrip("0123456789 "))
        self._dugmeleri_yaz()

    def _ilerleme_goster(self, baslik, durum=("", "gri"), yuzde=None, alt="", eylemler=None):
        if self.ilerleme_yer.count() and isinstance(self.ilerleme_yer.itemAt(0).widget(), KuyrukSatiri):
            self.ilerleme_yer.itemAt(0).widget().ayarla("upload", baslik, durum, yuzde, alt, eylemler)
        else:
            self._temizle(self.ilerleme_yer)
            self.ilerleme_yer.addWidget(KuyrukSatiri("upload", baslik, durum, yuzde, alt, eylemler))

    def _ilerleme_gizle(self):
        self._temizle(self.ilerleme_yer)

    def kaydet(self):
        if self._calisiyor:
            return
        self.sonuc.hide()                    # eski "Kaydedildi" satırı hata/yeni sonuçla birlikte görünmesin
        if not Path(self.video_yolu).is_file():
            self._hata_goster("Video dosyası bulunamadı.", "Edit Konsolu'na dönüp videoyu yeniden hazırla.")
            return
        imza = self._imza()
        if self._hazir and imza == self._hazir_imza:      # değişiklik yok: kalıcı sonuç satırı + balon (görünür geri bildirim)
            yer = f"yayinlar/atilmaya_hazir/{self._hazir['ad']}"
            self.sonuc_et.setText(f"Kaydedildi ✓ — {yer} (son kayıttan beri değişiklik yok)")
            self.b_yt_ac.hide()
            self.b_klasor_ac.show()
            self.sonuc.show()
            return
        self.sonuc.hide()
        self._mesgul(True, "3  Kaydediliyor")
        self._ilerleme_goster("Video hazırlanıyor…", ("Kaydediliyor", "bilgi"))
        meta, kapak = self._meta(), self.form.kapak_yolu

        def ok(ozet):
            if self._kapali:
                return
            self._hazir, self._hazir_imza = ozet, imza
            self._ilerleme_gizle()
            self._mesgul(False, "3  Hazır")
            self.sonuc_et.setText(f"Hazır: yayinlar/atilmaya_hazir/{ozet['ad']} ✓")
            self.b_yt_ac.hide()
            self.b_klasor_ac.show()
            self.sonuc.show()
            self.kaydedildi.emit(ozet)

        def hata(e):
            self._mesgul(False, "2  Bilgiler")
            self._ilerleme_gizle()
            self._hata_goster("Video hazırlanamadı.", D.hata_metni(e), tekrar=self.kaydet, ayrinti=D.hata_ayrinti(e))
        D.arka(self._hazirla_is, meta, kapak, ok=ok, hata=hata)

    # ------------------------------------------------------------ yükle
    def yukle(self):
        if self._calisiyor:
            return
        ok_, neden = self._gecerli
        if not ok_:
            self.form.baslik_dokun()
            self._toast("uyari", neden)
            return
        if self._yuklendi and not Onay.sor(self, "Bu video zaten yüklendi", "Aynı videoyu YouTube'a bir kez daha yüklemek istiyor musun?", "Vazgeç", "Yine de yükle"):
            return
        if self._yuklendi:
            self._yuklendi, self._hazir = None, None
        self.sonuc.hide()
        self._mesgul(True, "3  Yükleniyor")
        self._ilerleme_goster("Video hazırlanıyor…", ("Hazırlanıyor", "bilgi"))
        meta, kapak, imza = self._meta(), self.form.kapak_yolu, self._imza()
        hazir = self._hazir if (self._hazir and imza == self._hazir_imza) else None

        def is_():
            ozet = hazir or self._hazirla_is(meta, kapak)
            ek = {k: meta[k] for k in ("kategori", "dil", "cocuklara_ozel", "oynatma_listesi") if meta.get(k) is not None}
            job = Y.yayin_kuyruga_ekle(ozet["ad"], **ek)
            alan = dict(baslik=meta["baslik"], aciklama=meta["aciklama"], etiketler=meta["etiketler"], **ek)
            if kapak:
                alan["kucuk_resim"] = str(Path(ozet["yol"]) / "kapak.jpg") if ozet.get("kapak") else str(kapak)
            Y.is_guncelle(job["id"], **alan)
            r = Y.yukle_baslat(job["id"])
            return ozet, job, r

        def ok(r):
            if self._kapali:
                return
            ozet, job, bas = r
            self._hazir, self._hazir_imza = ozet, imza
            if isinstance(bas, dict) and not bas.get("ok", True):
                self._mesgul(False, "2  Bilgiler")
                self._ilerleme_gizle()
                self._hata_goster("Yüklenemedi: " + (bas.get("neden") or "Bilinmeyen sorun."), "Videon hazır klasöründe duruyor; tekrar deneyebilirsin.", tekrar=self.yukle)
                return
            self._is = job
            self._son_bayt = (0, time.monotonic())
            self._t.start()
            self._yokla()

        def hata(e):
            self._mesgul(False, "2  Bilgiler")
            self._ilerleme_gizle()
            self._hata_goster("Yüklenemedi: " + D.hata_metni(e), "İnternetini kontrol edip tekrar dene.", tekrar=self.yukle, ayrinti=D.hata_ayrinti(e))
        D.arka(is_, ok=ok, hata=hata)

    def _yokla(self):
        if self._okuyor or self._is is None or self._kapali:
            return
        self._okuyor = True
        is_id = self._is["id"]

        def ok(i):
            self._okuyor = False
            if i is not None and not self._kapali:
                self._is_durumu(i)

        D.arka(Y.kuyruk_isi, is_id, ok=ok, hata=lambda e: setattr(self, "_okuyor", False))

    def _is_durumu(self, i: dict):
        d = i.get("durum")
        il = i.get("ilerleme") or {}
        yuzde = float(il.get("yuzde") or 0)
        eylem = [("Duraklat", self._duraklat), ("Vazgeç", self._vazgec)]
        if d == "yukleniyor":
            sn = time.monotonic() - self._son_bayt[1]
            bayt = int(il.get("bayt") or 0)
            hiz = (bayt - self._son_bayt[0]) / sn if sn > 0 and bayt >= self._son_bayt[0] else 0
            self._son_bayt = (bayt, time.monotonic())
            if yuzde >= 99.5:
                self._ilerleme_goster("YouTube işliyor…", ("İşleniyor", "bilgi"), None, "Bu sürede pencereyi kapatabilirsin.")
            else:
                self._ilerleme_goster(f"Yükleniyor… %{int(yuzde)}", ("Yükleniyor", "sari"), yuzde, _hiz_metni(hiz) if hiz > 0 else "", eylem)
        elif d == "tamam":
            self._t.stop()
            self._tamamlandi(i)
        elif d == "hata":
            self._t.stop()
            self._mesgul(False, "2  Bilgiler")
            self._ilerleme_gizle()
            self._hata_goster("Yüklenemedi: " + (i.get("hata") or "Bilinmeyen sorun."), "Tekrar dene; sürerse ayrıntıya bak.", tekrar=self._tekrar, ayrinti=str(i.get("hata") or ""))
        elif d in ("durdu", "kesildi"):
            self._t.stop()
            self._mesgul(False, "2  Bilgiler")
            self._ilerleme_goster("Yükleme durdu", ("Durdu", "uyari"), yuzde, "Kaldığı yerden sürdürebilirsin.", [("Devam et", self._devam)])
        elif d in ("taslak", "zamanli"):
            pass

    def _tekrar(self):
        if self._is is None:
            return self.yukle()
        self._mesgul(True, "3  Yükleniyor")
        D.arka(Y.yukle_baslat, self._is["id"], ok=lambda r: (self._t.start(), self._yokla()), hata=lambda e: self._hata_goster("Yüklenemedi: " + D.hata_metni(e)))

    def _devam(self):
        self._ilerleme_gizle()
        self._tekrar()

    def _duraklat(self):
        if self._is:
            D.arka(Y.yukle_durdur, self._is["id"], ok=lambda _: self._yokla(), hata=lambda e: None)

    def _vazgec(self):
        if not self._is:
            return
        i = self._is

        def is_():
            Y.yukle_durdur(i["id"])
            Y.iptal(i["id"])
        self._t.stop()
        self._is = None

        def bitti(_=None):
            self._mesgul(False, "2  Bilgiler")
            self._ilerleme_gizle()
            self._toast("bilgi", "Yükleme iptal edildi", "Videon hazır klasöründe duruyor.")
        D.arka(is_, ok=bitti, hata=bitti)

    def _tamamlandi(self, i):
        def is_():
            ad = (self._hazir or {}).get("ad")
            for x in Y.yayin_listele("atilan"):
                if x.get("ad") == ad or x.get("video_id") == i.get("video_id"):
                    return x
            return None

        def ok(atilan):
            self._yuklendi = {**i, "atilan": atilan}
            self._mesgul(False, "3  Yüklendi")
            self._ilerleme_gizle()
            ad = (atilan or self._hazir or {}).get("ad", "")
            self.sonuc_et.setText("Yüklendi (Gizli) ✓ — yayinlar/atilanlar/" + ad + " klasörüne taşındı.")
            self.b_yt_ac.setVisible(bool(i.get("video_url")))
            self.b_klasor_ac.show()
            self.sonuc.show()
            self.yuklendi.emit(self._yuklendi)
            self._toast("basari", "Yüklendi (Gizli) ✓", "Yayımlamayı YouTube'dan sen yaparsın.", [("YouTube'da aç", self._yt_ac)])
        D.arka(is_, ok=ok, hata=lambda e: ok(None))

    # ------------------------------------------------------------ yardımcılar
    def _hata_goster(self, baslik, metin="", tekrar=None, ayrinti=None):
        self.sonuc.hide()
        self._temizle(self.ilerleme_yer)
        eylem = [("Tekrar dene", tekrar)] if tekrar else None
        self.ilerleme_yer.addWidget(HataPaneli(baslik, metin, eylem, ayrinti))

    def _yt_ac(self):
        u = (self._yuklendi or {}).get("video_url")
        if u:
            QDesktopServices.openUrl(QUrl(u))

    def _klasor_ac(self):
        o = (self._yuklendi or {}).get("atilan") or self._hazir
        if o and o.get("yol"):
            D.dosya_ac(o["yol"])
