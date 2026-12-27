"""Şablon diyaloğu: hazır (kilitli) + kullanıcı şablonları, küçük canlı önizleme, uygula / çoğalt / yeniden adlandır / sil."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QSizePolicy, QLabel, QLineEdit, QListWidget, QListWidgetItem, QScrollArea, QVBoxLayout, QWidget)

from arayuz.ortak import tema as T
from arayuz.ortak.f2_tok import tema_izle
from arayuz.ortak.bilesenler import Dugme
from arayuz.ortak.bilesenler2 import Anahtar, DiyalogTaban, Onay, dugme_kilitle
from arayuz.ortak.ikon import ikon, piksel
from olayani.medya import yorum_anim as ya


class SablonOnizleme(QWidget):
    """Seçili şablonun slotları 9:16 karede döngüyle oynar (yorum_anim.sablondan_ogeler + konum)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(150, 266)
        self.ogeler = []
        self.t = 0.0
        self.sure = 6.0
        self._z = QTimer(self)
        self._z.setInterval(40)
        self._z.timeout.connect(self._adim)

    def ata(self, sablon):
        n = len(sablon["slotlar"])
        self.sure = 6.0
        self.ogeler = ya.hazirla(ya.sablondan_ogeler(sablon, [f"yorum {i + 1}" for i in range(n)], self.sure, boyutlar=[(620, 150)] * n))
        self.t = 0.0
        self.update()

    def _adim(self):
        self.t = (self.t + 0.04) % (self.sure + 1.0)
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._z.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._z.stop()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(T.tok('ayrac_guclu')), 1))
        p.setBrush(QColor("#000"))
        p.drawRect(r)
        p.setClipRect(r)
        k = self.width() / 1080.0
        for o in sorted(self.ogeler, key=lambda o: o["z"]):
            x, y, op, ol, aci = ya.konum(o, self.t)
            if op <= 0.01:
                continue
            p.save()
            p.translate(x * k, y * k)
            p.rotate(aci)
            p.setOpacity(op)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T.tok('vurgu')))
            w, h = o["w"] * k * ol, o["h"] * k * ol
            p.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), 3, 3)
            p.restore()


class _Ad(DiyalogTaban):
    def __init__(self, parent, baslik, deger="", dugme="Kaydet"):
        super().__init__(parent, 420, baslik)
        self.alan = QLineEdit(deger)
        self.alan.setMaxLength(60)
        self.alan.setPlaceholderText("Örn. Sarsıntılı patlama")
        self.govde.addWidget(self.alan)
        self.hata = QLabel("")
        self.hata.setStyleSheet(f"color:{T.tok('hata')}; font-size:12px;")
        self.govde.addWidget(self.hata)
        sol, sag = self.butonlar("Vazgeç", dugme)
        self.sag = sag
        sag.clicked.disconnect()
        sag.clicked.connect(self._tamam)
        self.alan.returnPressed.connect(self._tamam)
        self.alan.setFocus()

    def _tamam(self):
        if not self.alan.text().strip():
            self.hata.setText("Bir ad yaz.")
            return
        self.accept()

    @staticmethod
    def sor(parent, baslik, deger="", dugme="Kaydet"):
        d = _Ad(parent, baslik, deger, dugme)
        return d.alan.text().strip() if d.exec() == QDialog.DialogCode.Accepted else None


