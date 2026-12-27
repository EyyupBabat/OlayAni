"""YouTube yükleme formu (tasarım v4.4): YouTube'un kendi yükleme ekranındaki alanlar tek sayfada. Gizlilik SABİT "Gizli" (kilitli).
YukleFormu(video_yolu, kapak_yolu=None, baslik="", yayinci="", kanca="", tarih="", is_=None, parent=None, olay_klasoru=None)
  alanlar() -> {baslik, aciklama, hashtagler[], etiketler[], kategori, dil, cocuklara_ozel, oynatma_listesi|None}
  kapak_yolu (str|None) · kapak_ata(yol) · kilitle(bool) · gecerli() -> (bool, neden)
  sinyaller: gecerlilik_degisti(bool, str) · kapak_degistir_istendi() (None ise form kendi dosya seçicisini açar: varsayılan)
is_ verilirse (kuyruk işi) alanlar o işten dolar; varsayılan açıklama ÇAĞRILMAZ."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMetaMethod, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QRadioButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import AkisDuzeni, Cip, Dugme, dugme_kilitle, etiket
from arayuz.ortak.bilesenler import IkonEtiketi
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.ikon import piksel

BASLIK_EN_COK = 100
ACIKLAMA_EN_COK = 5000
ETIKET_KARAKTER = 500
KATEGORILER = [("20", "Oyun"), ("24", "Eğlence"), ("23", "Komedi"), ("22", "İnsanlar ve bloglar"), ("17", "Spor"), ("1", "Film ve animasyon"),
               ("10", "Müzik"), ("25", "Haberler"), ("27", "Eğitim"), ("28", "Bilim ve teknoloji")]
DILLER = [("tr", "Türkçe"), ("en", "İngilizce"), ("de", "Almanca"), ("ar", "Arapça")]
STUDIO_NOTU = "Yorum ayarları ve son ekran YouTube Studio'dan yapılır."


def sinyal_bagli(nesne, sinyal) -> bool:
    """Sinyale en az bir alıcı bağlı mı? (PySide6'da receivers() SignalInstance kabul etmez; bu yol hata vermez.)"""
    try:
        return bool(nesne.isSignalConnected(QMetaMethod.fromSignal(sinyal)))
    except (TypeError, RuntimeError):
        return False


def alan_qss():
    """Giriş kutuları uygulamanın genel stilini kullanır (tema.qss); yalnız çok satırlı kutu iç boşluğu ve açılır listenin küçük farkları burada."""
    return (f"QPlainTextEdit {{ padding:8px 12px; min-height:0; }} QPlainTextEdit:focus {{ border:2px solid {T.tok('vurgu')}; padding:7px 11px; }}"
            f"QLineEdit:disabled, QPlainTextEdit:disabled {{ color:{T.tok('metin2')}; }}")


def _sayac(et: QLabel, n, en_cok, uyari_esik):
    renk = T.tok('hata') if n > en_cok else (T.tok('uyari') if n >= uyari_esik else T.tok('metin2'))
    et.setText(f"{n}/{en_cok}")
    et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{renk}; background:transparent;")


class YukleFormu(QWidget):
    gecerlilik_degisti = Signal(bool, str)
    kapak_degistir_istendi = Signal()

    def __init__(self, video_yolu="", kapak_yolu=None, baslik="", yayinci="", kanca="", tarih="", is_=None, parent=None, olay_klasoru=None):
        super().__init__(parent)
        self.video_yolu = str(video_yolu or "")
        self.kapak_yolu = str(kapak_yolu) if kapak_yolu else None
        self.is_ = is_
        self._yayinci, self._kanca, self._tarih, self._olay = yayinci, kanca, tarih, olay_klasoru
        self._etiketler: list[str] = list((is_ or {}).get("etiketler") or [])
        self._elle_aciklama = bool(is_)
        self._kapali = False
        self._liste_id = (is_ or {}).get("oynatma_listesi")
        self._son_gecerli = None
        self._dar = None
        ana = QVBoxLayout(self)
        ana.setContentsMargins(0, 0, 0, 0)
        self.kaydir = QScrollArea()
        self.kaydir.setWidgetResizable(True)
        self.kaydir.setFrameShape(QFrame.NoFrame)
        self.kaydir.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydir.setStyleSheet("QScrollArea { background:transparent; border:none; } QScrollArea > QWidget > QWidget { background:transparent; }")
        ana.addWidget(self.kaydir)
        ic = QWidget()
        ic.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.kaydir.setWidget(ic)
        self.g = QGridLayout(ic)
        self.g.setContentsMargins(0, 0, 8, 0)
        self.g.setHorizontalSpacing(24)
        self.g.setVerticalSpacing(12)
        self.setStyleSheet(alan_qss())
        self._kur_form()
        self._kur_onizleme()
        self._yerlestir(1000)
        self._bos_doldur(baslik, is_)
        self._sayaclari_yaz()
        self._tema_boya()
        tema_izle(self, self._tema_boya)
        QTimer.singleShot(0, self._yukle_ag)

    def _tema_boya(self):
        """Sabit renkli stiller + piksel ikonlar tema değişince yeniden kurulur."""
        for r in self._radyolar:
            r.setStyleSheet(f"QRadioButton {{ color:{T.tok('metin1')}; spacing:8px; }} QRadioButton:focus {{ color:{T.tok('vurgu_metin')}; }}")
        self._yan_stil()
        self._gizlilik_kutu.setStyleSheet(f"QFrame#GizlilikKilit {{ background:transparent; border:1px solid {T.tok('ayrac_guclu')}; border-radius:{T.R_GIRIS}px; }}")
        self._gizli_yazi.setStyleSheet(f"{T.tip_qss('govde_vurgu')} color:{T.tok('metin1')}; background:transparent; border:none;")
        self.kapak_et.setStyleSheet(f"background:{T.tok('yuzey2')}; border:1px solid {T.tok('ayrac')}; border-radius:{T.R_KART}px;")
        self.baslik_uyari.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('hata')}; background:transparent;")
        self.sorunlar.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('uyari')}; background:transparent;")
        self._sayaclari_yaz()
        self._kapak_yaz()

    def _yan_stil(self):
        kenar = "border-top" if self._dar else "border-left"
        self.onizleme.setStyleSheet(f"QFrame#YanSutun {{ background:transparent; border:none; {kenar}:1px solid {T.tok('ayrac')}; }}")

    # ------------------------------------------------------------ kurulum
    def _alan(self, ad, w, ipucu=None):
        k = QWidget()
        v = QVBoxLayout(k)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        v.addWidget(etiket(ad, "govde_k"))
        v.addWidget(w)
        return k

    def _kur_form(self):
        self.form = QWidget()
        v = QVBoxLayout(self.form)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        # başlık
        self.baslik = QLineEdit()
        self.baslik.setFixedHeight(40)
        self.baslik.setAccessibleName("Başlık")
        self.baslik.setPlaceholderText("Videonun başlığı")
        self.baslik.textChanged.connect(self._sayaclari_yaz)
        self.baslik_sayac = QLabel()
        satir = QWidget()
        sh = QHBoxLayout(satir)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(etiket("Başlık *", "govde_k"))
        sh.addStretch(1)
        sh.addWidget(self.baslik_sayac)
        v.addWidget(satir)
        v.addWidget(self.baslik)
        self.baslik_uyari = QLabel("Başlık gerekli")
        self.baslik_uyari.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('hata')}; background:transparent;")
        self.baslik_uyari.hide()
        v.addWidget(self.baslik_uyari)
        # açıklama
        self.aciklama = QPlainTextEdit()
        self.aciklama.setFixedHeight(8 * 22 + 24)
        self.aciklama.setAccessibleName("Açıklama")
        self.aciklama.textChanged.connect(self._aciklama_yazildi)
        self.aciklama_sayac = QLabel()
        satir = QWidget()
        sh = QHBoxLayout(satir)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(8)
        sh.addWidget(etiket("Açıklama", "govde_k"))
        sh.addStretch(1)
        self.b_sablon = dugme_kilitle(Dugme("Şablonu uygula", "hayalet", "wand-2", 36))
        self.b_sablon.clicked.connect(lambda: self._sablon_uygula(zorla=True))
        sh.addWidget(self.b_sablon)
        sh.addWidget(self.aciklama_sayac)
        v.addWidget(satir)
        v.addWidget(self.aciklama)
        self.sorunlar = QLabel("")
        self.sorunlar.setWordWrap(True)
        self.sorunlar.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('uyari')}; background:transparent;")
        self.sorunlar.hide()
        v.addWidget(self.sorunlar)
        # hashtag
        self.hashtag = QLineEdit()
        self.hashtag.setFixedHeight(40)
        self.hashtag.setAccessibleName("Hashtag'ler")
        self.hashtag.setPlaceholderText("#Yayıncı #kick #shorts")
        self.hashtag.editingFinished.connect(self._hashtag_duzelt)
        v.addWidget(self._alan("Hashtag", self.hashtag))
        v.addWidget(etiket("Yayıncı adı ve #kick sabittir; gerisi videonun konuşmasından ve chat'inden seçilir (10-15 adet). Açıklamanın sonuna eklenir.", "kucuk", T.tok('metin2'), kelime=True))
        # etiketler
        self.etiket_sayac = QLabel()
        satir = QWidget()
        sh = QHBoxLayout(satir)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addWidget(etiket("Etiketler", "govde_k"))
        sh.addStretch(1)
        sh.addWidget(self.etiket_sayac)
        v.addWidget(satir)
        self.cip_yer = QWidget()
        self.cip_lay = AkisDuzeni(self.cip_yer, 6, 6)
        self.cip_yer.hide()
        v.addWidget(self.cip_yer)
        self.etiket_giris = QLineEdit()
        self.etiket_giris.setFixedHeight(36)
        self.etiket_giris.setPlaceholderText("Etiket yaz, Enter'a bas")
        self.etiket_giris.setAccessibleName("Etiket ekle")
        self.etiket_giris.returnPressed.connect(self._etiket_ekle)
        v.addWidget(self.etiket_giris)
        # kategori / dil / liste
        self.kategori = QComboBox()
        for k, a in KATEGORILER:
            self.kategori.addItem(a, k)
        self.kategori.setAccessibleName("Kategori")
        self.dil = QComboBox()
        for k, a in DILLER:
            self.dil.addItem(a, k)
        self.dil.setAccessibleName("Dil")
        self.liste = QComboBox()
        self.liste.addItem("Listeye ekleme", None)
        self.liste.setAccessibleName("Oynatma listesi")
        self.liste_not = etiket("", "kucuk", T.tok('metin2'), kelime=True)
        self.alt = QWidget()
        self.alt_g = QGridLayout(self.alt)
        self.alt_g.setContentsMargins(0, 0, 0, 0)
        self.alt_g.setHorizontalSpacing(12)
        self.alt_g.setVerticalSpacing(10)
        self._alt_kutular = [self._alan("Oynatma listesi", self.liste), self._alan("Kategori", self.kategori), self._alan("Dil", self.dil)]
        v.addWidget(self.alt)
        v.addWidget(self.liste_not)
        # kitle
        self.r_hayir = QRadioButton("Hayır, bu video çocuklara özel değil")
        self.r_evet = QRadioButton("Evet, çocuklara özel")
        self.r_hayir.setChecked(not bool((self.is_ or {}).get("cocuklara_ozel")))
        self.r_evet.setChecked(bool((self.is_ or {}).get("cocuklara_ozel")))
        self._radyolar = (self.r_hayir, self.r_evet)         # stilleri _tema_boya verir (tema değişince yenilenir)
        kit = QWidget()
        kl = QVBoxLayout(kit)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(6)
        kl.addWidget(self.r_hayir)
        kl.addWidget(self.r_evet)
        self._kit = self._alan("Kitle", kit)
        # gizlilik (sabit)
        gz = QFrame()
        gz.setObjectName("GizlilikKilit")
        self._gizlilik_kutu = gz
        gz.setFixedHeight(44)
        gh = QHBoxLayout(gz)
        gh.setContentsMargins(12, 0, 12, 0)
        gh.setSpacing(8)
        gh.addWidget(IkonEtiketi("lock", 16, "metin1"))
        t = QLabel("Gizli")
        self._gizli_yazi = t
        gh.addWidget(t)
        gh.addStretch(1)
        gz.setToolTip("Yayımlamayı YouTube'dan sen yaparsın.")
        gz.setAccessibleName("Gizlilik: Gizli (değiştirilemez)")
        gz.setEnabled(False)
        self._gizli = self._alan("Gizlilik", gz)
        self._gizli_not = etiket("Yayımlamayı YouTube'dan sen yaparsın.", "kucuk", T.tok('metin2'), kelime=True)
        v.addWidget(etiket(STUDIO_NOTU, "kucuk", T.tok('metin2'), kelime=True))
        v.addStretch(1)

    def _kur_onizleme(self):
        self.onizleme = QFrame()
        self.onizleme.setObjectName("YanSutun")
        v = QVBoxLayout(self.onizleme)
        v.setContentsMargins(24, 0, 0, 0)
        v.setSpacing(12)
        for w in (self._gizli, self._gizli_not, self._kit):      # her zaman ilk ekranda görünsün
            v.addWidget(w)
        self.kapak_et = QLabel()
        self.kapak_et.setAlignment(Qt.AlignCenter)
        self.kapak_et.setFixedSize(144, 256)
        v.addWidget(self.kapak_et, 0, Qt.AlignHCenter)
        self.dosya_et = etiket("", "kucuk", T.tok('metin2'), kelime=True)
        self.dosya_et.setAlignment(Qt.AlignCenter)
        v.addWidget(self.dosya_et)
        self.b_kapak = dugme_kilitle(Dugme("Kapağı değiştir", "ikincil", "image", 36))
        self.b_kapak.clicked.connect(self._kapak_degistir)
        v.addWidget(self.b_kapak, 0, Qt.AlignHCenter)
        v.addStretch(1)
        self._kapak_yaz()

    def _yerlestir(self, w):
        dar = w < 820
        if dar == self._dar:
            return
        self._dar = dar
        for x in (self.form, self.onizleme):
            self.g.removeWidget(x)
        if dar:
            self.kapak_et.setFixedSize(90, 160)
            self.g.addWidget(self.form, 0, 0)               # Başlık / Açıklama en üstte; Gizlilik-Kapak altta
            self.g.addWidget(self.onizleme, 1, 0)
            self.g.setColumnMinimumWidth(1, 0)
            self.onizleme.layout().setContentsMargins(0, 12, 0, 0)
            self.g.setColumnStretch(0, 1)
            self.g.setColumnStretch(1, 0)
        else:
            self.kapak_et.setFixedSize(144, 256)
            self.onizleme.layout().setContentsMargins(24, 0, 0, 0)
            self.g.addWidget(self.form, 0, 0)
            self.g.addWidget(self.onizleme, 0, 1, Qt.AlignTop)
            self.g.setColumnStretch(0, 1)
            self.g.setColumnStretch(1, 0)
            self.g.setColumnMinimumWidth(1, 240)
        # alt satır: geniş = 3 sütun, dar = alt alta
        for k in self._alt_kutular:
            self.alt_g.removeWidget(k)
        for i, k in enumerate(self._alt_kutular):
            if w < 560:
                self.alt_g.addWidget(k, i, 0)
            else:
                self.alt_g.addWidget(k, 0, i)
        self._yan_stil()
        self._kapak_yaz()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._yerlestir(self.width())

    # ------------------------------------------------------------ doldurma
    def _bos_doldur(self, baslik, is_):
        if is_:
            self.baslik.setText(is_.get("baslik") or "")
            self.aciklama.setPlainText(is_.get("aciklama") or "")
            self._ayarla_combo(self.kategori, str(is_.get("kategori") or "20"))
            self._ayarla_combo(self.dil, str(is_.get("dil") or "tr"))
            self.hashtag.setText("")
        else:
            self.baslik.setText(baslik or "")
        self._etiketleri_yaz()
        yol = Path(self.video_yolu) if self.video_yolu else None
        if yol is not None:
            try:
                from arayuz.ortak.bilesenler2 import boyut_metni
                self.dosya_et.setText(f"Dosya: {yol.name} · {boyut_metni(yol.stat().st_size)}")
            except OSError:
                self.dosya_et.setText(f"Dosya: {yol.name}")

    @staticmethod
    def _ayarla_combo(c: QComboBox, veri):
        i = c.findData(veri)
        if i >= 0:
            c.setCurrentIndex(i)

    def _yukle_ag(self):
        """Şablon açıklama + oynatma listeleri (iş parçacığı); hata olursa form yine de çalışır."""
        if not self.is_:
            D.arka(Y.varsayilan_aciklama, self._yayinci, self._kanca, self._tarih, self._olay, ok=self._sablon_geldi, hata=lambda e: None)
        D.arka(Y.oynatma_listeleri, ok=self._listeler_geldi, hata=lambda e: self._liste_hata())

    def _sablon_geldi(self, r):
        if self._kapali or not isinstance(r, dict):
            return
        self._sablon = r
        if not self._elle_aciklama:
            self._sablon_uygula()

    def _sablon_uygula(self, zorla=False):
        r = getattr(self, "_sablon", None)
        if not r:
            if zorla:
                self.sorunlar.setText("Şablon henüz gelmedi; birkaç saniye sonra tekrar dene.")
                self.sorunlar.show()
            return
        self.aciklama.blockSignals(True)
        self.aciklama.setPlainText(r.get("aciklama") or "")
        self.aciklama.blockSignals(False)
        self._elle_aciklama = False
        self.hashtag.setText(" ".join(r.get("hashtagler") or []))
        if not self._etiketler and r.get("etiketler"):
            self._etiketler = list(r["etiketler"])
            self._etiketleri_yaz()
        self._sorunlari_yaz(r.get("sorunlar") or [])
        self._sayaclari_yaz()

    def _sorunlari_yaz(self, s):
        self.sorunlar.setText("\n".join("• " + str(x) for x in s))
        self.sorunlar.setVisible(bool(s))

    def _listeler_geldi(self, r):
        if self._kapali:
            return
        liste = list((r or {}).get("liste") or [])
        self.liste.blockSignals(True)
        self.liste.clear()
        self.liste.addItem("Listeye ekleme", None)
        for x in liste:
            self.liste.addItem(x.get("baslik") or "(adsız)", x.get("id"))
        self._ayarla_combo(self.liste, self._liste_id)
        self.liste.blockSignals(False)
        self.liste_not.setText("" if liste else "Oynatma listesi yok. Listeyi YouTube'dan oluştur; burada görünür.")
        self.liste_not.setVisible(not liste)

    def _liste_hata(self):
        if not self._kapali:
            self.liste_not.setText("Oynatma listeleri okunamadı (internet ya da bağlantı yok). Liste olmadan da yükleyebilirsin.")
            self.liste_not.show()

    # ------------------------------------------------------------ alan davranışı
    def _aciklama_yazildi(self):
        self._elle_aciklama = True
        self._sayaclari_yaz()

    def _sayaclari_yaz(self, *_):
        n = len(self.baslik.text())
        _sayac(self.baslik_sayac, n, BASLIK_EN_COK, 90)
        _sayac(self.aciklama_sayac, len(self.aciklama.toPlainText()), ACIKLAMA_EN_COK, 4500)
        toplam = sum(len(e) for e in self._etiketler) + max(0, len(self._etiketler) - 1)
        _sayac(self.etiket_sayac, toplam, ETIKET_KARAKTER, 450)
        bos = not self.baslik.text().strip()
        self.baslik_uyari.setVisible(bos and self.baslik.hasFocus() is False and self._dokundu)
        self._bildir()

    _dokundu = False

    def _hashtag_duzelt(self):
        t = [("#" + x.lstrip("#")) for x in self.hashtag.text().replace(",", " ").split() if x.lstrip("#")]
        t = list({x.lower(): x for x in reversed(t)}.values())[::-1]          # tekrarsız, sıra korunur
        if t and "#kick" not in [x.lower() for x in t]:
            t.insert(min(1, len(t)), "#kick")
        self.hashtag.setText(" ".join(t))

    def _etiketleri_yaz(self):
        while self.cip_lay.count():
            it = self.cip_lay.takeAt(0)
            if it.widget():
                it.widget().setParent(None)
                it.widget().deleteLater()
        for e in self._etiketler:
            c = Cip(e if len(e) <= 24 else e[:23] + "…", "notr", kapat=True)
            c.setToolTip(f"{e} — kaldırmak için tıkla")
            c.tiklandi.connect(lambda e=e: self._etiket_sil(e))
            self.cip_lay.addWidget(c)
        self.cip_lay.invalidate()
        self.cip_yer.setVisible(bool(self._etiketler))
        self._sayaclari_yaz()

    def _etiket_ekle(self):
        for t in [x.strip().lstrip("#") for x in self.etiket_giris.text().split(",")]:
            if t and t.lower() not in [x.lower() for x in self._etiketler]:
                toplam = sum(len(e) + 1 for e in self._etiketler) + len(t)
                if toplam <= ETIKET_KARAKTER:
                    self._etiketler.append(t)
        self.etiket_giris.clear()
        self._etiketleri_yaz()

    def _etiket_sil(self, e):
        if e in self._etiketler:
            self._etiketler.remove(e)
        self._etiketleri_yaz()

    # ------------------------------------------------------------ kapak
    def _kapak_yaz(self):
        w, h = self.kapak_et.width(), self.kapak_et.height()
        pm = QPixmap(self.kapak_yolu) if self.kapak_yolu and Path(self.kapak_yolu).is_file() else QPixmap()
        if pm.isNull():
            self.kapak_et.setPixmap(piksel("image-off", 32, T.tok('metin3')))
            self.b_kapak.metin_ata("Kapak ekle")
        else:
            self.kapak_et.setPixmap(pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            self.b_kapak.metin_ata("Kapağı değiştir")

    def kapak_ata(self, yol):
        self.kapak_yolu = str(yol) if yol else None
        self._kapak_yaz()

    def _kapak_degistir(self):
        if sinyal_bagli(self, self.kapak_degistir_istendi):
            self.kapak_degistir_istendi.emit()
            return
        self.kapak_dosya_sec()

    def kapak_dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Kapak resmini seç", str(Path.home()), "Resim (*.jpg *.jpeg *.png)")
        if yol:
            self.kapak_ata(yol)

    # ------------------------------------------------------------ dışa
    def alanlar(self) -> dict:
        self._hashtag_duzelt()
        tags = [x for x in self.hashtag.text().split() if x.startswith("#")]
        aciklama = self.aciklama.toPlainText().rstrip()
        eksik = [t for t in tags if t.lower() not in aciklama.lower()]
        if eksik:
            aciklama += ("\n\n" if aciklama else "") + " ".join(eksik)
        return {"baslik": self.baslik.text().strip(), "aciklama": aciklama, "hashtagler": tags, "etiketler": list(self._etiketler),
                "kategori": self.kategori.currentData(), "dil": self.dil.currentData(), "cocuklara_ozel": self.r_evet.isChecked(),
                "oynatma_listesi": self.liste.currentData()}

    def gecerli(self) -> tuple[bool, str]:
        n = len(self.baslik.text().strip())
        if not n:
            return False, "Önce başlık yaz."
        if len(self.baslik.text()) > BASLIK_EN_COK:
            return False, f"Başlık en fazla {BASLIK_EN_COK} karakter olmalı."
        if len(self.aciklama.toPlainText()) > ACIKLAMA_EN_COK:
            return False, f"Açıklama en fazla {ACIKLAMA_EN_COK} karakter olmalı."
        return True, ""

    def _bildir(self):
        g = self.gecerli()
        if g != self._son_gecerli:
            self._son_gecerli = g
            self.gecerlilik_degisti.emit(*g)

    def baslik_dokun(self):
        """[YouTube'a yükle]'ye basılıp başlık boşsa: alt çizgi uyarısı."""
        self._dokundu = True
        self.baslik_uyari.setVisible(not self.baslik.text().strip())
        self.baslik.setFocus()

    def kilitle(self, kilit: bool):
        for w in (self.baslik, self.aciklama, self.hashtag, self.etiket_giris, self.kategori, self.dil, self.liste, self.r_evet, self.r_hayir,
                  self.b_sablon, self.b_kapak):
            w.setEnabled(not kilit)

    def kapat(self):
        self._kapali = True
