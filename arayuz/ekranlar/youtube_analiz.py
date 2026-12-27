"""YouTube Analiz sekmesi (tasarım v4.6): 'Aboneler hangi videodan geldi' sıralı liste + toplam abone artışı + payları.
AnalizSayfasi: videolari_ata(liste) · gorunur_ata(bool) (görünürken ilk kez / dönem değişince okur; gizliyken ağa çıkmaz) · sinyaller: video_ac(dict), izin_ver().
Ağ çağrısı iş parçacığında; çizim yalnız veri değişince."""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from arayuz import depo_f2 as D
from arayuz import depo_youtube as Y
from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import duz_bolum as _duz_bolum
from arayuz.ortak.bilesenler import Segment
from arayuz.ortak.bilesenler2 import BosDurum, HataPaneli, Iskelet, KisaEtiket, etiket

DONEMLER = [("Son 7 gün", 7), ("28 gün", 28), ("Tümü", 365)]
YETKI_IZLERI = ("yetki", "izin", "scope", "403", "forbidden", "insufficient", "permission")


class _Cubuk(QWidget):
    """İnce yatay oran çubuğu (0-1)."""
    def __init__(self, renk=T.SARI, yukseklik=8):
        super().__init__()
        self.oran, self.renk = 0.0, renk
        self.setFixedHeight(yukseklik)
        self.setMinimumWidth(40)

    def ata(self, oran):
        if abs(oran - self.oran) > 1e-6:
            self.oran = max(0.0, min(1.0, oran))
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.YUKSELTILMIS))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        if self.oran > 0:
            p.setBrush(QColor(self.renk))
            p.drawRoundedRect(QRectF(0, 0, max(r.height(), r.width() * self.oran), r.height()), r.height() / 2, r.height() / 2)


