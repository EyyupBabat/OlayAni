"""Yükleme düzenleyici (kuyruktaki 'Düzenle' ve '+ Kesit seç'): artık yeni yükleme formunu (arayuz/yukle/yukle_formu.py, tasarım v4.4) açar.
YuklemeDuzenleyici(parent, video=<yol>, olay_klasoru=None, is_=None).exec() -> Accepted ise `.sonuc` = {"is": kuyruk işi, "mesaj": toast metni}.
Gizlilik her zaman Gizli (kilitli); hiçbir şey kendiliğinden yayımlanmaz. Yükleme YouTube sekmesindeki kuyrukta [Yükle] ile başlar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QLabel

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import DiyalogTaban
from arayuz.yukle.disa_aktar_adimi import _yayinci_ve_tarih
from arayuz.yukle.yukle_formu import YukleFormu


class YuklemeDuzenleyici(DiyalogTaban):
    def __init__(self, parent, video="", olay_klasoru=None, is_=None):
        super().__init__(parent, 720, "Yüklemeyi düzenle" if is_ else "Yükleme hazırla")
        self.is_ = is_
        self.video = str(is_["video"] if is_ else video)
        self.olay_klasoru = olay_klasoru
        self.sonuc = None
        ana = parent.window() if parent is not None else None
        yuk = max(380, min(720, (ana.height() if ana else 700) - 150))
        yayinci, tarih = _yayinci_ve_tarih(olay_klasoru)
        self.form = YukleFormu(self.video, (is_ or {}).get("kucuk_resim"), "", yayinci, "", tarih, is_)
        self.form.setFixedHeight(yuk - 120)
        self.govde.addWidget(self.form)
        self.uyari_et = QLabel("")
        self.uyari_et.setWordWrap(True)
        self.uyari_et.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.HATA_YAZI}; background:transparent;")
        self.govde.addWidget(self.uyari_et)
        self.d_vazgec, self.d_ekle = self.butonlar("Vazgeç", "Kaydet" if is_ else "Kuyruğa ekle")
        self.d_ekle.clicked.disconnect()
        self.d_ekle.clicked.connect(self._kaydet)
        self.form.gecerlilik_degisti.connect(lambda ok, n: self.d_ekle.setToolTip("" if ok else n))

    def _kaydet(self):
        ok, neden = self.form.gecerli()
        if not ok:
            self.uyari_et.setText(neden)
            self.form.baslik_dokun()
            return
        a, kr = self.form.alanlar(), self.form.kapak_yolu
        ek = {k: a[k] for k in ("kategori", "dil", "cocuklara_ozel", "oynatma_listesi") if a.get(k) is not None}
        self.d_ekle.setEnabled(False)

        def is_():
            if self.is_:
                r = Y.is_guncelle(self.is_["id"], baslik=a["baslik"], aciklama=a["aciklama"], etiketler=a["etiketler"], kucuk_resim=kr, **ek)
                return r or Y.yt().kuyruk.getir(self.is_["id"])
            r = Y.is_ekle(self.video, a["baslik"], a["aciklama"], a["etiketler"], kr)
            return Y.is_guncelle(r["id"], **ek) or r

        def ok(r):
            self.sonuc = {"is": r, "mesaj": "Kaydedildi ✓" if self.is_ else "Kuyruğa eklendi. Yüklemek için 'Yükle'ye bas."}
            self.form.kapat()
            self.accept()

        def hata(e):
            self.d_ekle.setEnabled(True)
            self.uyari_et.setText(D.hata_metni(e))
        D.arka(is_, ok=ok, hata=hata)

    def done(self, r):
        self.form.kapat()
        super().done(r)