class SablonDiyalogu(DiyalogTaban):
    """uygula_istendi(sablon_id, metinleri_doldur). Liste değişince (çoğalt/sil/ad) kendini yeniler."""
    uygula_istendi = Signal(str, bool)
    hata = Signal(str)

    def __init__(self, parent, sablon_klasoru=None, secili=None):
        super().__init__(parent, 640, "Şablonlar")
        self._klasor = sablon_klasoru
        yan = QHBoxLayout()
        yan.setSpacing(16)
        self.govde.addLayout(yan)
        sol = QVBoxLayout()
        sol.setSpacing(8)
        self.liste = QListWidget()
        self.liste.setMinimumSize(320, 250)
        self.liste.setStyleSheet(f"QListWidget {{ background:{T.tok('yuzey1')}; border:1px solid {T.tok('ayrac')}; border-radius:10px; padding:4px; }}"
                                 f"QListWidget::item {{ padding:8px 10px; border-radius:6px; }}"
                                 f"QListWidget::item:selected {{ background:{T.tok('yuzey2')}; color:{T.tok('vurgu_metin')}; }}")
        self.liste.setIconSize(QSize(16, 16))
        sol.addWidget(self.liste, 1)
        yan.addLayout(sol, 1)
        sag = QVBoxLayout()
        sag.setSpacing(8)
        self.onizleme = SablonOnizleme()
        sag.addWidget(self.onizleme, 0, Qt.AlignHCenter)
        self.aciklama = QLabel("")
        self.aciklama.setWordWrap(True)
        self.aciklama.setFixedWidth(180)
        self.aciklama.setStyleSheet(f"{T.tip_qss('kucuk')} color:{T.tok('metin2')};")
        sag.addWidget(self.aciklama)
        sag.addStretch(1)
        yan.addLayout(sag)
        satir = QHBoxLayout()
        a = QLabel("Metinleri bu olayın yorumlarıyla doldur")
        a.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')};")
        self.doldur = Anahtar(True)
        satir.addWidget(self.doldur)
        satir.addWidget(a, 1)
        self.govde.addLayout(satir)
        islem = QHBoxLayout()
        islem.setSpacing(8)
        self.b_cogalt = dugme_kilitle(Dugme("Çoğalt", "ikincil", "copy", 36))
        self.b_ad = dugme_kilitle(Dugme("Yeniden adlandır", "ikincil", None, 36))
        self.b_sil = dugme_kilitle(Dugme("Sil", "tehlike", "trash-2", 36))
        for b in (self.b_cogalt, self.b_ad, self.b_sil):
            islem.addWidget(b)
        islem.addStretch(1)
        self.govde.addLayout(islem)
        kapat, uygula = self.butonlar("Kapat", "Uygula")
        uygula.clicked.disconnect()
        uygula.clicked.connect(self._uygula)
        self.b_uygula = uygula
        self.liste.currentItemChanged.connect(self._sec)
        self.b_cogalt.clicked.connect(self._cogalt)
        self.b_ad.clicked.connect(self._adlandir)
        self.b_sil.clicked.connect(self._sil)
        self.liste.itemDoubleClicked.connect(lambda *_: self._uygula())
        self._doldur(secili)

    def _doldur(self, secili=None):
        self.liste.blockSignals(True)
        self.liste.clear()
        sab = ya.listele(self._klasor)
        hazir = [s for s in sab if s["gomulu"]]
        kul = [s for s in sab if not s["gomulu"]]

        def baslik(m):
            it = QListWidgetItem(m)
            it.setFlags(Qt.NoItemFlags)
            f = it.font(); f.setPixelSize(12); f.setBold(True); it.setFont(f)
            it.setForeground(QColor(T.tok('metin3')))
            self.liste.addItem(it)

        baslik("HAZIR ŞABLONLAR")
        for s in hazir:
            it = QListWidgetItem(ikon("lock", 16, T.tok('metin3')), f"{s['ad']}   ·   {s['slot_sayisi']} kutu")
            it.setData(Qt.UserRole, s["id"]); it.setData(Qt.UserRole + 1, True)
            it.setToolTip("Hazır şablon silinemez; «Çoğalt» ile kendi kopyanı değiştir.")
            self.liste.addItem(it)
        baslik("KULLANICI ŞABLONLARI")
        if not kul:
            it = QListWidgetItem("Henüz kendi şablonun yok. Beğendiğin düzeni «Şablon olarak kaydet» ile sakla.")
            it.setFlags(Qt.NoItemFlags); it.setForeground(QColor(T.tok('metin2')))
            self.liste.addItem(it)
        for s in kul:
            it = QListWidgetItem(f"{s['ad']}   ·   {s['slot_sayisi']} kutu")
            it.setData(Qt.UserRole, s["id"]); it.setData(Qt.UserRole + 1, False)
            self.liste.addItem(it)
        self.liste.blockSignals(False)
        hedef = None
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            if it.data(Qt.UserRole) and (secili is None or it.data(Qt.UserRole) == secili):
                hedef = it
                break
        if hedef:
            self.liste.setCurrentItem(hedef)
        self._sec(hedef)

    def _id(self):
        it = self.liste.currentItem()
        return (it.data(Qt.UserRole), bool(it.data(Qt.UserRole + 1))) if it and it.data(Qt.UserRole) else (None, True)

    def _sec(self, it, *_):
        sid, gomulu = self._id()
        for b in (self.b_cogalt, self.b_ad, self.b_sil, self.b_uygula):
            b.setEnabled(sid is not None)
        self.b_ad.setEnabled(sid is not None and not gomulu)
        self.b_sil.setEnabled(sid is not None and not gomulu)
        self.b_sil.setToolTip("Hazır şablon silinemez." if gomulu else "")
        if sid:
            try:
                s = ya.yukle(sid, self._klasor)
                self.onizleme.ata(s)
                self.aciklama.setText(s.get("aciklama") or "")
            except KeyError as e:
                self.hata.emit(str(e))

    def _uygula(self):
        sid, _ = self._id()
        if sid:
            self.uygula_istendi.emit(sid, self.doldur.isChecked())
            self.accept()

    def _cogalt(self):
        sid, _ = self._id()
        try:
            yeni = ya.cogalt(sid, None, self._klasor)
            self._doldur(yeni)
        except (OSError, ValueError, KeyError) as e:
            self.hata.emit(f"Şablon kopyalanamadı: {e}")

    def _adlandir(self):
        sid, gomulu = self._id()
        if not sid or gomulu:
            return
        s = ya.yukle(sid, self._klasor)
        ad = _Ad.sor(self, "Yeni ad", s["ad"], "Kaydet")
        if ad:
            try:
                s["ad"] = ad
                ya.kaydet(s, self._klasor)
                self._doldur(sid)
            except (OSError, ValueError) as e:
                self.hata.emit(f"Şablon kaydedilemedi: {e}")

    def _sil(self):
        sid, gomulu = self._id()
        if not sid or gomulu:
            return
        if Onay.sor(self, "Bu şablon silinecek", "Başka videolardaki kullanımı etkilenmez; onlar kendi kopyasını taşır.", "Vazgeç", "Sil", True):
            try:
                ya.sil(sid, self._klasor)
                self._doldur()
            except (OSError, ValueError) as e:
                self.hata.emit(f"Şablon silinemedi: {e}")