class AboneGrafik(QWidget):
    """Günlük abone artışı (yeşil, yukarı) ve kaybı (bordo, aşağı). Veri değişmedikçe ve gizliyken çizilmez."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(150)
        self._g: list = []
        self._imza = None
        self.setAccessibleName("Günlük abone artışı ve kaybı")

    def ata(self, gunluk: list):
        imza = tuple((x.get("gun"), x.get("abone_kazanc"), x.get("abone_kayip")) for x in gunluk)
        if imza == self._imza:
            return
        self._imza, self._g = imza, list(gunluk)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        taban = h * 0.62
        p.setPen(QColor(T.CIZGI))
        p.drawLine(0, int(taban), w, int(taban))
        if not self._g:
            return
        ust = max((x.get("abone_kazanc") or 0) for x in self._g) or 1
        alt = max((x.get("abone_kayip") or 0) for x in self._g) or 1
        adim = w / len(self._g)
        p.setPen(Qt.NoPen)
        for i, x in enumerate(self._g):
            kz, ky = x.get("abone_kazanc") or 0, x.get("abone_kayip") or 0
            p.setBrush(QColor(T.CANLI))
            bh = (taban - 16) * kz / ust
            p.drawRoundedRect(QRectF(i * adim + 1, taban - bh, max(2.0, adim - 2), max(bh, 0)), 2, 2)
            p.setBrush(QColor(T.HATA_CERCEVE))
            bh = (h - taban - 18) * ky / alt
            p.drawRoundedRect(QRectF(i * adim + 1, taban, max(2.0, adim - 2), max(bh, 0)), 2, 2)
        p.setPen(QColor(T.YAZI2))
        p.setFont(T.tip("kucuk"))
        p.drawText(QRectF(0, h - 16, 120, 16), Qt.AlignLeft | Qt.AlignVCenter, f"{len(self._g)} gün önce")
        p.drawText(QRectF(w - 120, h - 16, 120, 16), Qt.AlignRight | Qt.AlignVCenter, "bugün")
        p.drawText(QRectF(0, 0, w, 14), Qt.AlignRight | Qt.AlignVCenter, f"en çok +{ust} / gün")


class SaglikKarti(QWidget):
    """Kanal sağlığı (gizli engel BELİRTİLERİ, D19): her kontrol bir satır (renkli nokta + ad + ayrıntı) + elle kontrol notları.
    Pasif kart: bildirim/uyarı göndermez. ata(dict) yalnız veri değişince yeniden kurar."""
    RENK = {"iyi": "CANLI", "belirti": "UYARI", "yetersiz": "YAZI2"}
    BASLIK = {"iyi": "Belirti yok", "belirti": "Dikkat: belirti var", "yetersiz": "Ölçmek için veri az"}

    def __init__(self):
        super().__init__()
        self._imza = None
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.setAccessibleName("Kanal sağlığı")

    def ata(self, d: dict):
        imza = repr((d.get("durum"), d.get("kontroller"), d.get("hata")))
        if imza == self._imza:
            return
        self._imza = imza
        while self.v.count():
            w = self.v.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        if d.get("hata") and not d.get("son_tam_gun"):
            self.v.addWidget(etiket("Sağlık bilgisi alınamadı", "govde_k", T.YAZI2))
            self.v.addWidget(etiket(f"YouTube yanıt vermedi ({d['hata']}). Biraz sonra tekrar dene.", "kucuk", T.YAZI2, kelime=True))
            return
        durum = d.get("durum") or "yetersiz"
        self.v.addWidget(etiket(self.BASLIK.get(durum, ""), "govde_k", getattr(T, self.RENK.get(durum, "YAZI2"))))
        for k in d.get("kontroller") or []:
            satir = QWidget()
            h = QHBoxLayout(satir)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            nokta = QLabel("●")
            nokta.setStyleSheet(f"color:{getattr(T, self.RENK.get(k.get('durum'), 'YAZI2'))}; background:transparent;")
            nokta.setAlignment(Qt.AlignTop)
            h.addWidget(nokta)
            m = etiket(f"{k.get('ad', '')}: {k.get('ayrinti', '')}", "kucuk", T.YAZI, kelime=True)
            h.addWidget(m, 1)
            self.v.addWidget(satir)
        for e in d.get("elle") or []:
            self.v.addWidget(etiket("Elle bak: " + e, "kucuk", T.YAZI2, kelime=True))
        if d.get("not"):
            self.v.addWidget(etiket(d["not"], "kucuk", T.YAZI2, kelime=True))


class _AboneSatiri(QFrame):
    ac = Signal()

    def __init__(self, sira, satir: dict, oran, video: dict):
        super().__init__()
        self.setObjectName("AboneSatiri")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMinimumHeight(64)
        self.setAccessibleName(f"{sira}. {satir.get('baslik') or 'Video'}, {satir.get('abone_kazanc', 0)} abone")
        self.setStyleSheet(f"QFrame#AboneSatiri {{ background:transparent; border:none; border-bottom:1px solid {T.CIZGI}; }}"
                           f"QFrame#AboneSatiri:hover {{ background:{T.HOVER}; }} QFrame#AboneSatiri:focus {{ border:2px solid {T.SARI}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 6, 10, 6)
        h.setSpacing(12)
        no = etiket(str(sira), "mono", T.YAZI2)
        no.setFixedWidth(22)
        h.addWidget(no)
        from arayuz.ekranlar.youtube_kanal import KapakKutusu
        kapak = KapakKutusu({**video, "id": video.get("id") or satir.get("video_id")}, rozet=False)
        kapak.setFixedSize(34, 60)
        kapak.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        h.addWidget(kapak)
        orta = QVBoxLayout()
        orta.setSpacing(4)
        b = KisaEtiket(satir.get("baslik") or "(başlıksız)")
        b.setStyleSheet(f"{T.tip_qss('govde_k')} color:{T.YAZI}; background:transparent;")
        b.setToolTip(satir.get("baslik") or "")
        self.cubuk = _Cubuk()
        self.cubuk.ata(oran)
        orta.addWidget(b)
        orta.addWidget(self.cubuk)
        h.addLayout(orta, 1)
        kz = satir.get("abone_kazanc") or 0
        a = QLabel(f"+{kz}")
        a.setStyleSheet(f"{T.tip_qss('mono')} font-weight:600; color:{T.CANLI if kz else T.YAZI2}; background:transparent;")
        a.setToolTip("Bu videodan gelen abone")
        h.addWidget(a)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ac.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.ac.emit()
        else:
            super().keyPressEvent(e)


class AnalizSayfasi(QWidget):
    video_ac = Signal(dict)
    izin_ver = Signal()

    def __init__(self):
        super().__init__()
        self.videolar: dict = {}
        self._gun = 7
        self._gorunur = False
        self._okunan = None             # (gun, zaman)
        self._okuyor = False
        self._veri: dict | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        ust = QHBoxLayout()
        self.donem = Segment([d[0] for d in DONEMLER], 0)
        self.donem.secildi.connect(self._donem)
        ust.addWidget(self.donem)
        ust.addStretch(1)
        self.guncel = etiket("", "kucuk", T.YAZI2)
        ust.addWidget(self.guncel)
        v.addLayout(ust)
        self.yuk = Iskelet(None, 160)
        self.yuk.hide()
        v.addWidget(self.yuk)
        self.durum_yer = QVBoxLayout()
        v.addLayout(self.durum_yer)
        self.govde = QWidget()
        self.govde_l = QHBoxLayout(self.govde)
        self.govde_l.setContentsMargins(0, 0, 0, 0)
        self.govde_l.setSpacing(16)
        # sol: liste
        self.sol = QFrame()
        _duz_bolum(self.sol)
        sl = QVBoxLayout(self.sol)
        sl.setContentsMargins(16, 14, 16, 12)
        sl.setSpacing(6)
        sl.addWidget(etiket("ABONELER HANGİ VİDEODAN GELDİ", "kucuk", T.YAZI2))
        self.liste_yer = QVBoxLayout()
        self.liste_yer.setSpacing(0)
        sl.addLayout(self.liste_yer)
        sl.addWidget(etiket("En çok abone getiren videolar yukarıda. Sonraki videonu bunlara benzetebilirsin.", "kucuk", T.YAZI2, kelime=True))
        # sağ: toplam + paylar
        self.sag = QFrame()
        _duz_bolum(self.sag)
        sg = QVBoxLayout(self.sag)
        sg.setContentsMargins(16, 14, 16, 14)
        sg.setSpacing(8)
        sg.addWidget(etiket("TOPLAM ABONE ARTIŞI", "kucuk", T.YAZI2))
        self.toplam = etiket("+0", "sayi_xl", T.CANLI)
        sg.addWidget(self.toplam)
        self.toplam_alt = etiket("", "kucuk", T.YAZI2, kelime=True)
        sg.addWidget(self.toplam_alt)
        sg.addSpacing(6)
        sg.addWidget(etiket("VİDEO BAŞINA PAY", "kucuk", T.YAZI2))
        self.pay_yer = QVBoxLayout()
        self.pay_yer.setSpacing(8)
        sg.addLayout(self.pay_yer)
        sg.addSpacing(6)
        sg.addWidget(etiket("TRAFİK KAYNAKLARI", "kucuk", T.YAZI2))
        from arayuz.ekranlar.youtube_detay import TrafikCubuklari
        self.trafik = TrafikCubuklari()
        sg.addWidget(self.trafik)
        self.trafik_bos = etiket("Trafik bilgisi henüz yok. YouTube birkaç gün sonra gösterir.", "kucuk", T.YAZI2, kelime=True)
        sg.addWidget(self.trafik_bos)
        sg.addSpacing(6)
        sg.addWidget(etiket("GÜNLÜK ABONE ARTIŞI / KAYBI", "kucuk", T.YAZI2))
        self.grafik = AboneGrafik()
        sg.addWidget(self.grafik)
        self.veri_notu = etiket("", "kucuk", T.YAZI2, kelime=True)
        sg.addWidget(self.veri_notu)
        sg.addStretch(1)
        self.govde_l.addWidget(self.sol, 3)
        self.govde_l.addWidget(self.sag, 2)
        v.addWidget(self.govde)
        self.govde.hide()
        # kanal sağlığı: abone listesinden BAĞIMSIZ (abone yokken ya da liste hata verince de görünür)
        self.saglik_kutu = QFrame()
        _duz_bolum(self.saglik_kutu)
        sk = QVBoxLayout(self.saglik_kutu)
        sk.setContentsMargins(16, 14, 16, 14)
        sk.setSpacing(8)
        sk.addWidget(etiket("KANAL SAĞLIĞI (SON 8 HAFTA)", "kucuk", T.YAZI2))
        self.saglik = SaglikKarti()
        sk.addWidget(self.saglik)
        v.addWidget(self.saglik_kutu)
        self.saglik_kutu.hide()
        self._dar = None
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)

    # ------------------------------------------------------------ dış
    def videolari_ata(self, liste):
        self.videolar = {str(x.get("id")): x for x in liste or []}

    def gorunur_ata(self, g: bool):
        self._gorunur = bool(g)
        if g:
            eski = self._okunan is None or time.time() - self._okunan[1] > 600 or self._okunan[0] != self._gun
            if eski:
                self.oku()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        dar = self.width() < 860
        if dar != self._dar:
            self._dar = dar
            self.govde_l.setDirection(QHBoxLayout.TopToBottom if dar else QHBoxLayout.LeftToRight)

    # ------------------------------------------------------------ okuma
    def _donem(self, i):
        self._gun = DONEMLER[i][1]
        self.oku()

    def oku(self, yenile=False):
        if self._okuyor or not self._gorunur:
            return
        self._okuyor = True
        gun = self._gun
        if not self._veri:
            self.yuk.show()
        D.arka(Y.abone_kaynaklari, gun, yenile, ok=lambda r: self._geldi(gun, r), hata=self._hata)
        D.arka(Y.kanal_analiz, min(gun, 90), yenile, ok=lambda r: self._analiz_geldi(gun, r), hata=lambda e: None)
        D.arka(Y.kanal_saglik, yenile, ok=self._saglik_geldi, hata=lambda e: None)    # sabit 56 gün, dönemden bağımsız

    def _temizle(self, l):
        while l.count():
            w = l.takeAt(0).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _hata(self, e):
        self._okuyor = False
        self.yuk.hide()
        self._durum_goster(hata=D.hata_metni(e))

    def _geldi(self, gun, r):
        self._okuyor = False
        self.yuk.hide()
        self._okunan = (gun, time.time())
        if gun != self._gun:                    # dönem bu arada değişti
            self.oku()
            return
        self._veri = r
        liste = list(r.get("liste") or [])
        hata = (r.get("hata") or "") + " " + (r.get("not") or "")
        self.guncel.setText(Y.guncelleme_notu(r))
        if not liste and r.get("hata"):
            self._durum_goster(hata=hata, yetki=any(i in hata.lower() for i in YETKI_IZLERI))
            return
        self._temizle(self.durum_yer)
        if not liste:
            self.govde.hide()
            self.durum_yer.addWidget(BosDurum("users", "Henüz abone getiren video yok.", "Bir video abone getirince burada sıralanır. YouTube bu sayıları birkaç gün gecikmeyle verir."))
            return
        self.govde.show()
        self._temizle(self.liste_yer)
        en = max((x.get("abone_kazanc") or 0) for x in liste) or 1
        for i, x in enumerate(liste, 1):
            vid = self.videolar.get(str(x.get("video_id")), {"id": x.get("video_id"), "baslik": x.get("baslik"), "url": x.get("url")})
            s = _AboneSatiri(i, x, (x.get("abone_kazanc") or 0) / en, vid)
            s.ac.connect(lambda vid=vid: self.video_ac.emit(vid))
            self.liste_yer.addWidget(s)
        toplam = r.get("toplam_kazanc")
        if toplam is None:
            toplam = sum(x.get("abone_kazanc") or 0 for x in liste)
        self.toplam.setText(f"+{Y.sayi(toplam)}")
        self.toplam_alt.setText(f"Son {self._gun} gün" if self._gun < 365 else "Tüm zamanlar")
        self._temizle(self.pay_yer)
        for x in liste[:5]:
            kz = x.get("abone_kazanc") or 0
            oran = kz / max(toplam, 1)
            satir = QWidget()
            sh = QHBoxLayout(satir)
            sh.setContentsMargins(0, 0, 0, 0)
            sh.setSpacing(8)
            b = KisaEtiket(x.get("baslik") or "(başlıksız)")
            b.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.YAZI}; background:transparent;")
            sh.addWidget(b, 3)
            c = _Cubuk(T.CANLI, 6)
            c.ata(oran)
            sh.addWidget(c, 2)
            y = QLabel(f"%{round(oran * 100)}")
            y.setStyleSheet(f"{T.tip_qss('mono')} color:{T.YAZI2}; background:transparent;")
            y.setFixedWidth(40)
            sh.addWidget(y)
            self.pay_yer.addWidget(satir)

    def _analiz_geldi(self, gun, r):
        if gun != self._gun or not isinstance(r, dict):
            return
        trafik = list(r.get("trafik") or [])
        self.trafik.setVisible(bool(trafik))
        self.trafik_bos.setVisible(not trafik)
        if trafik:
            self.trafik.ata(trafik)
        if self.isVisible():
            self.grafik.ata(list(r.get("gunluk") or []))
        else:
            self._bekleyen_gunluk = list(r.get("gunluk") or [])
        gun_s = r.get("son_veri_gunu")
        self.veri_notu.setText((f"Veriler {gun_s}'ne kadar (YouTube birkaç gün gecikmeli verir)." if gun_s else "YouTube birkaç gün gecikmeli veri verir.")
                               + (" " + str(r["analytics_not"]) if r.get("analytics_not") else ""))

    def _saglik_geldi(self, r):
        if isinstance(r, dict):
            self.saglik.ata(r)
            self.saglik_kutu.show()

    def showEvent(self, e):
        super().showEvent(e)
        b = getattr(self, "_bekleyen_gunluk", None)
        if b is not None:
            self._bekleyen_gunluk = None
            self.grafik.ata(b)

    def _durum_goster(self, hata="", yetki=False):
        self._temizle(self.durum_yer)
        self.govde.hide()
        if yetki:
            self.durum_yer.addWidget(BosDurum("shield-alert", "Abone ve trafik bilgisi için ek izin gerekir.", "YouTube'a yeniden bağlanıp izni ver; videolarına dokunulmaz.", ("İzni ver", lambda: self.izin_ver.emit())))
        else:
            self.durum_yer.addWidget(HataPaneli("Analiz alınamadı.", "İnternetini kontrol edip tekrar dene.", [("Tekrar dene", lambda: self.oku(True))]))
