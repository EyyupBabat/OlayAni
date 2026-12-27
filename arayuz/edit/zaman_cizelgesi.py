"""Edit Konsolu zaman çizelgesi. Eksen = KAYNAK saniyesi (proje zamanları kaynak saniyesidir).
İzler: cetvel · Video (kare şeridi, tembel) · Kadraj (anahtar kareler) · Ses (dalga + azalma eğrisi) · Altyazı · Yazı · Yorumlar ·
Bölümler (Kanca / Ana akış / Son: kenarları sürüklenir = kaynak penceresi). Görünmezken çizilmez; kareler yalnız görünen aralık için üretilir."""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollBar, QSizePolicy, QSlider, QVBoxLayout, QWidget

from arayuz.edit.edit_depo import KARE_ADIMLARI, ik, sure_yaz
from arayuz.edit.komutlar import Islemler
from arayuz.ortak import tema as T
from olayani.medya import edit_proje as ep, yorum_anim as ya

ETIKET_EN = 78
MIN_SURE = 0.2
KENAR = 6
BOLUM_AD = ("KANCA", "ANA AKIŞ", "SON")
BOLUM_ANAHTAR = ("kanca", "ana", "son")
BOLUM_RENK = ("iz_kanca", "iz_ana", "iz_son")      # tema belirteç adları (çizerken tok() okunur)
IZLER = ("cetvel", "video", "kadraj", "ses", "altyazi", "yazi", "yorum", "kanca", "ana", "son")
TABAN_YUKSEKLIK = {"cetvel": 18, "video": 46, "kadraj": 14, "ses": 30, "altyazi": 20, "yazi": 20, "yorum": 20, "kanca": 20, "ana": 20, "son": 20}
EN_AZ_IZ = {"video": 28, "kadraj": 12, "ses": 22}          # öteki izler hiçbir zaman 20 px'ten ince çizilmez (sığmazsa çizelge dikey kayar)
IZ_AD = {"video": "Video", "kadraj": "Kadraj", "ses": "Ses", "altyazi": "Altyazı", "yazi": "Yazı", "yorum": "Yorumlar", "kanca": "Kanca", "ana": "Ana akış", "son": "Son"}
BOSLUK = 1
EN_COK_PX = 180.0


_klipler = Islemler.klipler


class _Tuval(QWidget):
    def __init__(self, ust):
        super().__init__(ust)
        self.u = ust
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, e):
        self.u._ciz(self)

    def mousePressEvent(self, e):
        self.u._bas(e.position(), e)

    def mouseMoveEvent(self, e):
        self.u._gez(e.position(), e)

    def mouseReleaseEvent(self, e):
        self.u._birak(e.position())

    def wheelEvent(self, e):
        self.u._tekerlek(e)

    def resizeEvent(self, e):
        self.u._boyut_degisti()


