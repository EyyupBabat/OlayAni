"""Alt zaman şeridi: her kutunun girişi küçük blok (sürükle = giriş zamanı, sağ kenar = giriş süresi). Cetvele tıklamak oynatma noktasını koyar."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from arayuz.ortak import tema as T
from olayani.medya import yorum_anim as ya
from .model import gorunen_metin

CETVEL = 22
SATIR = 20
ARA = 3


def sn_metni(t):
    t = max(0.0, t)
    return f"{int(t // 60)}:{t % 60:04.1f}".replace(".", ",")


class ZamanSeridi(QWidget):
    secildi = Signal(str)
    zaman_istendi = Signal(float)                     # oynatma noktasını bu sn'ye koy
    suruklendi = Signal(str, str, float, bool)        # kimlik, "gecikme"|"sure", değer, bitti

    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model
        self.oynatma = None
        self._tut = None
        self._kaydir = 0
        self._bloklar = []
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        model.degisti.connect(lambda *_: (self._boy_ayarla(), self.update()))
        self._boy_ayarla()
        from arayuz.ortak.f2_tok import tema_izle
        tema_izle(self, self.update)
        model.secim_degisti.connect(lambda *_: self.update())

    def _boy_ayarla(self):
        satir = len({s for _, s, _, _ in self._seritler()}) or 1
        self.setFixedHeight(CETVEL + min(2, satir) * (SATIR + ARA) + 8)

    # ---- yerleşim
    def _toplam(self):
        return self.model.sure()

    def _x(self, t):
        return 12 + t / self._toplam() * (self.width() - 24)

    def _t(self, x):
        return (x - 12) / max(1, self.width() - 24) * self._toplam()

    def _seritler(self):
        """Üst üste binmeyen blokları aynı satıra paketler: [(kimlik, satir, bas, bit_gorunur)]."""
        olcek = self._toplam()
        sirali = sorted(self.model.ogeler, key=lambda o: o["gecikme"])
        son = []
        out = []
        for o in sirali:
            bas = o["gecikme"]
            bit = bas + max(0.35, o["giris"]["sure"]) + 0.05
            satir = next((i for i, e in enumerate(son) if e <= bas), len(son))
            if satir == len(son):
                son.append(0)
            son[satir] = bit
            out.append((o, satir, bas, bit))
        return out

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(600, CETVEL + 3 * (SATIR + ARA) + 8)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(T.tok('yuzey1')))
        toplam = self._toplam()
        f = QFont(T.SANS); f.setPixelSize(12)
        p.setFont(f)
        adim = 1 if toplam <= 12 else 2 if toplam <= 30 else 5
        t = 0
        while t <= toplam + 1e-6:
            x = self._x(t)
            p.setPen(QPen(QColor(T.tok('ayrac')), 1))
            p.drawLine(int(x), CETVEL - 4, int(x), h)
            p.setPen(QColor(T.tok('metin2')))
            yazi = f"{t:g}s"
            gen = p.fontMetrics().horizontalAdvance(yazi)
            if x + 3 + gen > w - 2:                          # son etiket sağ kenarda kesilmesin: çizginin soluna
                p.drawText(QRectF(x - 3 - gen, 2, gen + 2, CETVEL - 4), Qt.AlignLeft | Qt.AlignVCenter, yazi)
            else:
                p.drawText(QRectF(x + 3, 2, gen + 2, CETVEL - 4), Qt.AlignLeft | Qt.AlignVCenter, yazi)
            t += adim
        self._bloklar = []
        sec = self.model.secili
        for o, satir, bas, bit in self._seritler():
            y = CETVEL + 4 + satir * (SATIR + ARA) - self._kaydir
            if y + SATIR < CETVEL or y > h:
                continue
            r = QRectF(self._x(bas), y, max(14.0, self._x(bit) - self._x(bas)), SATIR)
            self._bloklar.append((o["id"], r))
            # kalış kuyruğu
            b = ya.bitis_sn(o)
            if b is not None and b > bit:
                p.setPen(Qt.NoPen)
                p.setBrush(T.renk_a(T.tok('vurgu'), .25))
                p.drawRoundedRect(QRectF(r.right(), y + 6, self._x(b) - r.right(), SATIR - 12), 3, 3)
            secili = o["id"] == sec
            p.setPen(QPen(QColor(T.tok('vurgu')) if secili else QColor(T.tok('vurgu')), 2 if secili else 1))
            p.setBrush(QColor(T.tok('vurgu')) if secili else T.renk_a(T.tok('vurgu'), .75))
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor("#fff"))
            fm = QFontMetricsF(f)
            p.drawText(r.adjusted(5, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(gorunen_metin(o.get("metin") or "") or o["id"], Qt.ElideRight, max(0, r.width() - 12)))
        if self.oynatma is not None:
            x = self._x(self.oynatma)
            p.setPen(QPen(QColor(T.tok('vurgu')), 2))
            p.drawLine(int(x), 0, int(x), h)
            p.setBrush(QColor(T.tok('vurgu'))); p.setPen(Qt.NoPen)
            p.drawRect(QRectF(x - 5, 0, 10, 5))

    # ---- fare
    def _blok_bul(self, x, y):
        for kimlik, r in reversed(self._bloklar):
            if r.adjusted(-2, -2, 2, 2).contains(x, y):
                return kimlik, ("sure" if x >= r.right() - 6 and r.width() > 22 else "gecikme"), r
        return None

    def mousePressEvent(self, e):
        x, y = e.position().x(), e.position().y()
        if e.button() != Qt.LeftButton:
            return
        if y < CETVEL:
            self.zaman_istendi.emit(max(0.0, min(self._toplam(), self._t(x))))
            self._tut = ("cetvel",)
            return
        b = self._blok_bul(x, y)
        if b:
            kimlik, mod, r = b
            self.secildi.emit(kimlik)
            o = self.model.oge(kimlik)
            self._tut = (mod, kimlik, x, o["gecikme"], o["giris"]["sure"])
        else:
            self.secildi.emit("")

    def mouseMoveEvent(self, e):
        x, y = e.position().x(), e.position().y()
        if self._tut is None:
            b = self._blok_bul(x, y)
            self.setCursor(Qt.SizeHorCursor if b and b[1] == "sure" else Qt.OpenHandCursor if b else Qt.ArrowCursor)
            return
        if self._tut[0] == "cetvel":
            self.zaman_istendi.emit(max(0.0, min(self._toplam(), self._t(x))))
            return
        mod, kimlik, x0, g0, s0 = self._tut
        dt = self._t(x) - self._t(x0)
        if mod == "gecikme":
            self.suruklendi.emit(kimlik, "gecikme", max(0.0, round((g0 + dt) / 0.05) * 0.05), False)
        else:
            self.suruklendi.emit(kimlik, "sure", max(0.1, min(3.0, round((s0 + dt) / 0.05) * 0.05)), False)

    def mouseReleaseEvent(self, e):
        t, self._tut = self._tut, None
        if t and t[0] != "cetvel":
            o = self.model.oge(t[1])
            if o:
                self.suruklendi.emit(t[1], t[0], o["gecikme"] if t[0] == "gecikme" else o["giris"]["sure"], True)

    def wheelEvent(self, e):
        satir = len(set(s for _, s, _, _ in self._seritler()))
        mak = max(0, satir * (SATIR + ARA) + CETVEL + 8 - self.height())
        self._kaydir = max(0, min(mak, self._kaydir - (SATIR if e.angleDelta().y() > 0 else -SATIR)))
        self.update()

    def oynatma_ata(self, t):
        self.oynatma = t
        self.update()
