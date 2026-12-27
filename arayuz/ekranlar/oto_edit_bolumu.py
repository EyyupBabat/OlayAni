"""Olay Detay 'Edit' bölümü (9 Aralık kararı): olay açılınca oto edit ÜRETİLMEZ. Tek büyük [Editle]:
oto edit yoksa önce varsayılan ayarlarla arka planda üretilir (ilerleme + Vazgeç), bitince TAM EKRAN Edit Konsolu açılır; varsa doğrudan açılır.
Hata olursa kısa neden + [Ham kesitle aç]. Daha önce dışa aktarılmış hal tek satırda: Aç · Klasör.
EditBolumu: ata(olay_klasoru, kesit_var) · birak()."""
from __future__ import annotations

import threading

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import duz_bolum as _duz_bolum
from arayuz.ortak.bilesenler2 import AkisDuzeni, Dugme, dugme_kilitle, etiket
from arayuz.ortak.ikon import piksel
from arayuz.ortak.v3_bilesenler import KuyrukSatiri

ADIMLAR = {"basliyor": "Başlıyor…", "ses_analiz": "Ses inceleniyor…", "transkript": "Altyazı hazırlanıyor…", "yuz_kamerasi": "Yüz kamerası aranıyor…",
           "plan": "Boşluklar kesiliyor, yerleşim planlanıyor…", "kodlama": "Dikey video kodlanıyor…", "bitti": "Bitti"}


