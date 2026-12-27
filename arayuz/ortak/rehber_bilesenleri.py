"""İlk açılış rehberi ortak bileşenleri (docs/tasarim.md v5.4/v5.5): AdimGostergesi (sol adım listesi) ve SemaGorsel (sade şematik çizimler).
Renkler yalnız tema belirteçleri (f2_tok); tema değişince yeniden boyanır."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from . import f2_tok as K
from .ikon import piksel


class AdimGostergesi(QWidget):
    """Sol adım listesi: her satır 44 px; durum ikonu tik (tamam) / dolu nokta (şu an) / boş daire (bekliyor) / kilit (henüz açılmadı).
    adimlar: [(ad, grup|None)]; grup değişince küçük grup başlığı çizilir. Sinyal secildi(int): yalnız tamamlanmış ya da şu anki adıma gidilir."""
    secildi = Signal(int)
    SATIR, GRUP = 44, 28

    def __init__(self, adimlar, parent=None):
        super().__init__(parent)
        self.adimlar = list(adimlar)
        self.adim, self.biten, self._dar = 0, set(), False
        self._kutular = []          # (satır_indeksi, QRectF)
        self._hover = -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Kurulum adımları")
        K.tema_izle(self, self.update)
        self._boyutla()

    def _yukseklik(self):
        y, onceki = 8, None
        for _ad, g in self.adimlar:
            if g and g != onceki:
                y += self.GRUP
            onceki = g
            y += self.SATIR
        return y + 8

    def _boyutla(self):
        self.setMinimumHeight(self._yukseklik())

    def sizeHint(self):
        return QSize(240, self._yukseklik())

    def dar_ata(self, dar: bool):
        self._dar = dar
        self.update()

    def ata(self, adim, biten):
        self.adim, self.biten = adim, set(biten)
        self.update()

    def acik_mi(self, i):
        return i == self.adim or i in self.biten

    def _durum(self, i):
        if i in self.biten and i != self.adim:
            return "tamam"
        if i == self.adim:
            return "simdi"
        return "bekliyor" if i == self.adim + 1 or i in self.biten else "kilit"

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font()); f.setPixelSize(14)
        self._kutular = []
        y, onceki = 8, None
        for i, (ad, g) in enumerate(self.adimlar):
            if g and g != onceki:
                f2 = QFont(f); f2.setPixelSize(11); f2.setWeight(QFont.Weight(500)); f2.setLetterSpacing(QFont.PercentageSpacing, 104)
                p.setFont(f2); p.setPen(K.renk("metin3"))
                if not self._dar:
                    p.drawText(QRectF(16, y + 6, self.width() - 24, 20), Qt.AlignLeft | Qt.AlignVCenter, g)
                else:
                    p.setPen(QPen(K.renk("ayrac"), 1)); p.drawLine(12, y + 14, self.width() - 12, y + 14)
                y += self.GRUP
            onceki = g
            r = QRectF(4, y, self.width() - 8, self.SATIR)
            self._kutular.append((i, r))
            d = self._durum(i)
            girinti = 28 if g and not self._dar else 12
            if d == "simdi":
                p.setPen(Qt.NoPen); p.setBrush(K.renk("yuzey2")); p.drawRoundedRect(r, 8, 8)
            elif i == self._hover and d != "kilit":
                p.setPen(Qt.NoPen); p.setBrush(K.renk("yuzey2", .6)); p.drawRoundedRect(r, 8, 8)
            ik, renk = {"tamam": ("check-circle-2", "basari"), "simdi": ("circle-dot", "vurgu"), "bekliyor": ("circle", "metin3"), "kilit": ("lock", "metin3")}[d]
            p.drawPixmap(int(r.x() + girinti), int(r.center().y() - 9), piksel(ik, 18, K.tok(renk)))
            if not self._dar:
                f.setWeight(QFont.Weight(500 if d == "simdi" else 400)); p.setFont(f)
                p.setPen(K.renk("metin1") if d in ("simdi", "tamam") else K.renk("metin2" if d == "bekliyor" else "metin3"))
                p.drawText(QRectF(r.x() + girinti + 28, r.y(), r.width() - girinti - 32, r.height()), Qt.AlignLeft | Qt.AlignVCenter, f"{i + 1}  {ad}")
            if self.hasFocus() and self.property("_odak") == i:
                p.setBrush(Qt.NoBrush); p.setPen(QPen(K.renk("odak"), 2)); p.drawRoundedRect(r, 8, 8)
            y += self.SATIR

    def _satir_bul(self, pos):
        for i, r in self._kutular:
            if r.contains(pos):
                return i
        return -1

    def _ipucu(self, i):
        ad = self.adimlar[i][0]
        return ad if self._durum(i) != "kilit" else "Önce önceki adımı bitir."

    def mouseMoveEvent(self, e):
        i = self._satir_bul(e.position())
        if i != self._hover:
            self._hover = i; self.update()
        self.setToolTip(self._ipucu(i) if i >= 0 else "")
        self.setCursor(Qt.PointingHandCursor if i >= 0 and self._durum(i) != "kilit" else Qt.ArrowCursor)

    def leaveEvent(self, e):
        self._hover = -1; self.update()

    def mouseReleaseEvent(self, e):
        i = self._satir_bul(e.position())
        if i >= 0 and e.button() == Qt.LeftButton and self.acik_mi(i) and i != self.adim:
            self.secildi.emit(i)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Up, Qt.Key_Down):
            c = self.property("_odak")
            c = self.adim if c is None else c
            c = max(0, min(len(self.adimlar) - 1, c + (1 if k == Qt.Key_Down else -1)))
            self.setProperty("_odak", c); self.update()
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            c = self.property("_odak")
            if c is not None and self.acik_mi(c) and c != self.adim:
                self.secildi.emit(c)
        else:
            super().keyPressEvent(e)


# --------------------------------------------------------------------------- şematik çizimler
# Kick'in gerçek ekran görüntüsü alınamadığı için, "hangi düğme nerede" uygulamanın kendi stilinde çizilmiş SADE bir şemayla gösterilir
# (kutular, düğme etiketleri, numaralı işaretler; Kick'in logosu/markası yok). Sanal tuval 640x360; pencere genişliğine göre ölçeklenir.
# Her öğe: ("pencere", adres) | ("kutu", x, y, w, h, metin, vurgu, tur) | ("anahtar", x, y, acik, vurgu) | ("onay", x, y, isaretli, metin, vurgu)
#          | ("metin", x, y, metin, soluk) | ("no", x, y, n) | ("daire", x, y, r) | ("ok", x1, y1, x2, y2)
SEMALAR = {
    "gir": [
        ("pencere", "kick.com"),
        ("daire", 590, 58, 12), ("no", 612, 46, 1), ("metin", 410, 54, "Profil resmin (sağ üst)", True),
        ("kutu", 36, 90, 150, 30, "Profile · Profil", False, "menu"), ("kutu", 36, 126, 150, 30, "Security · Güvenlik", True, "menu"), ("no", 196, 141, 2),
        ("kutu", 210, 90, 400, 250, "", False, "panel"),
        ("metin", 226, 112, "Security · Güvenlik", False),
        ("metin", 226, 160, "Two-Factor Authentication (2FA)", False), ("metin", 226, 180, "İki adımlı doğrulama", True),
        ("anahtar", 540, 164, True, True), ("no", 526, 160, 3),
        ("metin", 226, 230, "Açık olmalı: Kick geliştirici bölümünü ancak böyle gösterir.", True),
    ],
    "gelistirici": [
        ("pencere", "kick.com"),
        ("daire", 590, 58, 12), ("no", 612, 46, 1),
        ("kutu", 470, 76, 140, 100, "", False, "panel"),
        ("kutu", 478, 82, 124, 26, "Channel", False, "menu"), ("kutu", 478, 110, 124, 26, "Settings · Ayarlar", True, "menu"), ("no", 466, 123, 2),
        ("kutu", 478, 138, 124, 26, "Log out", False, "menu"),
        ("metin", 36, 100, "Settings · Ayarlar", False),
        ("kutu", 36, 126, 90, 30, "Profile", False, "sekme"), ("kutu", 130, 126, 100, 30, "Security", False, "sekme"),
        ("kutu", 234, 126, 170, 30, "Developer · Geliştirici", True, "sekme"), ("no", 410, 141, 3),
        ("kutu", 36, 166, 380, 150, "", False, "panel"),
        ("metin", 52, 190, "Developer sekmesindeki sayfa: uygulamaların burada.", True),
    ],
    "alanlar": [
        ("pencere", "kick.com/settings/developer"),
        ("metin", 60, 56, "App name · Uygulama Adı", False), ("kutu", 60, 70, 360, 30, "Olay Ani Otomasyon", True, "girdi"), ("no", 44, 85, 1),
        ("metin", 60, 118, "Description · Uygulama Açıklaması", False), ("kutu", 60, 132, 360, 30, "Kendi yayın chat'ime bakan kişisel araç", True, "girdi"), ("no", 44, 147, 2),
        ("metin", 60, 180, "Redirect URL · URL Yönlendirme", False), ("kutu", 60, 194, 360, 30, "http://localhost:8765/kick/geri", True, "girdi"), ("no", 44, 209, 3),
        ("metin", 440, 86, "Aynen kopyala:", True), ("ok", 436, 92, 424, 92),
        ("metin", 440, 150, "Aynen kopyala:", True), ("ok", 436, 156, 424, 156),
        ("metin", 440, 212, "Bir harfi bile değişmesin", True), ("ok", 436, 214, 424, 211),
    ],
    "webhook": [
        ("pencere", "kick.com/settings/developer"),
        ("metin", 60, 62, "Enable webhooks · Web kancalarını etkinleştirin", False), ("anahtar", 460, 66, True, True), ("no", 446, 62, 1),
        ("metin", 60, 130, "Webhook URL · Webhook adresi", False), ("kutu", 60, 144, 400, 30, "https://…/kick/webhook", True, "girdi"), ("no", 44, 159, 2),
        ("metin", 60, 200, "Anahtarı açınca altında adres kutusu çıkar.", True),
        ("metin", 60, 220, "Adres: bir önceki adımdaki sabit adres.", True),
    ],
    "izinler": [
        ("pencere", "kick.com/settings/developer"),
        ("metin", 60, 54, "Scopes · Talep Edilen Kod Blokları", False),
        ("onay", 60, 76, True, "user:read · kullanıcı bilgisi (zaten işaretli)", False), ("no", 44, 88, 1),
        ("onay", 60, 118, True, "channel:read · kanal bilgisi", False), ("no", 44, 130, 2),
        ("onay", 60, 160, True, "events:subscribe · etkinlik akışı (chat)", True), ("no", 44, 172, 3),
        ("onay", 60, 214, False, "chat:write · sohbete yaz  (işaretleme)", False),
    ],
    "olustur": [
        ("pencere", "kick.com/settings/developer"),
        ("metin", 60, 70, "Tüm alanlar doldu, üç izin işaretli.", True),
        ("kutu", 60, 110, 120, 36, "Cancel · İptal", False, "dugme"),
        ("kutu", 196, 110, 240, 36, "Create App · Uygulama Oluştur", True, "dugme"), ("no", 446, 128, 1),
        ("metin", 60, 176, "Hata yazarsa kırmızı alanı düzeltip tekrar bas.", True),
    ],
    "anahtarlar": [
        ("pencere", "kick.com/settings/developer"),
        ("metin", 60, 62, "Client ID · İstemci Kimliği", False), ("kutu", 60, 76, 340, 30, "a1b2c3…", True, "girdi"), ("no", 44, 91, 1),
        ("kutu", 408, 76, 80, 30, "Copy", False, "dugme"),
        ("metin", 60, 132, "Client Secret · İstemci Parolası", False), ("kutu", 60, 146, 340, 30, "••••••••••••", True, "girdi"), ("no", 44, 161, 2),
        ("kutu", 408, 146, 80, 30, "Copy", False, "dugme"),
        ("metin", 60, 204, "İkisini sırayla kopyalayıp aşağıdaki kutulara yapıştır.", True),
        ("metin", 60, 224, "\"Regenerate\" düğmesine basma: eski anahtar geçersiz olur.", True),
    ],
}


class SemaGorsel(QWidget):
    """Kick sayfasının sade şeması (yalnız tema renkleri): numaralı işaretler 'sırayla bunlara bas / bunu yaz' der.
    `sema` SEMALAR anahtarı; `ne_gosterecek` ekran okuyucu metni."""
    EN, BOY = 640, 360

    def __init__(self, sema, ne_gosterecek="", parent=None, en_cok_yukseklik=360):
        super().__init__(parent)
        self.sema = sema if sema in SEMALAR else "gir"
        self.metin = ne_gosterecek
        self._max = en_cok_yukseklik
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(f"Şema: {ne_gosterecek}")
        self.setToolTip(ne_gosterecek)
        K.tema_izle(self, self.update)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return min(self._max, int(w * self.BOY / self.EN))

    def sizeHint(self):
        return QSize(480, min(self._max, 300))

    def minimumSizeHint(self):
        return QSize(240, 135)

    def resizeEvent(self, e):
        self.setFixedHeight(self.heightForWidth(self.width()))
        super().resizeEvent(e)

    def _font(self, px, kalin=False):
        f = QFont(self.font()); f.setPixelSize(max(9, int(px))); f.setWeight(QFont.Weight(600 if kalin else 400)); return f

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        s = min(w / self.EN, h / self.BOY)
        p.translate((w - self.EN * s) / 2, (h - self.BOY * s) / 2)
        p.scale(s, s)
        for oge in SEMALAR[self.sema]:
            getattr(self, "_" + oge[0])(p, *oge[1:])

    # ---- öğeler (sanal koordinat)
    def _pencere(self, p, adres):
        r = QRectF(8, 6, self.EN - 16, self.BOY - 12)
        p.setPen(QPen(K.renk("ayrac"), 1.5)); p.setBrush(K.renk("yuzey1")); p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        for i in range(3):
            p.setBrush(K.renk("metin3", .55)); p.drawEllipse(QRectF(24 + i * 16, 18, 8, 8))
        p.setBrush(K.renk("yuzey2")); p.drawRoundedRect(QRectF(96, 14, 330, 18), 9, 9)
        p.setPen(K.renk("metin3")); p.setFont(self._font(10))
        p.drawText(QRectF(108, 14, 310, 18), Qt.AlignVCenter | Qt.AlignLeft, adres)
        p.setPen(QPen(K.renk("ayrac"), 1)); p.drawLine(8, 38, self.EN - 8, 38)

    def _kutu(self, p, x, y, w, h, metin, vurgu, tur):
        r = QRectF(x, y, w, h)
        if tur == "panel":
            p.setPen(QPen(K.renk("ayrac"), 1)); p.setBrush(K.renk("yuzey2", .6)); p.drawRoundedRect(r, 8, 8); return
        if tur == "sekme":
            p.setPen(Qt.NoPen); p.setBrush(K.renk("vurgu", .16) if vurgu else Qt.NoBrush); p.drawRoundedRect(r, 6, 6)
            if vurgu:
                p.setPen(QPen(K.renk("vurgu"), 1.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 6, 6)
        elif tur == "dugme" and vurgu:
            p.setPen(Qt.NoPen); p.setBrush(K.renk("vurgu")); p.drawRoundedRect(r, 8, 8)
        elif tur == "menu":
            p.setPen(Qt.NoPen); p.setBrush(K.renk("vurgu", .16) if vurgu else Qt.NoBrush); p.drawRoundedRect(r, 6, 6)
            if vurgu:
                p.setPen(QPen(K.renk("vurgu"), 1.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 6, 6)
        else:
            p.setPen(QPen(K.renk("vurgu") if vurgu else K.renk("ayrac"), 1.5 if vurgu else 1)); p.setBrush(K.renk("yuzey2"))
            p.drawRoundedRect(r, 6, 6)
        if metin:
            p.setFont(self._font(12, tur == "dugme" and vurgu))
            p.setPen(K.renk("vurgu_ustu") if (tur == "dugme" and vurgu) else K.renk("metin1"))
            p.drawText(r.adjusted(10, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft if tur != "dugme" else Qt.AlignCenter,
                       p.fontMetrics().elidedText(metin, Qt.ElideRight, int(r.width() - 18)))

    def _anahtar(self, p, x, y, acik, vurgu):
        r = QRectF(x, y, 40, 22)
        p.setPen(QPen(K.renk("vurgu"), 1.5) if vurgu else Qt.NoPen)
        p.setBrush(K.renk("vurgu") if acik else K.renk("metin3", .5)); p.drawRoundedRect(r, 11, 11)
        p.setPen(Qt.NoPen); p.setBrush(K.renk("vurgu_ustu") if acik else K.renk("yuzey1"))
        p.drawEllipse(QRectF(x + (21 if acik else 3), y + 3, 16, 16))

    def _onay(self, p, x, y, isaretli, metin, vurgu):
        r = QRectF(x, y, 20, 20)
        p.setPen(QPen(K.renk("vurgu") if vurgu else K.renk("ayrac"), 1.5)); p.setBrush(K.renk("vurgu") if isaretli else K.renk("yuzey2"))
        p.drawRoundedRect(r, 5, 5)
        if isaretli:
            p.setPen(QPen(K.renk("vurgu_ustu"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPolyline([QPointF(x + 5, y + 10), QPointF(x + 9, y + 14), QPointF(x + 15, y + 6)])
        p.setFont(self._font(12, vurgu)); p.setPen(K.renk("metin1") if (isaretli or vurgu) else K.renk("metin3"))
        p.drawText(QRectF(x + 30, y - 2, 420, 24), Qt.AlignVCenter | Qt.AlignLeft, metin)

    def _metin(self, p, x, y, metin, soluk):
        p.setFont(self._font(12 if not soluk else 11.5)); p.setPen(K.renk("metin3") if soluk else K.renk("metin1"))
        p.drawText(QRectF(x, y - 12, self.EN - x - 24, 22), Qt.AlignVCenter | Qt.AlignLeft, metin)

    def _no(self, p, x, y, n):
        p.setPen(Qt.NoPen); p.setBrush(K.renk("vurgu")); p.drawEllipse(QPointF(x, y), 11, 11)
        p.setPen(K.renk("vurgu_ustu")); p.setFont(self._font(12, True))
        p.drawText(QRectF(x - 11, y - 11, 22, 22), Qt.AlignCenter, str(n))

    def _daire(self, p, x, y, r):
        p.setPen(QPen(K.renk("ayrac"), 1.5)); p.setBrush(K.renk("yuzey2")); p.drawEllipse(QPointF(x, y), r, r)
        p.setPen(Qt.NoPen); p.setBrush(K.renk("metin3", .7)); p.drawEllipse(QPointF(x, y - 3), 4, 4); p.drawChord(QRectF(x - 7, y + 1, 14, 12), 0, 180 * 16)

    def _ok(self, p, x1, y1, x2, y2):
        import math
        p.setPen(QPen(K.renk("metin3"), 1.4)); p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        a = math.atan2(y2 - y1, x2 - x1)
        for d in (0.5, -0.5):
            p.drawLine(QPointF(x2, y2), QPointF(x2 - 7 * math.cos(a + d), y2 - 7 * math.sin(a + d)))
