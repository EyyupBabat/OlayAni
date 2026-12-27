"""Kapak adımı (docs/tasarim.md v4.3): Edit Konsolu «Dışa aktar» sonrası ilk adım.

KapakAdimi(olay_klasoru, video_yolu, parent=None)
  sinyaller: kapak_secildi(str)  -> edit/kapak.jpg (1080x1920) hazır
             kapaksiz_devam()     -> kapak seçilmeden ilerle
             geri_istendi()       -> «Geri»
Üç yol: Dosyadan seç · Oto kapaklar · Videodan seç. Ağır işler (ffmpeg, görsel hazırlama) arka planda; arayüz donmaz."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import BosDurum, Iskelet, dugme_kilitle
from arayuz.ortak.bilesenler import IkonEtiketi
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.f5_adim import AdimBasligi, KisaEtiket, SekmeSeridi
from arayuz.ortak.ikon import ikon, piksel
from .kapak_videodan import VideodanSec
from .onizleme import KapakOnizleme, dosya_kapak_goruntusu, kutu_kapak_goruntusu

UZANTILAR = (".png", ".jpg", ".jpeg", ".webp")


class _S(QObject):
    adaylar = Signal(list)
    bitti = Signal(str)
    hata = Signal(str)


class _AdayIsi(QRunnable):
    def __init__(self, s, klasor):
        super().__init__()
        self.s, self.k = s, klasor

    def run(self):
        try:
            from olayani.medya import kapak
            self.s.adaylar.emit(kapak.oto_kapak_adaylari(self.k, 6) or [])
        except Exception:               # noqa
            self.s.adaylar.emit([])


class _UretIsi(QRunnable):
    """Seçimi edit/kapak.jpg (1080x1920) olarak yazar."""

    def __init__(self, s, tur, hedef, **kw):
        super().__init__()
        self.s, self.tur, self.hedef, self.kw = s, tur, Path(hedef), kw

    def run(self):
        try:
            self.hedef.parent.mkdir(parents=True, exist_ok=True)
            if self.tur == "video":
                from olayani.medya import kapak
                kapak.kutudan_kapak(self.kw["video"], self.kw["sn"], self.kw["kutu"], self.kw["arka"], self.kw.get("ilgili_sn"), str(self.hedef))
            elif self.tur == "aday":
                gec = self.hedef.with_name("kapak.gecici.jpg")
                shutil.copyfile(self.kw["yol"], gec)
                gec.replace(self.hedef)
            else:
                self._dosya()
            self.s.bitti.emit(str(self.hedef))
        except Exception as e:           # noqa
            self.s.hata.emit(str(e)[:200])

    def _dosya(self):
        from PIL import Image, ImageEnhance, ImageFilter
        im = Image.open(self.kw["yol"]).convert("RGB")
        gec = self.hedef.with_name("kapak.gecici.jpg")
        oran = im.width / im.height
        if abs(oran - 1080 / 1920) / (1080 / 1920) < 0.01:
            out = im.resize((1080, 1920), Image.LANCZOS)
        elif self.kw["mod"] == "oldugu_gibi":
            out = im
        else:
            kk = max(1080 / im.width, 1920 / im.height)
            b = im.resize((int(im.width * kk) + 1, int(im.height * kk) + 1), Image.BILINEAR)
            b = b.crop(((b.width - 1080) // 2, (b.height - 1920) // 2, (b.width - 1080) // 2 + 1080, (b.height - 1920) // 2 + 1920))
            b = ImageEnhance.Brightness(b.filter(ImageFilter.GaussianBlur(36))).enhance(0.85)
            ks = min(1080 / im.width, 1920 / im.height)
            on = im.resize((max(2, int(im.width * ks)), max(2, int(im.height * ks))), Image.LANCZOS)
            b.paste(on, ((1080 - on.width) // 2, (1920 - on.height) // 2))
            out = b
        out.save(gec, "JPEG", quality=94)
        gec.replace(self.hedef)


class _SekmeCubugu(SekmeSeridi):
    """Üç yol sekmesi; ortak alt çizgili sekme şeridi (Edit sağ panelindeki dil)."""


class _AdayKarti(QFrame):
    tiklandi = Signal(int)

    def __init__(self, i, yol, etiket, parent=None):
        super().__init__(parent)
        self.i = i
        self._sec = False
        self.setObjectName("Aday")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 8)
        v.setSpacing(6)
        im = QLabel()
        pm = QPixmap(yol).scaledToHeight(188, Qt.SmoothTransformation)
        im.setPixmap(pm)
        im.setFixedSize(pm.size() if not pm.isNull() else pm.size())
        v.addWidget(im, 0, Qt.AlignHCenter)
        r = QLabel(etiket)
        r.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")
        r.setAlignment(Qt.AlignCenter)
        v.addWidget(r)
        self.sec(False)
        tema_izle(self, lambda: self.sec(self._sec))
        self.setAccessibleName("Oto kapak: " + etiket)

    def sec(self, v):
        self._sec = bool(v)
        kenar = f"2px solid {T.tok('vurgu')}" if v else f"1px solid {T.tok('ayrac')}"
        self.setStyleSheet(f"QFrame#Aday {{ background:transparent; border:{kenar}; border-radius:{T.R_GIRIS}px; }}"
                           f"QFrame#Aday:hover {{ background:{T.tok('yuzey2')}; }}"
                           f"QFrame#Aday:focus {{ border:2px solid {T.tok('odak')}; }}")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.tiklandi.emit(self.i)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.tiklandi.emit(self.i)
        else:
            super().keyPressEvent(e)


class _Birak(QFrame):
    dosya_birakildi = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("Birak")
        self._stil(False)
        v = QVBoxLayout(self)
        v.setAlignment(Qt.AlignCenter)
        v.setSpacing(8)
        i = IkonEtiketi("upload", 32, "metin2")
        v.addWidget(i, 0, Qt.AlignHCenter)
        t = QLabel("Görseli buraya bırak")
        t.setStyleSheet(f"{T.tip_qss('govde_k')} color:{T.tok('metin2')};")
        t.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        self.setMinimumHeight(150)
        self._ustte = False
        tema_izle(self, lambda: self._stil(self._ustte))

    def _stil(self, ustte):
        self._ustte = ustte
        self.setStyleSheet(f"QFrame#Birak {{ background:{T.rgba('vurgu', .14) if ustte else 'transparent'}; "
                           f"border:2px dashed {T.tok('vurgu') if ustte else T.tok('ayrac_guclu')}; border-radius:{T.R_KART}px; }}")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(UZANTILAR) for u in e.mimeData().urls()):
            self._stil(True)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._stil(False)

    def dropEvent(self, e):
        self._stil(False)
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(UZANTILAR):
                self.dosya_birakildi.emit(u.toLocalFile())
                break


class KapakAdimi(QWidget):
    kapak_secildi = Signal(str)
    kapaksiz_devam = Signal()
    geri_istendi = Signal()

    def __init__(self, olay_klasoru, video_yolu=None, parent=None, adim_cubugu=True):
        super().__init__(parent)
        self.setObjectName("Zemin")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._k = Path(olay_klasoru)
        self._video = str(video_yolu) if video_yolu else ""
        self._hedef = self._k / "edit" / "kapak.jpg"
        self._s = _S()
        self._s.adaylar.connect(self._adaylar_geldi)
        self._s.bitti.connect(self._uretildi)
        self._s.hata.connect(self._uretim_hatasi)
        self._secim = None                  # ("aday", yol) | ("dosya", yol, mod) | ("video",)
        self._adaylar = []
        self._adaylar_istendi = False
        self._dosya_img: QImage | None = None
        self._uretiyor = False
        kok = QVBoxLayout(self)
        kok.setContentsMargins(24, 0, 24, 16)
        kok.setSpacing(16)
        self.baslik = AdimBasligi("Kapak seç", 1, noktalar=adim_cubugu)
        self.baslik.alt_yazi_ata("Videonun kapağı: dosyadan, otomatik ya da videodan.")
        self.adim_et = self.baslik.noktalar
        kok.addWidget(self.baslik)
        govde = QHBoxLayout()
        govde.setSpacing(24)
        kok.addLayout(govde, 1)
        sol = QVBoxLayout()
        sol.setSpacing(8)
        self.sekmeler = _SekmeCubugu(["Dosyadan", "Otomatik", "Videodan"])
        self.sekmeler.secildi.connect(self._sekme)
        sol.addWidget(self.sekmeler)
        self.yigin = QStackedWidget()
        sol.addWidget(self.yigin, 1)
        govde.addLayout(sol, 1)
        self.ayrac_dikey = QFrame()
        self.ayrac_dikey.setFixedWidth(1)
        govde.addWidget(self.ayrac_dikey)
        self.onizleme = KapakOnizleme()
        self.onizleme.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.onizleme.setMinimumWidth(240)
        self.onizleme.setMaximumWidth(320)
        govde.addWidget(self.onizleme)
        # alt çubuk: üstte 1 px ayraç, tek birincil eylem sağda
        self.alt_cubuk = QFrame()
        self.alt_cubuk.setObjectName("KapakAlt")
        alt = QHBoxLayout(self.alt_cubuk)
        alt.setContentsMargins(0, 12, 0, 0)
        alt.setSpacing(8)
        self.b_geri = dugme_kilitle(Dugme("Geri", "metin", "chevron-left", 40))
        self.b_geri.clicked.connect(self.geri_istendi)
        alt.addWidget(self.b_geri)
        self.not_et = KisaEtiket("Kapak seçilmezse YouTube videodan kendi karesini alır.")
        alt.addWidget(self.not_et, 1)
        self.b_kapaksiz = dugme_kilitle(Dugme("Kapaksız devam et", "ikincil", None, 40))
        self.b_kapaksiz.clicked.connect(self.kapaksiz_devam)
        self.b_kullan = dugme_kilitle(Dugme("Bu kapağı kullan", "birincil", "chevron-right", 40))
        self.b_kullan.clicked.connect(self._kullan)
        alt.addWidget(self.b_kapaksiz)
        alt.addWidget(self.b_kullan)
        kok.addWidget(self.alt_cubuk)
        self._boya()
        tema_izle(self, self._boya)
        self._dosya_sekmesi()
        self._oto_sekmesi()
        self._video_sekmesi()
        self.sekmeler.sec(0, False)
        self.sekmeler.d[0].setChecked(True)
        self._guncelle()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.onizleme.setMinimumWidth(320 if self.width() >= 900 else 240)       # dar pencerede önizleme daralır (800 px'e sığar)

    def kapat(self):
        """Programla kapatılırken (Edit adımı değiştirirken) X davranışı (geri_istendi) tetiklenmez."""
        self._programli_kapat = True

    def closeEvent(self, e):
        """Pencere X ile kapatılırsa akış sessizce bitmesin: Geri gibi davranır (Edit / Dışa aktar'a dönülür)."""
        if not getattr(self, "_programli_kapat", False):
            self._programli_kapat = True
            self.geri_istendi.emit()
        e.accept()

    def _boya(self):
        self.ayrac_dikey.setStyleSheet(f"background:{T.tok('ayrac')}; border:none;")
        self.alt_cubuk.setStyleSheet(f"QFrame#KapakAlt {{ background:transparent; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        if not self._uretiyor and not self.not_et.property("hata"):
            self.not_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")

    # ---------------------------------------------------------------- sekmeler
    def _dosya_sekmesi(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(10)
        self.birak = _Birak()
        self.birak.dosya_birakildi.connect(self._dosya_yukle)
        v.addWidget(self.birak, 1)
        s = QHBoxLayout()
        self.b_dosya = dugme_kilitle(Dugme("Dosya seç…", "ikincil", "folder-open", 40))
        self.b_dosya.clicked.connect(self._dosya_sec)
        s.addWidget(self.b_dosya)
        self.dosya_et = QLabel("png, jpg ya da webp")
        self.dosya_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
        s.addWidget(self.dosya_et, 1)
        v.addLayout(s)
        self.mod_kutu = QWidget()
        m = QHBoxLayout(self.mod_kutu)
        m.setContentsMargins(0, 0, 0, 0)
        m.setSpacing(6)
        a = QLabel("Oran 9:16 değil")
        a.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('uyari')};")
        m.addWidget(a)
        self.b_doldur = QPushButton("Ortala ve doldur")
        self.b_oldugu = QPushButton("Olduğu gibi")
        g = QButtonGroup(self)
        g.setExclusive(True)
        for b in (self.b_doldur, self.b_oldugu):
            b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setFixedHeight(34); g.addButton(b)
            b.setStyleSheet(VideodanSec._chip_qss())
            m.addWidget(b)
        self.b_doldur.setChecked(True)
        self.b_doldur.clicked.connect(self._dosya_gor)
        self.b_oldugu.clicked.connect(self._dosya_gor)
        m.addStretch(1)
        v.addWidget(self.mod_kutu)
        self.mod_kutu.hide()
        self.yigin.addWidget(w)

    def _oto_sekmesi(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.setSpacing(8)
        self.oto_yigin = QStackedWidget()
        v.addWidget(self.oto_yigin, 1)
        self.oto_iskelet = QWidget()
        iv = QVBoxLayout(self.oto_iskelet)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.setSpacing(10)
        l = QLabel("Kapak hazırlanıyor…")
        l.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')};")
        iv.addWidget(l)
        sat = QHBoxLayout()
        sat.setSpacing(10)
        for _ in range(3):
            sat.addWidget(Iskelet(106, 200))
        sat.addStretch(1)
        iv.addLayout(sat)
        iv.addStretch(1)
        self.oto_yigin.addWidget(self.oto_iskelet)
        self.oto_bos = BosDurum("image-off", "Oto kapak çıkmadı.", "Dosyadan ya da videodan seç.")
        self.oto_yigin.addWidget(self.oto_bos)
        self.oto_liste_w = QScrollArea()
        self.oto_liste_w.setWidgetResizable(True)
        self.oto_liste_w.setFrameShape(QFrame.NoFrame)
        ic = QWidget()
        self.oto_izgara = QGridLayout(ic)
        self.oto_izgara.setContentsMargins(0, 0, 0, 0)
        self.oto_izgara.setSpacing(10)
        self.oto_liste_w.setWidget(ic)
        self.oto_yigin.addWidget(self.oto_liste_w)
        self.yigin.addWidget(w)

    def _video_sekmesi(self):
        self.videodan = VideodanSec()
        self.videodan.degisti.connect(self._video_degisti)
        self.videodan.tam_ekran_istendi.connect(self._tam_ekran)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        v.addWidget(self.videodan)
        self.yigin.addWidget(w)
        self._tam = None

    def _tam_ekran(self):
        try:
            from arayuz.ortak.tam_ekran import TamEkran
            if self._tam is None:
                self._tam = TamEkran(self.window(), self.videodan.oynatici.ekran)
            self._tam.degistir()
        except Exception:               # noqa — hiçbir koşulda uygulama kapanmasın
            pass

    def _sekme(self, i):
        self.yigin.setCurrentIndex(i)
        if i != 2:
            self.videodan.duraklat()
        if i == 1 and not self._adaylar_istendi:
            self._adaylar_istendi = True
            self.oto_yigin.setCurrentWidget(self.oto_iskelet)
            QThreadPool.globalInstance().start(_AdayIsi(self._s, str(self._k)))
        if i == 2 and self._video and self.videodan._yol != self._video:
            self.videodan.video_ata(self._video)
        elif i == 2 and not self._video:
            self.videodan.video_ata("")
        self._secim_gor(i)

    def _secim_gor(self, i=None):
        """Sekme değişince önizlemeyi o sekmenin seçimine çevir."""
        i = self.yigin.currentIndex() if i is None else i
        if i == 0 and self._dosya_img is not None:
            self._dosya_gor()
        elif i == 1:
            self._aday_gor()
        elif i == 2:
            self._video_degisti(self.videodan.durum())
        else:
            self.onizleme.goruntu_ata(None, "Henüz kapak seçilmedi")
            self._secim = None
        self._guncelle()

    # ---------------------------------------------------------------- dosya
    def _dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Kapak görseli seç", str(Path.home()), "Görseller (*.png *.jpg *.jpeg *.webp)")
        if yol:
            self._dosya_yukle(yol)

    def _dosya_yukle(self, yol):
        im = QImage(yol)
        if im.isNull():
            try:                                       # webp eklentisi yoksa Pillow dene
                from PIL import Image
                p = Image.open(yol).convert("RGBA")
                im = QImage(p.tobytes("raw", "RGBA"), p.width, p.height, QImage.Format_RGBA8888).copy()
            except Exception:       # noqa
                self.dosya_et.setText("Bu görsel açılamadı. Başka bir png ya da jpg dene.")
                self.dosya_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('hata')};")
                return
        self.dosya_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
        self._dosya_img, self._dosya_yol = im, yol
        self.dosya_et.setText(f"{Path(yol).name} · {im.width()} × {im.height()}")
        oran = im.width() / max(1, im.height())
        self.mod_kutu.setVisible(abs(oran - 1080 / 1920) / (1080 / 1920) >= 0.01)
        self._dosya_gor()

    def _dosya_gor(self):
        if self._dosya_img is None:
            return
        mod = "oldugu_gibi" if self.b_oldugu.isChecked() else "doldur"
        self.onizleme.goruntu_ata(dosya_kapak_goruntusu(self._dosya_img, mod))
        self._secim = ("dosya", self._dosya_yol, mod)
        self._guncelle()

    # ---------------------------------------------------------------- oto
    def _adaylar_geldi(self, adaylar):
        while self.oto_izgara.count():
            it = self.oto_izgara.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self._adaylar = [a for a in adaylar if Path(a["yol"]).is_file()]
        self._kartlar = []
        if not self._adaylar:
            self.oto_yigin.setCurrentWidget(self.oto_bos)
            return
        tepki = self._adaylar[min(2, len(self._adaylar) - 1)]["sn"]
        for i, a in enumerate(self._adaylar):
            d = a["sn"] - tepki
            et = "tepki anı" if abs(d) < 0.05 else (f"{d:+.1f} sn".replace(".", ","))
            k = _AdayKarti(i, a["yol"], et)
            k.tiklandi.connect(self._aday_sec)
            self.oto_izgara.addWidget(k, i // 3, i % 3, Qt.AlignTop | Qt.AlignLeft)
            self._kartlar.append(k)
        self.oto_izgara.setColumnStretch(3, 1)
        self.oto_izgara.setRowStretch(2, 1)
        self.oto_yigin.setCurrentWidget(self.oto_liste_w)

    def _aday_sec(self, i):
        self._secim = ("aday", self._adaylar[i]["yol"])
        self._aday_i = i
        self._aday_gor()
        self._guncelle()

    def _aday_gor(self):
        for i, k in enumerate(getattr(self, "_kartlar", [])):
            k.sec(self._secim is not None and self._secim[0] == "aday" and self._secim[1] == self._adaylar[i]["yol"])
        if self._secim and self._secim[0] == "aday":
            self.onizleme.goruntu_ata(QImage(self._secim[1]).scaledToWidth(540, Qt.SmoothTransformation))
        else:
            self.onizleme.goruntu_ata(None, "Henüz kapak seçilmedi")
            if self.yigin.currentIndex() == 1:
                self._secim = None

    # ---------------------------------------------------------------- videodan
    def _video_degisti(self, d):
        if d.get("kare") is None or d.get("kutu") is None:
            if self.yigin.currentIndex() == 2:
                self.onizleme.goruntu_ata(None, "Videodan kareyi bul, sonra kapak olacak bölgeyi çiz")
                self._secim = None
                self._guncelle()
            return
        im = kutu_kapak_goruntusu(d["kare"], d["kutu"], d["arka"], d.get("kare2"))
        self.onizleme.goruntu_ata(im)
        self._secim = ("video", d)
        self._guncelle()

    # ---------------------------------------------------------------- kullan
    def _guncelle(self):
        ok = self._secim is not None and not self._uretiyor
        self.b_kullan.setEnabled(ok)
        self.b_kullan.setToolTip("" if ok else ("Kapak hazırlanıyor…" if self._uretiyor else "Önce bir kapak seç."))
        self.b_kapaksiz.setEnabled(not self._uretiyor)

    def _kullan(self):
        if self._secim is None or self._uretiyor:
            return
        s = self._secim
        if s[0] == "video":
            d = s[1]
            iş = _UretIsi(self._s, "video", self._hedef, video=self._video, sn=d["sn"], kutu={"x": d["kutu"][0], "y": d["kutu"][1], "w": d["kutu"][2], "h": d["kutu"][3]},
                          arka=d["arka"], ilgili_sn=d.get("ilgili_sn"))
        elif s[0] == "aday":
            iş = _UretIsi(self._s, "aday", self._hedef, yol=s[1])
        else:
            iş = _UretIsi(self._s, "dosya", self._hedef, yol=s[1], mod=s[2])
        self._uretiyor = True
        self.b_kullan.yukleniyor(True)
        self.not_et.setProperty("hata", False)
        self.not_et.setText("Kapak hazırlanıyor…")
        self.not_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')}; background:transparent; border:none;")
        self._guncelle()
        QThreadPool.globalInstance().start(iş)

    def _bitir_ui(self):
        self._uretiyor = False
        self.b_kullan.yukleniyor(False)
        self._guncelle()

    def _uretildi(self, yol):
        self._bitir_ui()
        self.not_et.setText("Kapak hazır.")
        self.kapak_secildi.emit(yol)

    def _uretim_hatasi(self, neden):
        self._bitir_ui()
        self.not_et.setText(f"Kapak hazırlanamadı: {neden}. Başka bir kare ya da görsel dene.")
        self.not_et.setProperty("hata", True)
        self.not_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('hata')}; background:transparent; border:none;")

    def kapat(self):
        """Pencere kapanırken videoyu bırak."""
        self.videodan.birak()

    def hideEvent(self, e):
        self.videodan.duraklat()
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            if self._tam is not None and getattr(self._tam, "aktif", False):
                self._tam.kapat()
            e.accept()                      # Esc hiçbir zaman uygulamayı kapatmaz
            return
        super().keyPressEvent(e)