def ad_sor(parent, baslik="Şablon adı", deger="", dugme="Kaydet"):
    return _Ad.sor(parent, baslik, deger, dugme)


class _SablonKarti(QWidget):
    """Şablon şeridi kartı: canlı küçük önizleme + ad; hazır şablonda kilit rozeti; seçili olan sarı çerçeveli."""
    tiklandi = Signal(str)

    def __init__(self, sid, ad, gomulu, sablon, parent=None):
        super().__init__(parent)
        self.sid, self.ad, self.gomulu = sid, ad, gomulu
        self.secili = False
        self.ph = 46
        n = len(sablon["slotlar"])
        self.sure = 3.0
        self.ogeler = ya.hazirla(ya.sablondan_ogeler(sablon, [f"y{i}" for i in range(n)], self.sure, boyutlar=[(760, 200)] * n, ilk_sn=0.2))
        self.t = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(ad + (" · hazır şablon (silinemez)" if gomulu else ""))
        self.setAccessibleName("Şablon: " + ad)
        self.kompakt(False)
        tema_izle(self, self.update)

    def kompakt(self, v):
        self.ph = 30 if v else 46
        self.setFixedSize(90, self.ph + 28)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(T.tok('vurgu') if self.secili else (T.tok('ayrac_guclu') if self.underMouse() else T.tok('ayrac'))), 2 if self.secili else 1))
        p.setBrush(QColor(T.tok('yuzey2') if self.secili else T.tok('yuzey1')))
        p.drawRoundedRect(r, 8, 8)
        alan = QRectF(4, 4, self.width() - 8, self.ph)
        p.save()
        p.setClipRect(alan)
        p.setPen(Qt.NoPen); p.setBrush(QColor(T.tok("zemin"))); p.drawRect(alan)
        k = self.ph / 1920.0
        fw = 1080 * k
        kare = QRectF(alan.center().x() - fw / 2, alan.top(), fw, self.ph)
        p.setBrush(QColor("#000")); p.setPen(QPen(QColor(T.tok('ayrac_guclu')), 1)); p.drawRect(kare)
        for o in sorted(self.ogeler, key=lambda o: o["z"]):
            x, y, op, ol, aci = ya.konum(o, self.t)
            if op <= 0.01:
                continue
            p.save()
            p.translate(kare.left() + x * k, kare.top() + y * k)
            p.rotate(aci); p.setOpacity(op); p.setPen(Qt.NoPen); p.setBrush(QColor(T.tok('vurgu')))
            bw, bh = o["w"] * k * ol, o["h"] * k * ol
            p.drawRoundedRect(QRectF(-bw / 2, -bh / 2, bw, bh), 1.5, 1.5)
            p.restore()
        p.restore()
        if self.gomulu:
            p.drawPixmap(int(alan.right() - 13), int(alan.top() + 1), piksel("lock", 12, T.tok('metin1')))
        f = QFont(T.SANS); f.setPixelSize(12); f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(T.tok('vurgu') if self.secili else T.tok('metin2')))
        p.drawText(QRectF(2, self.ph + 5, self.width() - 4, 20), Qt.AlignCenter, QFontMetricsF(f).elidedText(self.ad, Qt.ElideRight, self.width() - 8))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.tiklandi.emit(self.sid)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.tiklandi.emit(self.sid)
        else:
            super().keyPressEvent(e)

    def enterEvent(self, e):
        self.update()

    def leaveEvent(self, e):
        self.update()


