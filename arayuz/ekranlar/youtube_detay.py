"""YouTube video detayı (tasarım v4.6): oynatıcı (yerel kopya varsa program içinde, yoksa kapak + 'YouTube'da aç'), sayaçlar, trafik kaynakları,
48 saat / günlük performans grafiği. VideoDetayi.ata(video, perf=None) · birak() · sinyaller: geri(), izin_ver().
Ağ çağrısı iş parçacığında (depo_youtube.video_detay); grafikler veri değişmezse ve gizliyken çizilmez."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import duz_bolum as _duz_bolum
from arayuz.ortak.bilesenler import SayacKutusu
from arayuz.ortak.bilesenler2 import BosDurum, Cip, Dugme, HataPaneli, Iskelet, dugme_kilitle, etiket

ROZET_TON = {"private": ("Gizli", "gri", "lock"), "unlisted": ("Listelenmemiş", "bilgi", "link"), "public": ("Herkese açık", "canli", "globe")}


class SaatlikGrafik(QWidget):
    """Çubuk grafik (48 saat ya da günlük). Veri değişmedikçe yeniden çizilmez."""
    def __init__(self, sol="48 sa önce", sag="şimdi", birim="saat", ad="Son 48 saatin saatlik izlenme artışı"):
        super().__init__()
        self.setFixedHeight(150)
        self._v: list = []
        self._imza = None
        self._et = (sol, sag, birim)
        self.setAccessibleName(ad)

    def ata(self, seri: list):
        imza = tuple(seri)
        if imza == self._imza:
            return
        self._imza, self._v = imza, list(seri)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(T.CIZGI), 1))
        p.drawLine(0, h - 20, w, h - 20)
        if not self._v:
            return
        en = max(self._v) or 1
        adim = w / max(len(self._v), 1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.MARKA))
        for i, d in enumerate(self._v):
            bh = (h - 34) * (d / en)
            p.drawRoundedRect(QRectF(i * adim + 1, h - 20 - bh, max(2.0, adim - 2), max(bh, 1)), 2, 2)
        p.setPen(QColor(T.YAZI2))
        p.setFont(T.tip("kucuk"))
        p.drawText(QRectF(0, h - 18, 100, 16), Qt.AlignLeft | Qt.AlignVCenter, self._et[0])
        p.drawText(QRectF(w - 100, h - 18, 100, 16), Qt.AlignRight | Qt.AlignVCenter, self._et[1])
        p.drawText(QRectF(0, 0, w, 14), Qt.AlignRight | Qt.AlignVCenter, f"en çok {en} / {self._et[2]}")


class TrafikCubuklari(QWidget):
    """Yatay çubuk grafik: kaynak adı, sarı çubuk, yüzde."""
    def __init__(self):
        super().__init__()
        self.l = QVBoxLayout(self)
        self.l.setContentsMargins(0, 0, 0, 0)
        self.l.setSpacing(10)

    def ata(self, trafik: list):
        from arayuz.ekranlar.youtube_analiz import _Cubuk
        while self.l.count():
            w = self.l.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        toplam = sum(max(0, x.get("izlenme") or 0) for x in trafik) or 1
        ana = sorted(trafik, key=lambda x: -(x.get("izlenme") or 0))
        if len(ana) > 5:
            diger = sum(x.get("izlenme") or 0 for x in ana[4:])
            ana = ana[:4] + [{"kaynak": "Diğer", "izlenme": diger}]
        for x in ana:
            oran = max(0, x.get("izlenme") or 0) / toplam
            s = QWidget()
            h = QHBoxLayout(s)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(10)
            ad = etiket(str(x.get("kaynak") or "Diğer"), "govde_k", T.YAZI)
            ad.setFixedWidth(130)
            ad.setToolTip(str(x.get("kaynak_ham") or ""))
            h.addWidget(ad)
            c = _Cubuk(T.SARI, 10)
            c.ata(oran)
            h.addWidget(c, 1)
            y = QLabel(f"%{round(oran * 100)}")
            y.setFixedWidth(44)
            y.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            y.setStyleSheet(f"{T.tip_qss('mono')} color:{T.YAZI}; background:transparent;")
            h.addWidget(y)
            self.l.addWidget(s)


class _Oynatma(QFrame):
    """Sol kart: yerel kopya varsa kapak üstünde 'Oynat' → Olay Detay oynatıcısı (QtMultimedia, ses kapalı başlar); yoksa kapak + YouTube'da aç."""
    def __init__(self):
        super().__init__()
        _duz_bolum(self)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(14, 14, 14, 14)
        self.v.setSpacing(10)
        self.video: dict = {}
        self.oynatici = None
        self.alan = QVBoxLayout()
        self.alan.setAlignment(Qt.AlignHCenter)
        self.v.addLayout(self.alan)
        self.not_et = etiket("", "kucuk", T.YAZI2, kelime=True)
        self.not_et.setAlignment(Qt.AlignCenter)
        self.v.addWidget(self.not_et)
        self.satir = QHBoxLayout()
        self.satir.setSpacing(8)
        self.satir.setAlignment(Qt.AlignHCenter)
        self.b_oynat = dugme_kilitle(Dugme("Program içinde oynat", "birincil", "play", 40))
        self.b_oynat.clicked.connect(self.oynat)
        self.b_yt = dugme_kilitle(Dugme("YouTube'da aç", "ikincil", "external-link", 40))
        self.b_yt.clicked.connect(self._yt_ac)
        self.satir.addWidget(self.b_oynat)
        self.satir.addWidget(self.b_yt)
        self.v.addLayout(self.satir)
        self.kapak = None

    def _boyut(self):
        dikey = (self.video.get("tur") == "short") or ((self.video.get("yukseklik") or 0) > (self.video.get("genislik") or 0))
        return (216, 384) if dikey else (400, 225)

    def ata(self, v: dict):
        self.birak()
        self.video = v
        from arayuz.ekranlar.youtube_kanal import KapakKutusu
        while self.alan.count():
            w = self.alan.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        self.kapak = KapakKutusu(v, rozet=False)
        self.kapak.setFixedSize(*self._boyut())
        self.alan.addWidget(self.kapak)
        yerel = bool(v.get("yerel_yol")) and Path(str(v["yerel_yol"])).is_file()
        self.b_oynat.setVisible(yerel)
        self.b_yt.setVisible(bool(v.get("url")))
        self.not_et.setText("" if yerel else "Bu videonun kopyası bu bilgisayarda yok.")
        self.not_et.setVisible(not yerel)

    def oynat(self):
        yol = str(self.video.get("yerel_yol") or "")
        if not yol or not os.path.isfile(yol):
            return
        from arayuz.ortak.oynatici import Oynatici
        if self.oynatici is None:
            self.oynatici = Oynatici()
            o = self.oynatici
            o.sekmeler.hide()
            o.b_an.hide()
            o.setStyleSheet("QFrame#Kart { background:transparent; border:none; }")
        o = self.oynatici
        if self.kapak is not None:
            self.kapak.hide()
        self.alan.addWidget(o, 0, Qt.AlignHCenter)
        o.show()
        o.kutu.setFixedSize(*self._boyut())
        o.setMinimumWidth(max(360, self._boyut()[0] + 20))
        o.klip_oynat(yol, str(self.video.get("baslik") or "Video"))
        o.klip_seridi.hide()
        o._sessiz = True                                    # ses varsayılan kapalı (ayara yazılmaz)
        if o.oynat is not None:
            o.ses.setMuted(True)
        o._ses_ikon()
        self.b_oynat.hide()

    def _yt_ac(self):
        if self.video.get("url"):
            QDesktopServices.openUrl(QUrl(self.video["url"]))

    def birak(self):
        if self.oynatici is not None:
            try:
                self.oynatici.kapat()
                self.alan.removeWidget(self.oynatici)
                self.oynatici.hide()
            except RuntimeError:
                pass
        if self.kapak is not None:
            self.kapak.show()