class ZamanCizelgesi(QFrame):
    ara = Signal(float)
    secildi = Signal(str, int)
    kare_istendi = Signal()
    bolum_ekle = Signal(int)           # boş bölüm izindeki "+ Ekle" hapına tıklandı (0 kanca, 1 ana, 2 son)

    def _tema_sinyali(self, *_):
        self.tuval.update()

    def __init__(self, depo, parent=None):
        super().__init__(parent)
        self.depo = depo
        self.setObjectName("CizelgeKart")
        self.setStyleSheet(f"QFrame#CizelgeKart {{ background:{T.tok('yuzey1')}; border:none; border-top:1px solid {T.tok('ayrac')}; }}")
        T.temaDegisti.connect(self._tema_sinyali)
        self.pxs = 10.0
        self.ofs = 0.0
        self.t = 0.0
        self.secim = ("", -1)
        self.serbest = False
        self.oynuyor = False
        self._mod = None
        self._ilk = None
        self._ustunde = None
        self._kareler = OrderedDict()
        self._sigdir = True
        self.voff = 0
        self._toplam_h = 0
        kok = QVBoxLayout(self)
        kok.setContentsMargins(8, 6, 8, 6)
        kok.setSpacing(4)
        # üst satır: yakınlaştırma + uyarı
        ust = QHBoxLayout()
        ust.setSpacing(6)
        et = QLabel("ZAMAN ÇİZELGESİ")
        et.setStyleSheet(f"{T.tip_qss('mikro')} color:{T.tok('metin3')};")
        ust.addWidget(et)
        self.toplam = QLabel("")
        self.toplam.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
        self.toplam.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.toplam.setMinimumWidth(40)
        ust.addWidget(self.toplam, 1)
        self.b_don = QPushButton("Oynatma çizgisine dön")
        self.b_don.setCursor(Qt.PointingHandCursor)
        self.b_don.setFixedHeight(26)
        self.b_don.setStyleSheet(f"QPushButton {{ background:{T.rgba('vurgu', .14)}; color:{T.tok('vurgu_metin')}; border:1px solid {T.tok('vurgu')}; border-radius:13px; padding:0 12px; font-weight:600; }}")
        self.b_don.clicked.connect(self.cizgiye_don)
        self.b_don.hide()
        ust.addWidget(self.b_don)
        self.b_uzak = self._kucuk_dugme("zoom-out", "Uzaklaştır")
        self.b_yakin = self._kucuk_dugme("zoom-in", "Yakınlaştır")
        self.kay = QSlider(Qt.Horizontal)
        self.kay.setRange(0, 100)
        self.kay.setFixedWidth(120)
        self.kay.setToolTip("Yakınlaştır")
        self.kay.setAccessibleName("Zaman çizelgesi yakınlaştırma")
        self.kay.valueChanged.connect(self._kaydirici)
        self.b_uzak.clicked.connect(lambda: self.kay.setValue(self.kay.value() - 10))
        self.b_yakin.clicked.connect(lambda: self.kay.setValue(self.kay.value() + 10))
        ust.addWidget(self.b_uzak)
        ust.addWidget(self.kay)
        ust.addWidget(self.b_yakin)
        kok.addLayout(ust)
        self.tuval = _Tuval(self)
        gov = QHBoxLayout()
        gov.setSpacing(2)
        gov.addWidget(self.tuval, 1)
        self.dikey = QScrollBar(Qt.Vertical)
        self.dikey.setFixedWidth(10)
        self.dikey.valueChanged.connect(self._dikey_kaydi)
        self.dikey.hide()
        gov.addWidget(self.dikey)
        kok.addLayout(gov, 1)
        self.yatay = QScrollBar(Qt.Horizontal)
        self.yatay.setFixedHeight(10)
        self.yatay.valueChanged.connect(self._yatay_kaydi)
        kok.addWidget(self.yatay)
        self._kare_zamani = QTimer(self)
        self._kare_zamani.setSingleShot(True)
        self._kare_zamani.setInterval(150)
        self._kare_zamani.timeout.connect(self._kare_iste)
        depo.degisti.connect(self._proje_degisti)
        depo.kareler_hazir.connect(self.tuval.update)
        depo.dalga_hazir.connect(self.tuval.update)

    def _kucuk_dugme(self, ad, ipucu):
        b = QPushButton()
        b.setIcon(ik(ad, 16, T.tok('metin2')))
        b.setFixedSize(26, 26)
        b.setToolTip(ipucu)
        b.setAccessibleName(ipucu)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        b.setStyleSheet(f"QPushButton {{ background:transparent; border:none; border-radius:6px; }} QPushButton:hover {{ background:{T.tok('yuzey3')}; }}")
        return b

    # ------------------------------------------------------------ geometri
    def _p(self):
        return self.depo.proje

    def _sure(self):
        return max(1.0, self.depo.sure)

    def _icerik_en(self):
        return max(50.0, self.tuval.width() - ETIKET_EN - 8)

    def _fit_pxs(self):
        return self._icerik_en() / self._sure()

    def _en_cok_pxs(self):
        """En yakın görünüm: 180 px/sn, ama kısa kliplerde de en az 4 kat yakınlaşılabilsin."""
        return max(EN_COK_PX, self._fit_pxs() * 4)

    def _x(self, t):
        return ETIKET_EN + (t - self.ofs) * self.pxs

    def _t(self, x):
        return (x - ETIKET_EN) / self.pxs + self.ofs

    def _gorunen(self):
        return self.ofs, self.ofs + self._icerik_en() / self.pxs

    def _yorum_seritler(self, pr):
        """Yorum bloklarını çakışmayacak şekilde 1-3 şeride diz -> ([şerit indeksi], şerit sayısı)."""
        biter, sira = [], []
        for a, b in self._yorum_araliklari(pr):
            for i, e in enumerate(biter):
                if a >= e + 0.02:
                    biter[i] = b
                    sira.append(i)
                    break
            else:
                if len(biter) < 3:
                    biter.append(b)
                    sira.append(len(biter) - 1)
                else:
                    sira.append(2)
                    biter[2] = max(biter[2], b)
        return sira, max(1, len(biter))

    def _satirlar(self):
        pr = self._p()
        n = self._yorum_seritler(pr)[1] if pr is not None else 1
        h = self.tuval.height() - 4
        taban = sum(TABAN_YUKSEKLIK.values()) + 13 * (n - 1) + BOSLUK * (len(IZLER) - 1)
        iz_taban = taban - TABAN_YUKSEKLIK["cetvel"] - BOSLUK * (len(IZLER) - 1)          # ölçeklenen izlerin toplamı
        bos = 2 + 18 + BOSLUK * (len(IZLER) - 1)                                        # cetvel + boşluklar ölçeklenmez
        f = max(0.3, min(1.5, (h - bos - 2) / iz_taban))
        sat, y = {}, 2.0
        for iz in IZLER:
            if iz == "cetvel":
                sat[iz] = QRectF(0, 2, self.tuval.width(), 18)
                y = 2 + 18 + BOSLUK
                continue
            yy = max(float(EN_AZ_IZ.get(iz, 20)), TABAN_YUKSEKLIK[iz] * f) + ((n - 1) * 13.0 if iz == "yorum" else 0.0)
            sat[iz] = QRectF(0, y - self.voff, self.tuval.width(), yy)
            y += yy + BOSLUK
        self._toplam_h = y
        return sat

    def dogal_yukseklik(self):
        """Tüm izlerin kesilmeden sığdığı toplam çizelge yüksekliği (başlık satırı + iz satırları)."""
        pr = self._p()
        n = self._yorum_seritler(pr)[1] if pr is not None else 1
        taban = sum(TABAN_YUKSEKLIK.values()) + 13 * (n - 1) + BOSLUK * (len(IZLER) - 1)
        cerceve = max(0, self.minimumSizeHint().height() - self.tuval.minimumHeight())          # başlık satırı + boşluklar (anlık yüksekliğe bağlı değil)
        return int(cerceve + taban + 8)

    def _dikey_guncelle(self):
        self._satirlar()
        fazla = int(max(0, self._toplam_h - self.tuval.height() + 4))
        self.voff = min(self.voff, fazla)
        self.dikey.blockSignals(True)
        self.dikey.setRange(0, fazla)
        self.dikey.setPageStep(max(1, self.tuval.height()))
        self.dikey.setValue(int(self.voff))
        self.dikey.blockSignals(False)
        self.dikey.setVisible(fazla > 0)

    def _dikey_kaydi(self, v):
        self.voff = v
        self.tuval.update()

    def _boyut_degisti(self):
        if self.depo.proje is None:
            return
        self._dikey_guncelle()
        if self._sigdir:
            self.pxs = self._fit_pxs()
            self.ofs = 0.0
        self._sinirla()
        self._yatay_guncelle()
        self._kare_zamani.start()

    def _sinirla(self):
        fit = self._fit_pxs()
        self.pxs = min(max(self.pxs, fit), self._en_cok_pxs())
        g = self._icerik_en() / self.pxs
        self.ofs = min(max(0.0, self.ofs), max(0.0, self._sure() - g))

    def _yatay_guncelle(self):
        g = self._icerik_en() / self.pxs
        self.yatay.blockSignals(True)
        self.yatay.setRange(0, max(0, int((self._sure() - g) * 100)))
        self.yatay.setPageStep(int(g * 100))
        self.yatay.setValue(int(self.ofs * 100))
        self.yatay.setVisible(self._sure() - g > 0.05)
        self.yatay.blockSignals(False)
        fit = self._fit_pxs()
        oran = (self.pxs / fit - 1) / (self._en_cok_pxs() / fit - 1)
        self.kay.blockSignals(True)
        self.kay.setValue(int(round(100 * max(0.0, min(1.0, oran)))))
        self.kay.blockSignals(False)

    def _yatay_kaydi(self, v):
        self.ofs = v / 100.0
        self.serbest = True
        self._sigdir = False
        self._don_dugmesi()
        self.tuval.update()
        self._kare_zamani.start()

    def _kaydirici(self, v):
        fit = self._fit_pxs()
        hedef = fit * (1 + (self._en_cok_pxs() / fit - 1) * v / 100.0)
        self._yakinlastir(hedef, ETIKET_EN + self._icerik_en() / 2)

    def _yakinlastir(self, yeni, odak_x):
        odak_t = self._t(odak_x)
        self.pxs = yeni
        self._sigdir = abs(yeni - self._fit_pxs()) < 1e-6
        self.ofs = odak_t - (odak_x - ETIKET_EN) / self.pxs
        self._sinirla()
        self._yatay_guncelle()
        self.tuval.update()
        self._kare_zamani.start()

    def _tekerlek(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self._yakinlastir(self.pxs * (1.2 if e.angleDelta().y() > 0 else 1 / 1.2), e.position().x())
            return
        if self.dikey.isVisible() and (e.position().x() < ETIKET_EN or self._icerik_en() / self.pxs >= self._sure() - 0.01 or e.modifiers() & Qt.AltModifier):
            self.dikey.setValue(self.dikey.value() - int(e.angleDelta().y() / 120.0 * 24))
            return
        d = e.angleDelta().x() or e.angleDelta().y()
        self.ofs -= (d / 120.0) * (self._icerik_en() / self.pxs) / 6
        self.serbest = True
        self._sigdir = False
        self._sinirla()
        self._yatay_guncelle()
        self._don_dugmesi()
        self.tuval.update()
        self._kare_zamani.start()

    def _don_dugmesi(self):
        a, b = self._gorunen()
        self.b_don.setVisible(self.serbest and not (a <= self.t <= b))

    def cizgiye_don(self):
        self.serbest = False
        self._ortala(self.t)
        self.b_don.hide()

    def _ortala(self, t):
        a, b = self._gorunen()
        if not (a <= t <= b):
            self.ofs = t - (b - a) * 0.25
            self._sinirla()
            self._yatay_guncelle()
            self._kare_zamani.start()

    # ------------------------------------------------------------ dış arayüz
    def konum_ata(self, t):
        self.t = t
        if not self.serbest:
            a, b = self._gorunen()
            if not (a + 0.02 * (b - a) <= t <= b):
                self._ortala(t)
        self._don_dugmesi()
        self.tuval.update()

    def sec(self, tur, idx):
        self.secim = (tur, idx)
        self.tuval.update()
        self.secildi.emit(tur, idx)

    def _proje_degisti(self):
        p = self._p()
        if p is None:
            return
        # seçim hâlâ geçerli mi
        tur, i = self.secim
        n = self._sayilar(p)
        if tur and (i < 0 or i >= n.get(tur, 0)):
            self.secim = ("", -1)
            self.secildi.emit("", -1)
        self._boyut_degisti()
        self._toplam_yaz()
        self.tuval.update()

    @staticmethod
    def _sayilar(p):
        return {"bolum": 3, "klip": len(_klipler(p)), "kesilen": len(p["bolumler"]["ana"].get("kesilenler") or []), "kadraj": len(p["kirpma"]["kareler"]),
                "altyazi": len(p["altyazi"]["parcalar"]), "yazi": len(p["yazilar"]), "yorum": len(p["yorumlar"]["ogeler"]), "ses": 1}

    def _toplam_yaz(self):
        p = self._p()
        s = ep.toplam_sure(p)
        m = f"   Toplam {sure_yaz(s)} · Short sınırı 3 dk"
        if s > 45.0 or (0 < s < 20.0):
            m += f"  ·  Video {s:.0f} sn; hedef 20-45 sn (öneri)"
        self.toplam.setToolTip(m.strip())
        self.toplam.setText(m)
        self.toplam.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('uyari') if (s > 45.0 or s < 20.0) else T.tok('metin2')};")

    def ilk_kur(self):
        self.pxs = self._fit_pxs()
        self._sigdir = True
        self._yatay_guncelle()
        self._toplam_yaz()
        self.depo.dalga_iste()
        self._kare_zamani.start()

    # ------------------------------------------------------------ kare şeridi (tembel)
    def _adim(self):
        for a in KARE_ADIMLARI:
            if a * self.pxs >= 70:
                return a
        return KARE_ADIMLARI[-1]

    def _kare_iste(self):
        if self.depo.proje is None or not self.isVisible():
            return
        a, b = self._gorunen()
        adim = self._adim()
        self.depo.kare_iste(adim, int(a / adim) - 1, int(b / adim) + 1)

    def _kare(self, adim, i):
        k = (adim, i)
        if k in self._kareler:
            self._kareler.move_to_end(k)
            return self._kareler[k]
        im = self.depo.kare_goruntusu(adim, i)
        if im is not None:
            self._kareler[k] = im
            while len(self._kareler) > 300:
                self._kareler.popitem(last=False)
        return im

    # ------------------------------------------------------------ çizim
    def _ciz(self, w):
        p0 = self._p()
        if p0 is None or not self.isVisible():
            return
        p = QPainter(w)
        p.setRenderHint(QPainter.Antialiasing)
        try:
            sat = self._satirlar()
            sol, sag = self.ofs, self.ofs + self._icerik_en() / self.pxs
            p.fillRect(w.rect(), QColor(T.tok('yuzey1')))
            fm = T.font(11, 600)
            p.setFont(fm)
            ust = sat["cetvel"].bottom() + 1
            p.setClipRect(QRectF(0, ust, w.width(), w.height() - ust))
            for iz, r in sat.items():
                if iz == "cetvel":
                    continue
                p.setPen(QColor(T.tok('metin3')))
                p.drawText(QRectF(8, r.top(), ETIKET_EN - 12, r.height()), Qt.AlignVCenter | Qt.AlignLeft, IZ_AD[iz])
                p.fillRect(QRectF(ETIKET_EN, r.top(), w.width() - ETIKET_EN, r.height()), QColor(T.tok('yuzey1') if iz in ("video", "ses") else T.tok('yuzey2')))
            p.setClipRect(QRectF(ETIKET_EN, 0, w.width() - ETIKET_EN, w.height()))
            self._cetvel(p, sat["cetvel"], sol, sag)
            p.setClipRect(QRectF(ETIKET_EN, ust, w.width() - ETIKET_EN, w.height() - ust))
            self._video(p, p0, sat["video"], sol, sag)
            self._kadraj(p, p0, sat["kadraj"])
            self._ses(p, p0, sat["ses"], sol, sag)
            self._chipler(p, p0, sat)
            self._bolumler(p, p0, sat)
            # oynatma çizgisi
            p.setClipRect(QRectF(ETIKET_EN - 8, 0, w.width() - ETIKET_EN + 8, w.height()))
            x = self._x(self.t)
            if ETIKET_EN - 6 <= x <= w.width() + 6:
                p.setPen(QPen(QColor(T.tok('vurgu')), 2))
                p.drawLine(QPointF(x, 0), QPointF(x, w.height()))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T.tok('vurgu')))
                p.drawPolygon(QPolygonF([QPointF(x - 6, 0), QPointF(x + 6, 0), QPointF(x, 10)]))
        finally:
            p.end()

    def _cetvel(self, p, r, sol, sag):
        p.setPen(QColor(T.tok('metin3')))
        p.setFont(T.font(10, 500, mono=True))
        adim = next((a for a in (0.5, 1, 2, 5, 10, 15, 30, 60) if a * self.pxs >= 64), 60)
        t = int(sol / adim) * adim
        while t <= sag + adim:
            x = self._x(t)
            p.setPen(QColor(T.tok('ayrac_guclu')))
            p.drawLine(QPointF(x, r.bottom() - 7), QPointF(x, r.bottom()))
            p.setPen(QColor(T.tok('metin3')))
            yazi = sure_yaz(t, adim < 1)
            gen = p.fontMetrics().horizontalAdvance(yazi)
            sol_x = x + 3
            if sol_x + gen > r.right() - 2:                    # sağ kenarda yarım kalmasın: çizginin soluna yaz
                sol_x = x - 3 - gen
            if abs((sol_x + gen / 2) - self._x(self.t)) < gen / 2 + 8:        # oynatma çizgisinin üçgeni etiketi örtmesin
                t += adim
                continue
            p.drawText(QPointF(sol_x, r.bottom() - 6), yazi)
            t += adim

    def _video(self, p, pr, r, sol, sag):
        adim = self._adim()
        gen = adim * self.pxs
        i0 = max(0, int(sol / adim) - 1)
        i1 = int(min(sag, self._sure()) / adim) + 1
        p.save()
        p.setClipRect(QRectF(max(ETIKET_EN, self._x(0)), r.top(), self._x(self._sure()) - max(ETIKET_EN, self._x(0)), r.height()), Qt.IntersectClip)
        for i in range(i0, i1 + 1):
            x = self._x(i * adim)
            im = self._kare(adim, i)
            hedef = QRectF(x, r.top(), gen, r.height())
            if im is not None:
                p.drawImage(hedef, im)
            else:
                p.fillRect(hedef, QColor(T.tok('yuzey3') if i % 2 else T.tok('yuzey2')))
        # kullanılmayan alanları karart
        kul = self._kullanilan(pr)
        imle = 0.0
        for a, b in kul + [(self._sure(), self._sure())]:
            if a > imle:
                p.fillRect(QRectF(self._x(imle), r.top(), (a - imle) * self.pxs, r.height()), QColor(0, 0, 0, 150))
            imle = max(imle, b)
        # kesilenler
        for a, b in pr["bolumler"]["ana"].get("kesilenler") or []:
            self._tarama(p, QRectF(self._x(a), r.top(), (b - a) * self.pxs, r.height()), T.tok('hata'))
        for a, b in self.depo.bosluklar if pr["bolumler"]["ana"].get("bosluk_kes") else []:
            self._tarama(p, QRectF(self._x(a), r.top(), (b - a) * self.pxs, r.height()), T.tok('uyari'))
        # klipler (seçilebilir)
        for n, (a, b) in enumerate(_klipler(pr)):
            kr = QRectF(self._x(a), r.top() + 0.5, (b - a) * self.pxs, r.height() - 1)
            sec = self.secim == ("klip", n)
            p.setPen(QPen(QColor(T.tok('vurgu_metin') if sec else T.tok('ayrac_guclu')), 2 if sec else 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(kr)
        p.restore()

    def _kullanilan(self, pr):
        b = pr["bolumler"]
        return sorted([(b[k]["bas"], b[k]["bit"]) for k in BOLUM_ANAHTAR if b[k]["bit"] > b[k]["bas"]])

    @staticmethod
    def _tarama(p, r, renk):
        c = QColor(renk)
        c.setAlpha(60)
        p.fillRect(r, c)
        p.save()
        p.setClipRect(r, Qt.IntersectClip)
        p.setPen(QPen(QColor(renk), 1))
        x = r.left() - r.height()
        while x < r.right():
            p.drawLine(QPointF(x, r.bottom()), QPointF(x + r.height(), r.top()))
            x += 7
        p.restore()

    def _kadraj(self, p, pr, r):
        kr = pr["kirpma"]["kareler"]
        p.setPen(QPen(QColor(T.tok('ayrac_guclu')), 1))
        cy = r.center().y()
        if len(kr) > 1:
            p.drawLine(QPointF(self._x(kr[0]["t"]), cy), QPointF(self._x(kr[-1]["t"]), cy))
        for i, k in enumerate(kr):
            x = self._x(k["t"])
            ry = min(6.0, r.height() / 2 - 1)
            sec = self.secim == ("kadraj", i)
            p.setPen(QPen(QColor(T.tok('metin1') if sec else T.tok('zemin')), 1.5 if sec else 1))
            p.setBrush(QColor(T.tok('vurgu_metin')))
            p.drawPolygon(QPolygonF([QPointF(x, cy - ry), QPointF(x + ry, cy), QPointF(x, cy + ry), QPointF(x - ry, cy)]))

    def _ses(self, p, pr, r, sol, sag):
        d = self.depo.dalga
        orta = r.center().y()
        yar = r.height() / 2 - 2
        if d:
            adim = self.depo.dalga_adim
            p.setPen(QPen(QColor(T.tok('metin3') if self.secim[0] != "ses" else T.tok('odak')), 1))
            x0 = max(ETIKET_EN, self._x(0))
            x1 = min(self.tuval.width(), self._x(self._sure()))
            x = x0
            while x < x1:
                a, b = int(self._t(x) / adim), max(int(self._t(x + 1) / adim), int(self._t(x) / adim) + 1)
                tepe = max(d[a:b + 1] or [0.0])
                h = max(1.0, min(1.0, tepe ** 0.6) * yar)
                p.drawLine(QPointF(x, orta - h), QPointF(x, orta + h))
                x += 1.5
        else:
            p.setPen(QColor(T.tok('metin3')))
            p.drawText(QRectF(ETIKET_EN + 8, r.top(), 300, r.height()), Qt.AlignVCenter, "Ses dalgası hazırlanıyor…")
        so = pr["bolumler"]["son"]
        if so["bit"] > so["bas"]:
            p.setPen(QPen(QColor(T.tok('vurgu_metin')), 2))
            seviye = lambda g: orta + yar - g * 2 * yar          # noqa
            if so["ses_modu"] == "azalarak":
                e = min(so["bit"], so["bas"] + max(0.2, so["azalma_sn"]))
                p.drawLine(QPointF(self._x(so["bas"]), seviye(1.0)), QPointF(self._x(e), seviye(0.0)))
                p.drawLine(QPointF(self._x(e), seviye(0.0)), QPointF(self._x(so["bit"]), seviye(0.0)))
            else:
                p.drawLine(QPointF(self._x(so["bas"]), seviye(1.0)), QPointF(self._x(so["bit"]), seviye(1.0)))
            for t, g in ((so["bas"], 1.0), (min(so["bit"], so["bas"] + so["azalma_sn"]), 0.0)) if so["ses_modu"] == "azalarak" else ((so["bas"], 1.0),):
                p.setBrush(QColor(T.tok('vurgu_metin')))
                p.setPen(Qt.NoPen)
                p.drawEllipse(QPointF(self._x(t), seviye(g)), 4, 4)

    def _chip(self, p, r, renk, metin, sec, soluk=False):
        if r.right() < ETIKET_EN or r.left() > self.tuval.width():
            return
        c = QColor(renk)
        c.setAlpha(60 if soluk else 120)
        p.setPen(QPen(QColor(T.tok('vurgu_metin') if sec else renk), 2 if sec else 1))
        p.setBrush(c)
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QColor(T.tok('metin2') if soluk else T.tok('metin1')))
        p.setFont(T.font(10, 500))
        p.drawText(r.adjusted(5, 0, -3, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(p.font()).elidedText(str(metin).replace("\n", " / "), Qt.ElideRight, max(0, int(r.width() - 8))))

    def _chipler(self, p, pr, sat):
        al = pr["altyazi"]
        for i, q in enumerate(al["parcalar"]):
            self._chip(p, self._chip_rect(sat["altyazi"], q["bas"], q["bit"]), T.tok('iz_altyazi'), q["metin"], self.secim == ("altyazi", i), not al["aktif"])
        for i, q in enumerate(pr["yazilar"]):
            self._chip(p, self._chip_rect(sat["yazi"], q["bas"], q["bit"]), T.tok('iz_yazi'), q["metin"], self.secim == ("yazi", i))
        seritler, n = self._yorum_seritler(pr)
        r = sat["yorum"]
        sh = r.height() / n
        for i, (a, b) in enumerate(self._yorum_araliklari(pr)):
            self._chip(p, self._chip_rect(QRectF(r.left(), r.top() + seritler[i] * sh, r.width(), sh), a, b), T.tok('iz_yorum'),
                       pr["yorumlar"]["ogeler"][i].get("metin", ""), self.secim == ("yorum", i), not pr["yorumlar"].get("aktif", True))

    def _chip_rect(self, r, a, b):
        return QRectF(self._x(a), r.top() + 1, max(4.0, (b - a) * self.pxs), r.height() - 2)

    def _yorum_araliklari(self, pr):
        so = pr["bolumler"]["son"]
        out = []
        for o in pr["yorumlar"]["ogeler"]:
            a = so["bas"] + float(o.get("gecikme", 0.0))
            try:
                bt = ya.bitis_sn(o)
            except Exception:       # noqa
                bt = None
            b = so["bas"] + bt if bt is not None else max(so["bit"], a + 0.5)
            out.append((a, min(max(b, a + 0.3), max(self._sure(), a + 0.3))))
        return out

    def _bolumler(self, p, pr, sat):
        b = pr["bolumler"]
        for n, k in enumerate(BOLUM_ANAHTAR):
            r = sat[k]
            bl = b[k]
            if bl["bit"] <= bl["bas"]:
                self._bos_pil(p, r, n)
                continue
            kr = QRectF(self._x(bl["bas"]), r.top() + 1, (bl["bit"] - bl["bas"]) * self.pxs, r.height() - 2)
            sec = self.secim == ("bolum", n)
            renk = QColor(T.tok(BOLUM_RENK[n]))
            z = QColor(renk)
            z.setAlpha(70)
            p.setPen(QPen(QColor(T.tok('vurgu_metin') if sec else renk), 2 if sec else 1))
            p.setBrush(z)
            p.drawRoundedRect(kr, 4, 4)
            if k == "ana":
                for a, c in bl.get("kesilenler") or []:
                    self._tarama(p, QRectF(self._x(a), r.top() + 1, (c - a) * self.pxs, r.height() - 2), T.tok('hata'))
                for a, c in (self.depo.bosluklar if bl.get("bosluk_kes") else []):
                    self._tarama(p, QRectF(self._x(a), r.top() + 1, (c - a) * self.pxs, r.height() - 2), T.tok('uyari'))
                for x in bl.get("bolmeler") or []:
                    p.setPen(QPen(QColor(T.tok('metin1')), 1))
                    p.drawLine(QPointF(self._x(x), r.top() + 1), QPointF(self._x(x), r.bottom() - 1))
            sure = (bl["bit"] - bl["bas"]) if k != "ana" else sum(c - a for a, c in ep.ana_parcalar(pr))
            p.setPen(QColor(T.tok('metin1')))
            p.setFont(T.font(10, 700))
            fm_ = QFontMetrics(p.font())
            for et in (f"{BOLUM_AD[n]} · {sure:.0f} sn  (kaynakta {sure_yaz(bl['bas'])}-{sure_yaz(bl['bit'])})", f"{BOLUM_AD[n]} · {sure:.0f} sn", BOLUM_AD[n], f"{sure:.0f} sn"):
                if fm_.horizontalAdvance(et) <= kr.width() - 20:
                    break
            else:
                et = ""
            p.drawText(kr.adjusted(10, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, et)
            # kaynak penceresi tutamaçları [ ]
            p.setPen(QPen(QColor(T.tok('vurgu_metin') if sec else renk), 3))
            p.drawLine(QPointF(kr.left() + 1, kr.top() + 2), QPointF(kr.left() + 1, kr.bottom() - 2))
            p.drawLine(QPointF(kr.right() - 1, kr.top() + 2), QPointF(kr.right() - 1, kr.bottom() - 2))
        if self._mod and self._mod[0] == "bolum" and self._etiket:
            p.setFont(T.font(11, 600))
            tw = QFontMetrics(p.font()).horizontalAdvance(self._etiket) + 16
            xx = min(max(ETIKET_EN, self._x(self._etiket_t) - tw / 2), self.tuval.width() - tw - 4)
            rr = QRectF(xx, sat["kanca"].top() - 26, tw, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 220))
            p.drawRoundedRect(rr, 6, 6)
            p.setPen(QColor(T.tok('metin1')))
            p.drawText(rr, Qt.AlignCenter, self._etiket)

    _etiket = ""
    _etiket_t = 0.0
    _BOS_ACIKLAMA = {0: "Kanca videoda yok", 1: "Ana akış videoda yok", 2: "Son bölüm yok (yorumlar için gerekir)"}

    def _bos_pil(self, p, r, n, ciz=True):
        """Boş (silinmiş) bölüm izinde "+ Ekle" hapı: tıklayınca bölüm oynatma çizgisinden başlayarak geri eklenir."""
        yazi = f"+ {('Kanca', 'Ana akış', 'Son')[n]} ekle"
        f = T.font(10, 700)
        fm_ = QFontMetrics(f)
        kutu = QRectF(ETIKET_EN + 6, r.top() + 2, fm_.horizontalAdvance(yazi) + 20, max(10.0, r.height() - 4))
        if not ciz:
            return kutu
        p.setFont(f)
        p.setPen(QPen(QColor(T.tok('vurgu_metin')), 1, Qt.DashLine))
        dolgu = QColor(T.tok('vurgu'))
        dolgu.setAlphaF(.16)
        p.setBrush(dolgu)
        p.drawRoundedRect(kutu, 6, 6)
        p.drawText(kutu, Qt.AlignCenter, yazi)
        p.setPen(QColor(T.tok('metin3')))
        p.setFont(T.font(10, 500))
        p.drawText(QRectF(kutu.right() + 10, r.top(), 360, r.height()), Qt.AlignVCenter, self._BOS_ACIKLAMA[n])
        return kutu

    # ------------------------------------------------------------ hedef bulma
    def _hedef(self, pt):
        pr = self._p()
        if pr is None:
            return None
        x, y = pt.x(), pt.y()
        sat = self._satirlar()
        t = self._t(x)
        if x < ETIKET_EN:
            return None
        if y <= sat["cetvel"].bottom():
            return ("cizgi", -1, "govde")
        px_ = abs(x - self._x(self.t))
        if px_ <= 6 and y < sat["cetvel"].bottom() + 4:
            return ("cizgi", -1, "govde")

        def ic(iz):
            return sat[iz].top() <= y <= sat[iz].bottom()
        if ic("kadraj"):
            for i, k in enumerate(pr["kirpma"]["kareler"]):
                if abs(x - self._x(k["t"])) <= 8:
                    return ("kadraj", i, "govde")
        if ic("kanca") or ic("ana") or ic("son"):
            for n, k in enumerate(BOLUM_ANAHTAR):
                if ic(k):
                    bl = pr["bolumler"][k]
                    xa, xb = self._x(bl["bas"]), self._x(bl["bit"])
                    if bl["bit"] <= bl["bas"]:
                        return ("bolum_ekle", n, "govde") if self._bos_pil(None, sat[k], n, ciz=False).contains(pt) else None
                    if abs(x - xa) <= KENAR:
                        return ("bolum", n, "sol")
                    if abs(x - xb) <= KENAR:
                        return ("bolum", n, "sag")
                    if xa < x < xb:
                        return ("bolum", n, "govde")
            return None
        for iz, anahtar, liste in (("altyazi", "altyazi", [(q["bas"], q["bit"]) for q in pr["altyazi"]["parcalar"]]),
                                   ("yazi", "yazi", [(q["bas"], q["bit"]) for q in pr["yazilar"]]),
                                   ("yorum", "yorum", self._yorum_araliklari(pr))):
            if ic(iz):
                seritler, ns = self._yorum_seritler(pr)
                sh = sat["yorum"].height() / ns
                for i in reversed(range(len(liste))):
                    a, b = liste[i]
                    xa, xb = self._x(a), self._x(max(b, a + 4 / self.pxs))
                    if iz == "yorum" and not (sat["yorum"].top() + seritler[i] * sh <= y <= sat["yorum"].top() + (seritler[i] + 1) * sh):
                        continue
                    if xa - 3 <= x <= xb + 3:
                        kisim = "sol" if (abs(x - xa) <= KENAR and iz != "yorum") else ("sag" if (abs(x - xb) <= KENAR and iz != "yorum") else "govde")
                        return (anahtar, i, kisim)
                return None
        if ic("video"):
            pr_k = pr["bolumler"]["ana"].get("kesilenler") or []
            for i, (a, b) in enumerate(pr_k):
                if a <= t <= b:
                    return ("kesilen", i, "govde")
            for i, (a, b) in enumerate(_klipler(pr)):
                if a <= t <= b:
                    return ("klip", i, "govde")
            return ("cizgi", -1, "govde")
        if ic("ses"):
            return ("ses", 0, "govde")
        return None

    # ------------------------------------------------------------ fare
    def _bas(self, pt, e):
        if self._p() is None or e.button() != Qt.LeftButton:
            return
        h = self._hedef(pt)
        self.serbest = False if h and h[0] == "cizgi" else self.serbest
        if h is None:
            self.sec("", -1)
            return
        tur, i, kisim = h
        if tur == "cizgi":
            self._mod = ("cizgi",)
            self.ara.emit(min(max(0.0, self._t(pt.x())), self._sure()))
            if not self.secim[0] == "":
                self.sec("", -1)
            return
        if tur == "bolum_ekle":
            self.bolum_ekle.emit(i)
            return
        self.sec(tur, i)
        if tur in ("bolum", "altyazi", "yazi", "yorum", "kadraj"):
            self._mod = (tur, i, kisim)
            self._ilk = self.depo.surukle_basla()
            self._t0 = self._t(pt.x())
            self._orijinal = self._ham(tur, i)
            self._tasindi = False
            if tur == "kadraj":
                self.ara.emit(self._p()["kirpma"]["kareler"][i]["t"])

    def _ham(self, tur, i):
        pr = self._p()
        if tur == "bolum":
            return dict(pr["bolumler"][BOLUM_ANAHTAR[i]])
        if tur == "altyazi":
            return dict(pr["altyazi"]["parcalar"][i])
        if tur == "yazi":
            return dict(pr["yazilar"][i])
        if tur == "yorum":
            return dict(pr["yorumlar"]["ogeler"][i])
        if tur == "kadraj":
            return dict(pr["kirpma"]["kareler"][i])
        return {}

    def _ipucu(self, h):
        pr = self._p()
        if not h or pr is None:
            return ""
        tur, i, _ = h
        try:
            if tur == "bolum_ekle":
                return f"{('Kanca', 'Ana akış', 'Son')[i]} bölümünü oynatma çizgisinden başlayarak ekle"
            if tur == "bolum":
                k = BOLUM_ANAHTAR[i]
                bl = pr["bolumler"][k]
                return f"{BOLUM_AD[i]}: kaynakta {sure_yaz(bl['bas'], True)} → {sure_yaz(bl['bit'], True)} ({bl['bit'] - bl['bas']:.1f} sn)"
            if tur == "altyazi":
                return pr["altyazi"]["parcalar"][i]["metin"]
            if tur == "yazi":
                return pr["yazilar"][i]["metin"]
            if tur == "yorum":
                o = pr["yorumlar"]["ogeler"][i]
                return f"{o.get('nick') or 'izleyici'}: {o.get('metin', '')}"
        except (IndexError, KeyError):
            return ""
        return ""

    def _gez(self, pt, e):
        if self._mod is None:
            h = self._hedef(pt)
            self.tuval.setToolTip(self._ipucu(h))
            c = Qt.ArrowCursor
            if h:
                if h[2] in ("sol", "sag"):
                    c = Qt.SizeHorCursor
                elif h[0] in ("altyazi", "yazi", "yorum", "kadraj", "bolum"):
                    c = Qt.OpenHandCursor
                elif h[0] in ("cizgi", "klip", "kesilen", "ses", "bolum_ekle"):
                    c = Qt.PointingHandCursor
            self.tuval.setCursor(c)
            return
        D = self._sure()
        if self._mod[0] == "cizgi":
            self.ara.emit(min(max(0.0, self._t(pt.x())), D))
            return
        tur, i, kisim = self._mod
        dt = self._t(pt.x()) - self._t0
        if abs(dt) * self.pxs > 2:
            self._tasindi = True
        if not self._tasindi:
            return
        o = self._orijinal
        alt = bool(e.modifiers() & Qt.AltModifier)
        if tur == "bolum":
            self.depo.gecici(lambda pr: self._bolum_degistir(pr, i, kisim, dt, o, alt))
        elif tur in ("altyazi", "yazi"):
            self.depo.gecici(lambda pr: self._parca_degistir(pr, tur, i, kisim, dt, o))
        elif tur == "yorum":
            self.depo.gecici(lambda pr: pr["yorumlar"]["ogeler"][i].update({"gecikme": round(max(0.0, o.get("gecikme", 0.0) + dt), 3)}))
        elif tur == "kadraj":
            yeni = round(min(max(0.0, o["t"] + dt), D), 3)
            pr = self._p()
            pr["kirpma"]["kareler"][i]["t"] = yeni
            self.depo.gecici(lambda q: None)
            self.ara.emit(yeni)

    def _bolum_degistir(self, pr, n, kisim, dt, o, alt):
        D = self._sure()
        b = pr["bolumler"]
        k = BOLUM_ANAHTAR[n]
        bas, bit = o["bas"], o["bit"]
        yeni_bas, yeni_bit = bas, bit
        if kisim == "sol":
            yeni_bas = min(max(0.0, bas + dt), bit - MIN_SURE)
            et = f"{BOLUM_AD[n].title()}: kaynakta {sure_yaz(yeni_bas, True)} → {sure_yaz(bit, True)}"
            self._etiket_t = yeni_bas
        elif kisim == "sag":
            yeni_bit = max(min(D, bit + dt), bas + MIN_SURE)
            et = f"{BOLUM_AD[n].title()}: kaynakta {sure_yaz(bas, True)} → {sure_yaz(yeni_bit, True)}"
            self._etiket_t = yeni_bit
        else:
            kay = min(max(-bas, dt), D - bit)
            yeni_bas, yeni_bit = bas + kay, bit + kay
            et = f"{BOLUM_AD[n].title()}: kaynakta {sure_yaz(yeni_bas, True)} → {sure_yaz(yeni_bit, True)}"
            self._etiket_t = (yeni_bas + yeni_bit) / 2
        b[k]["bas"], b[k]["bit"] = round(yeni_bas, 3), round(yeni_bit, 3)
        self._etiket = et + f"  ({yeni_bit - yeni_bas:.1f} sn)"
        # bağlı bölümler: ana sonu = son başı
        if k == "ana" and kisim == "sag" and not alt:
            son = b["son"]
            ilk_son = self._ilk["bolumler"]["son"]
            if abs(ilk_son["bas"] - bit) <= 0.05:
                uz = ilk_son["bit"] - ilk_son["bas"]
                son["bas"] = round(yeni_bit, 3)
                son["bit"] = round(min(D, max(son["bas"], son["bas"] + uz)), 3)
        if k == "son" and kisim == "sol" and not alt:
            an = b["ana"]
            ilk_an = self._ilk["bolumler"]["ana"]
            if abs(ilk_an["bit"] - bas) <= 0.05:
                an["bit"] = round(max(an["bas"] + MIN_SURE, yeni_bas), 3)

    @staticmethod
    def _parca_degistir(pr, tur, i, kisim, dt, o):
        D = pr["kaynak"]["sure"]
        q = pr["altyazi"]["parcalar"][i] if tur == "altyazi" else pr["yazilar"][i]
        bas, bit = o["bas"], o["bit"]
        if kisim == "sol":
            q["bas"] = round(min(max(0.0, bas + dt), bit - 0.1), 3)
        elif kisim == "sag":
            q["bit"] = round(max(min(D, bit + dt), bas + 0.1), 3)
        else:
            k = min(max(-bas, dt), D - bit)
            q["bas"], q["bit"] = round(bas + k, 3), round(bit + k, 3)

    def _birak(self, pt):
        m, self._mod = self._mod, None
        self._etiket = ""
        if m is None or m[0] == "cizgi":
            return
        if getattr(self, "_tasindi", False):
            tur = m[0]
            pr = self._p()
            if tur == "kadraj":      # sıralama (adım kaydından ÖNCE)
                pr["kirpma"]["kareler"].sort(key=lambda k: k["t"])
            elif tur == "altyazi":
                pr["altyazi"]["parcalar"].sort(key=lambda z: z["bas"])
            self.depo.surukle_bitir({"bolum": "Bölümü ayarla", "altyazi": "Altyazıyı taşı", "yazi": "Yazıyı taşı", "yorum": "Yorumu taşı", "kadraj": "Anahtar kareyi taşı"}[tur], self._ilk)
            self.depo.degisti.emit()
        self._tasindi = False
        self.tuval.update()

    def sizeHint(self):
        return QSize(800, 240)