class EditBolumu(QFrame):
    _ilerleme_sig = Signal(str, int)

    def __init__(self):
        super().__init__()
        _duz_bolum(self)
        self._uretiyor = False
        self._iptal = None
        self._ilerleme_sig.connect(self._ilerleme)
        self.klasor: Path | None = None
        self.kesit_var = False
        self._edit_penceresi = None
        self._dis_ad = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(10)
        ust = QHBoxLayout()
        ust.setSpacing(10)
        ik = QLabel()
        ik.setPixmap(piksel("scissors", 20, T.SARI))
        ust.addWidget(ik)
        ust.addWidget(etiket("Edit", "baslik2"))
        ust.addStretch(1)
        self.b_editle = dugme_kilitle(Dugme("Editle", "birincil", "scissors", 44))
        self.b_editle.setMinimumWidth(140)
        self.b_editle.setAccessibleName("Editle: Edit Konsolunu tam ekran aç")
        self.b_editle.clicked.connect(self._editle)
        ust.addWidget(self.b_editle)
        v.addLayout(ust)
        self.alt_et = etiket("Videoyu tam ekranda düzenle: kadraj, altyazı, ses, yorumlar.", "kucuk", T.YAZI2, kelime=True)
        v.addWidget(self.alt_et)
        self.ilerleme_yer = QVBoxLayout()
        v.addLayout(self.ilerleme_yer)
        self.hata_w = QWidget()
        hl = AkisDuzeni(self.hata_w, 8, 6)
        hl.setContentsMargins(0, 0, 0, 0)
        self.hata_et = etiket("", "kucuk", T.HATA_YAZI, kelime=True)
        self.hata_et.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_ham = dugme_kilitle(Dugme("Ham kesitle aç", "ikincil", "scissors", 32))
        self.b_ham.clicked.connect(lambda: self._konsolu_ac())
        hl.addWidget(self.hata_et)
        hl.addWidget(self.b_ham)
        v.addWidget(self.hata_w)
        self.hata_w.hide()
        # son dışa aktarma satırı
        self.son_w = QWidget()
        self.son_l = AkisDuzeni(self.son_w, 8, 6)
        self.son_l.setContentsMargins(0, 0, 0, 0)
        self.son_et = etiket("", "kucuk", T.YAZI2, kelime=True)
        self.son_et.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_ac = dugme_kilitle(Dugme("Aç", "ikincil", "play", 32))
        self.b_ac.clicked.connect(lambda: self._dis and D.dosya_ac(self._dis.get("video")))
        self.b_klasor = dugme_kilitle(Dugme("Klasör", "ikincil", "folder-open", 32))
        self.b_klasor.clicked.connect(lambda: self._dis and D.dosya_ac(self._dis.get("yol")))
        for w in (self.son_et, self.b_ac, self.b_klasor):
            self.son_l.addWidget(w)
        v.addWidget(self.son_w)
        self.son_w.hide()
        self._dis: dict | None = None
        self._yaz()

    # ------------------------------------------------------------ dış API
    def ata(self, klasor, kesit_var: bool):
        yeni = Path(klasor) if klasor else None
        degisti = yeni != self.klasor
        self.klasor, self.kesit_var = yeni, bool(kesit_var)
        if degisti:
            self._dis = None
            self._vazgec()
            self.hata_w.hide()
        self._yaz()
        if degisti and yeni is not None:
            self._disa_aktarilani_ara(yeni)

    def birak(self):
        pass

    def kaynak_var(self) -> bool:
        return bool(self.klasor and any((self.klasor / a).is_file() for a in ("kesit_genis.mp4", "kesit.mp4")))

    # ------------------------------------------------------------ iç
    def _toast(self, tur, baslik, metin=""):
        f = getattr(self.window(), "toast", None)
        if callable(f):
            f(tur, baslik, metin)

    def _yaz(self):
        var = self.kaynak_var()
        self.b_editle.setEnabled(var and not self._uretiyor)
        self.b_editle.setToolTip("" if var else "Önce kesit inmeli.")
        self.alt_et.setText("Videoyu tam ekranda düzenle: kadraj, altyazı, ses, yorumlar." if var
                            else "Önce kesit inmeli. Kesit inince buradan Edit Konsolu'nu açabilirsin.")
        d = self._dis
        self.son_w.setVisible(bool(d))
        if d:
            ad = d.get("ad", "")
            self.son_et.setText(f"Son dışa aktarma: {ad}")
            self.son_et.setToolTip(ad)

    def _disa_aktarilani_ara(self, klasor: Path):
        def is_():
            return [x for x in (Y.yayin_listele("hepsi") or []) if x.get("olay_klasoru") and Path(x["olay_klasoru"]) == klasor]

        def ok(liste):
            if klasor != self.klasor:
                return
            self._dis = next((x for x in liste if Path(x.get("video") or "").is_file()), None)
            self._yaz()
        D.arka(is_, ok=ok, hata=lambda e: None)

    def edit_var(self) -> bool:
        """Oto edit (ya da elle edit projesi) zaten hazır mı?"""
        k = self.klasor
        return bool(k and ((k / "oto_edit.mp4").is_file() or (k / "edit" / "proje.json").is_file()))

    def _editle(self):
        if not self.klasor or not self.kaynak_var() or self._uretiyor:
            return
        self.hata_w.hide()
        if self.edit_var() or not (self.klasor / "kesit.mp4").is_file():
            self._konsolu_ac()
        else:
            self._uret()

    def _temizle_ilerleme(self):
        while self.ilerleme_yer.count():
            w = self.ilerleme_yer.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _vazgec(self):
        if self._iptal is not None:
            self._iptal.set()

    def _ilerleme(self, adim, yuzde):
        if not self._uretiyor:
            return
        metin = f"Oto edit hazırlanıyor… %{yuzde}"
        args = ("wand-2", "Oto edit hazırlanıyor…", ("Hazırlanıyor", "sari"), yuzde, f"{ADIMLAR.get(adim, adim)} %{yuzde}", [("Vazgeç", self._vazgec, "ikincil")])
        if self.ilerleme_yer.count() == 0:
            self.ilerleme_yer.addWidget(KuyrukSatiri(*args))
        else:
            self.ilerleme_yer.itemAt(0).widget().ayarla(*args)
        self.b_editle.setToolTip(metin)

    def _uret(self):
        self._uretiyor = True
        self._iptal = threading.Event()
        self._temizle_ilerleme()
        self._yaz()
        self._ilerleme("basliyor", 0)
        klasor, iptal, imza = str(self.klasor), self._iptal, self.klasor

        def is_():
            from olayani import medya
            return medya.oto_edit_uret(klasor, None, lambda adim, y: self._ilerleme_sig.emit(adim, y), iptal)

        def bitti(r):
            self._uretiyor = False
            self._temizle_ilerleme()
            self._yaz()
            if imza != self.klasor:
                return
            durum = (r or {}).get("durum")
            if durum == "iptal":
                return
            if durum == "hata" or (durum != "atlandi" and not (imza / "oto_edit.mp4").is_file()):
                h = ((r or {}).get("hatalar") or ["bilinmeyen sorun"])[0]
                self._hata(f"Oto edit hazırlanamadı: {h}")
                return
            self._konsolu_ac()

        def hata(e):
            self._uretiyor = False
            self._temizle_ilerleme()
            self._yaz()
            if imza == self.klasor:
                self._hata(f"Oto edit hazırlanamadı: {D.hata_metni(e)}")
        D.arka(is_, ok=bitti, hata=hata)

    def _hata(self, metin):
        self.hata_et.setText(metin + " Ham kesitle açıp elle düzenleyebilirsin.")
        self.hata_w.show()

    def _konsolu_ac(self):
        """Edit Konsolu tıklama anında içe aktarılır; açıksa öne getirilir. Oto edit varsa konsol onu (oto_edit.json) kendisi yükler."""
        if not self.klasor or not self.kaynak_var():
            return
        self.hata_w.hide()
        try:
            from arayuz.edit.edit_penceresi import EditPenceresi
        except ImportError:
            self._toast("bilgi", "Edit Konsolu hazırlanıyor", "Birkaç dakika sonra tekrar dene.")
            return
        try:
            if self._edit_penceresi is not None:
                self._edit_penceresi.show()
                self._edit_penceresi.raise_()
                self._edit_penceresi.activateWindow()
                return
        except RuntimeError:
            self._edit_penceresi = None
        self._edit_penceresi = EditPenceresi(str(self.klasor))
        self._edit_penceresi.show()


OtoEditBolumu = EditBolumu          # eski ad (içe aktarma uyumu)