class VideoDetayi(QWidget):
    geri = Signal()
    izin_ver = Signal()

    def __init__(self):
        super().__init__()
        self.video: dict = {}
        self._token = 0
        self.perf: dict = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)
        ust = QHBoxLayout()
        self.b_geri = dugme_kilitle(Dugme("Kanal", "hayalet", "chevron-left", 36))
        self.b_geri.clicked.connect(self.geri)
        ust.addWidget(self.b_geri)
        ust.addStretch(1)
        self.guncel = etiket("", "kucuk", T.YAZI2)
        ust.addWidget(self.guncel)
        v.addLayout(ust)
        self.govde = QWidget()
        self.g = QGridLayout(self.govde)
        self.g.setContentsMargins(0, 0, 0, 0)
        self.g.setHorizontalSpacing(16)
        self.g.setVerticalSpacing(16)
        self.oyn = _Oynatma()
        self.sag = QWidget()
        sv = QVBoxLayout(self.sag)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(12)
        self.baslik = etiket("", "baslik1", kelime=True)
        sv.addWidget(self.baslik)
        self.meta = QHBoxLayout()
        self.meta.setSpacing(8)
        self.rozet_yer = QHBoxLayout()
        self.meta.addLayout(self.rozet_yer)
        self.tarih = etiket("", "kucuk", T.YAZI2)
        self.meta.addWidget(self.tarih)
        self.meta.addStretch(1)
        sv.addLayout(self.meta)
        self.sayac_k = QFrame()
        _duz_bolum(self.sayac_k)
        self.sayac_g = QGridLayout(self.sayac_k)
        self.sayac_g.setContentsMargins(16, 12, 16, 12)
        self.sayac_g.setHorizontalSpacing(20)
        self.s_izl, self.s_beg, self.s_yor, self.s_abone = (SayacKutusu("İzlenme", "0", buyuk=False), SayacKutusu("Beğeni", "0", buyuk=False),
                                                            SayacKutusu("Yorum", "0", buyuk=False), SayacKutusu("Kazandırdığı abone", "0", buyuk=False))
        for i, s in enumerate((self.s_izl, self.s_beg, self.s_yor, self.s_abone)):
            self.sayac_g.addWidget(s, 0, i)
        self.sayac_not = etiket("YouTube sayıları gecikmeli gelir.", "kucuk", T.YAZI2, kelime=True)
        self.sayac_g.addWidget(self.sayac_not, 1, 0, 1, 4)
        sv.addWidget(self.sayac_k)
        self.uyari = etiket("", "kucuk", T.UYARI, kelime=True)
        self.uyari.hide()
        sv.addWidget(self.uyari)
        self.trafik_k = QFrame()
        _duz_bolum(self.trafik_k)
        tv = QVBoxLayout(self.trafik_k)
        tv.setContentsMargins(16, 14, 16, 14)
        tv.setSpacing(10)
        tv.addWidget(etiket("TRAFİK KAYNAKLARI", "kucuk", T.YAZI2))
        self.trafik = TrafikCubuklari()
        tv.addWidget(self.trafik)
        self.trafik_bos = BosDurum("clock", "Bu video için trafik bilgisi henüz yok.", "YouTube birkaç gün sonra gösterir.")
        tv.addWidget(self.trafik_bos)
        self.izin_yer = QVBoxLayout()
        tv.addLayout(self.izin_yer)
        sv.addWidget(self.trafik_k)
        sv.addStretch(1)
        self.yuk = Iskelet(None, 120)
        self.yuk.hide()
        v.addWidget(self.yuk)
        self.hata_yer = QVBoxLayout()
        v.addLayout(self.hata_yer)
        v.addWidget(self.govde)
        # performans
        self.perf_k = QFrame()
        _duz_bolum(self.perf_k)
        pv = QVBoxLayout(self.perf_k)
        pv.setContentsMargins(16, 14, 16, 14)
        pv.setSpacing(8)
        self.perf_baslik = etiket("48 SAAT PERFORMANSI", "kucuk", T.YAZI2)
        pv.addWidget(self.perf_baslik)
        self.saat = SaatlikGrafik()
        pv.addWidget(self.saat)
        self.saat_bos = BosDurum("clock", "Henüz 48 saatlik kayıt birikmedi.", "Program açık kaldıkça saatte bir kayıt alınır.")
        pv.addWidget(self.saat_bos)
        self.gun_baslik = etiket("GÜNLÜK İZLENME (SON 28 GÜN)", "kucuk", T.YAZI2)
        pv.addWidget(self.gun_baslik)
        self.gun = SaatlikGrafik("28 gün önce", "bugün", "gün", "Son 28 günün günlük izlenmesi")
        pv.addWidget(self.gun)
        self.alt_satir = QHBoxLayout()
        self.alt_satir.setSpacing(8)
        self.alt_satir.addStretch(1)
        self.b_yt = dugme_kilitle(Dugme("YouTube'da aç", "ikincil", "external-link", 36))
        self.b_yt.clicked.connect(lambda: self.video.get("url") and QDesktopServices.openUrl(QUrl(self.video["url"])))
        self.b_klasor = dugme_kilitle(Dugme("Klasörü aç", "ikincil", "folder-open", 36))
        self.b_klasor.clicked.connect(self._klasor_ac)
        self.alt_satir.addWidget(self.b_yt)
        self.alt_satir.addWidget(self.b_klasor)
        pv.addLayout(self.alt_satir)
        v.addWidget(self.perf_k)
        v.addStretch(1)
        self._dar = None
        self._yerlestir(1000)

    # ------------------------------------------------------------ yerleşim
    def _yerlestir(self, w):
        dar = w < 820
        if dar == self._dar:
            return
        self._dar = dar
        for x in (self.oyn, self.sag):
            self.g.removeWidget(x)
        if dar:
            self.g.addWidget(self.oyn, 0, 0)
            self.g.addWidget(self.sag, 1, 0)
            self.g.setColumnStretch(0, 1)
            self.g.setColumnStretch(1, 0)
        else:
            self.g.addWidget(self.oyn, 0, 0, Qt.AlignTop)
            self.g.addWidget(self.sag, 0, 1)
            self.g.setColumnStretch(0, 0)
            self.g.setColumnStretch(1, 1)
        # sayaçlar dar yerde 2x2
        for i, s in enumerate((self.s_izl, self.s_beg, self.s_yor, self.s_abone)):
            self.sayac_g.removeWidget(s)
            self.sayac_g.addWidget(s, (i // 2) if dar else 0, (i % 2) if dar else i)
        self.sayac_g.removeWidget(self.sayac_not)
        self.sayac_g.addWidget(self.sayac_not, 2 if dar else 1, 0, 1, 4)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._yerlestir(self.width())

    # ------------------------------------------------------------ veri
    def ata(self, video: dict, perf: dict | None = None):
        self.video = dict(video or {})
        self.perf = perf or self.perf
        v = self.video
        self.baslik.setText(v.get("baslik") or "(başlıksız)")
        self._rozet(v.get("gizlilik"))
        self.tarih.setText(str(v.get("tarih") or "")[:10] + (f" · {Y.goreli_tarih(v.get('tarih'))}" if v.get("tarih") else ""))
        self.oyn.ata(v)
        self._sayilar(v, None)
        self.trafik.hide()
        self.trafik_bos.hide()
        self.uyari.hide()
        self._temizle(self.izin_yer)
        self._temizle(self.hata_yer)
        self.gun.ata([])
        self.gun_baslik.hide()
        self.gun.hide()
        self._perf_yaz()
        self.b_yt.setVisible(bool(v.get("url")))
        self.b_klasor.setVisible(bool(v.get("yerel_yol")))
        self._oku()

    def perf_ata(self, perf):
        self.perf = perf or {}
        self._perf_yaz()

    def _rozet(self, g):
        self._temizle(self.rozet_yer)
        ad, ton, ikon_ad = ROZET_TON.get(g, ("", "gri", ""))
        if ad:
            self.rozet_yer.addWidget(Cip(ad, ton, ikon_ad))

    @staticmethod
    def _temizle(l):
        while l.count():
            w = l.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _sayilar(self, v, an):
        self.s_izl.ayarla(Y.sayi((an or {}).get("izlenme") if an and an.get("izlenme") else v.get("izlenme")))
        self.s_beg.ayarla(Y.sayi(v.get("begeni")))
        self.s_yor.ayarla(Y.sayi(v.get("yorum")))
        k = (an or {}).get("abone_kazanc")
        self.s_abone.ayarla(f"+{Y.sayi(k)}" if k is not None else "—")

    def _oku(self, yenile=False):
        vid = self.video.get("id")
        if not vid:
            return
        self._token += 1
        t = self._token
        self.yuk.show()
        D.arka(Y.video_detay, vid, yenile, ok=lambda r: t == self._token and self._geldi(r),
               hata=lambda e: t == self._token and self._hata(e))

    def _hata(self, e):
        self.yuk.hide()
        self._temizle(self.hata_yer)
        self.hata_yer.addWidget(HataPaneli("Video bilgisi alınamadı.", D.hata_metni(e), [("Tekrar dene", lambda: self._oku(True))]))

    def _geldi(self, r: dict):
        self.yuk.hide()
        self._temizle(self.hata_yer)
        vd = r.get("video") or {}
        if vd:
            self.video.update({k: x for k, x in vd.items() if x is not None})
            if vd.get("yerel_yol") and not self.oyn.video.get("yerel_yol"):
                self.oyn.ata(self.video)
                self.b_klasor.setVisible(True)
        an = r.get("analytics")
        self._sayilar(self.video, an)
        self.guncel.setText(Y.guncelleme_notu(r))
        self.uyari.hide()
        self._temizle(self.izin_yer)
        trafik = list(r.get("trafik") or [])
        yetki = (not an) and any(i in str(r.get("analytics_hata") or "").lower() for i in ("yetki", "izin", "scope", "403", "forbidden", "permission"))
        self.trafik.setVisible(bool(trafik))
        self.trafik_bos.setVisible(not trafik and not yetki)
        if trafik:
            self.trafik.ata(trafik)
        if yetki:
            self.izin_yer.addWidget(BosDurum("shield-alert", "Abone ve trafik bilgisi için ek izin gerekir.", "YouTube'a yeniden bağlanıp izni ver.", ("İzni ver", lambda: self.izin_ver.emit())))
        elif r.get("analytics_not") and (not an or not (an.get("izlenme") or an.get("abone_kazanc"))):
            self.uyari.setText("YouTube bu videonun ayrıntısını biraz sonra gösterir. " + str(r.get("analytics_not") or ""))
            self.uyari.show()
        gunluk = [max(0, x.get("izlenme") or 0) for x in (r.get("gunluk") or [])][-28:]
        self.gun_baslik.setVisible(bool(gunluk))
        self.gun.setVisible(bool(gunluk))
        self.gun.ata(gunluk)

    def _perf_yaz(self):
        vs = (self.perf or {}).get("videolar") or []
        sec = next((x for x in vs if str(x.get("id")) == str(self.video.get("id"))), None)
        seri = [max(0, s.get("artis") or 0) for s in (sec or {}).get("saatlik") or []][-48:]
        self.saat.setVisible(bool(seri))
        self.saat_bos.setVisible(not seri)
        self.saat.ata(seri)

    def _klasor_ac(self):
        y = self.video.get("yerel_yol")
        if y:
            D.dosya_ac(Path(str(y)).parent)

    def birak(self):
        self._token += 1
        self.oyn.birak()

    def hideEvent(self, e):
        self.oyn.birak()
        super().hideEvent(e)