class SablonSeridi(QFrame):
    """Hazır (kilitli) ve kendi şablonların; tıklayınca uygulanır. uygula_istendi(sablon_id)."""
    uygula_istendi = Signal(str)

    def __init__(self, sablon_klasoru=None, parent=None):
        super().__init__(parent)
        self.setObjectName("SablonSeridi")
        self.setStyleSheet("QFrame#SablonSeridi { background:transparent; border:none; }")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self._klasor = sablon_klasoru
        self._secili = None
        self._kompakt = False
        self.kartlar = []
        h = QVBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        b = QLabel("Hazır şablonlar ve kendi şablonların. Tıkla, uygulansın.")
        b.setProperty("tip", "kucuk"); b.setWordWrap(True)
        h.addWidget(b)
        self.kay = QScrollArea()
        self.kay.setWidgetResizable(True)
        self.kay.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.kay.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.ic = QWidget()
        self.ih = QGridLayout(self.ic)
        self.ih.setContentsMargins(0, 0, 6, 0)
        self.ih.setSpacing(8)
        self.kay.setFrameShape(QFrame.NoFrame)
        self.kay.setWidget(self.ic)
        h.addWidget(self.kay)
        self._z = QTimer(self)
        self._z.setInterval(50)
        self._z.timeout.connect(self._adim)
        self.yenile()

    def yenile(self, secili="__koru__"):
        if secili != "__koru__":
            self._secili = secili
        while self.ih.count():
            it = self.ih.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.kartlar = []
        for s in ya.listele(self._klasor):
            try:
                sab = ya.yukle(s["id"], self._klasor)
            except KeyError:
                continue
            k = _SablonKarti(s["id"], s["ad"], s["gomulu"], sab)
            k.kompakt(self._kompakt)
            k.tiklandi.connect(self.uygula_istendi)
            k.secili = s["id"] == self._secili
            self.ih.addWidget(k, len(self.kartlar) // 3, len(self.kartlar) % 3, Qt.AlignTop | Qt.AlignLeft)
            self.kartlar.append(k)
        self.ih.setColumnStretch(3, 1)
        self.ih.setRowStretch(len(self.kartlar) // 3 + 1, 1)
        self._boy()

    def secili_ata(self, sid):
        self._secili = sid
        for k in self.kartlar:
            k.secili = k.sid == sid
            k.update()

    def kompakt(self, v):
        self._kompakt = v
        for k in self.kartlar:
            k.kompakt(v)
        self._boy()

    def _boy(self):
        self.kay.setMinimumHeight(2 * ((30 if self._kompakt else 46) + 28) + 10)

    def _adim(self):
        for k in self.kartlar:
            k.t = (k.t + 0.05) % (k.sure + 0.8)
            k.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._z.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._z.stop()
