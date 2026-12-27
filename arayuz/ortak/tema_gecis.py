"""Tema geçiş efekti: tema anahtarından (sol alt) sağ üste yayılan, kenarı yanan kâğıt gibi düzensiz bir dalga.
Eski görüntü pencerenin üstünde bir örtüde kalır; dalga büyüdükçe yeni tema açılır. Hata olursa sessizce anında geçişe düşer."""
import math
import os
import random

from PySide6.QtCore import QEasingCurve, QPointF, QSettings, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

SURE_MS = 800
ORNEK = 220                      # kenar noktası sayısı
_AYAR = ("OlayAni", "arayuz"); _ANAHTAR = "tema/gecis_efekti"
_RENK = {  # (parıltı, çekirdek): koyuya geçerken kızıl kor, aydınlığa geçerken altın / sıcak beyaz
    "koyu": ((226, 74, 24), (255, 138, 70)),
    "acik": ((236, 150, 44), (250, 228, 176)),
}


def acik_mi():
    try:
        v = QSettings(*_AYAR).value(_ANAHTAR, True)
        return str(v).lower() not in ("false", "0")
    except Exception:
        return True


def ata(acik):
    a = QSettings(*_AYAR); a.setValue(_ANAHTAR, bool(acik)); a.sync()


def azaltilmis_hareket():
    """Ortam, KDE ya da Windows 'animasyonları azalt' diyorsa True."""
    if os.environ.get("OLAYANI_AZALTILMIS_HAREKET") == "1" or os.environ.get("QT_NO_ANIMATIONS"):
        return True
    try:
        if os.name == "nt":
            import ctypes
            v = ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0):   # SPI_GETCLIENTAREAANIMATION
                return v.value == 0
        else:
            cfg = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
            d = os.path.join(cfg, "kdeglobals")
            if os.path.exists(d):
                f = QSettings(d, QSettings.IniFormat).value("KDE/AnimationDurationFactor")
                return f is not None and float(f) == 0.0
    except Exception:
        pass
    return False


class _Ortu(QWidget):
    def __init__(self, pencere, pm, kaynak):
        super().__init__(pencere)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setGeometry(0, 0, pencere.width(), pencere.height())
        self._pm = pm; self._kaynak = kaynak
        w, h = self.width(), self.height()
        self._o = QPointF(*kaynak) if kaynak else QPointF(0, h)
        self._rmax = max(math.hypot(self._o.x() - x, self._o.y() - y) for x in (0, w) for y in (0, h))
        self._t = 0.0; self._ilerleme = 0.0; self._pts = []; self._kapsam = 0.0; self._rng = random.Random(7); self._kivilcim = []
        self.son_kare_ms = 0.0; self.kare_sayisi = 0

    def _yaricap(self, a, t, ilerleme):
        # düşük frekanslı çok katmanlı gürültü (periyodik: açıya göre) + zamanla kayma + ince titreşim
        n = (0.55 * math.sin(2 * a + 0.9 + 2.1 * t) + 0.35 * math.sin(3 * a + 2.4 - 1.7 * t)
             + 0.22 * math.sin(5 * a + 4.1 + 2.9 * t) + 0.10 * math.sin(11 * a + 1.3 - 5.0 * t)
             + 0.05 * math.sin(23 * a + 0.4 + 9.0 * t))
        genlik = 0.17 * min(1.0, 0.35 + ilerleme * 3)           # başta küçük dalgalanma, sonra belirgin
        return self._rmax * 1.3 * ilerleme * (1 + genlik * n / 1.27)

    def ilerle(self, ilerleme, t):
        """Kenarı hesaplar; en yakın nokta bile pencerenin en uzak köşesini geçtiyse True (örtü kalkabilir)."""
        self._ilerleme = ilerleme; self._t = t
        pts = []; en_az = 1e9
        for i in range(ORNEK):
            a = 2 * math.pi * i / ORNEK
            r = self._yaricap(a, t, ilerleme); en_az = min(en_az, r)
            pts.append(QPointF(self._o.x() + r * math.cos(a), self._o.y() + r * math.sin(a)))
        self._pts = pts; self._kapsam = en_az / self._rmax
        self.update()
        return self._kapsam >= 1.0

    def paintEvent(self, _):
        import time
        if not self._pts:
            return
        t0 = time.perf_counter()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pts = self._pts; poli = QPolygonF(pts + [pts[0]])
        dis = QPainterPath(); dis.setFillRule(Qt.OddEvenFill)
        dis.addRect(0, 0, self.width(), self.height()); dis.addPolygon(poli); dis.closeSubpath()
        p.save(); p.setClipPath(dis); p.drawPixmap(0, 0, self._pm)
        # eski kâğıdın kenarı hafifçe kavrulur (yalnız dışarıda)
        for gen, al in ((22, 22), (10, 34)):
            p.setPen(QPen(QColor(28, 10, 4, al), gen, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPolyline(poli)
        p.restore()
        if self._ilerleme > 0 and self._kapsam < 1.0:
            sonuk = 1.0 if self._kapsam < 0.8 else max(0.0, (1.0 - self._kapsam) / 0.2)
            parilti, cekirdek = _RENK[self._hedef()]
            titrek = 0.82 + 0.18 * math.sin(self._t * 31) * math.sin(self._t * 17 + 1)
            for gen, al, renk in ((20, 26, parilti), (10, 58, parilti), (4.5, 130, cekirdek), (1.6, 235, (255, 246, 220))):
                p.setPen(QPen(QColor(*renk, int(al * sonuk * titrek)), gen, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline(poli)
            self._kivilcimlar(p, pts, cekirdek, sonuk)
        p.end()
        self.son_kare_ms = (time.perf_counter() - t0) * 1000; self.kare_sayisi += 1

    def _hedef(self):
        return self.parent().property("_gecis_hedef") or "koyu"

    def _kivilcimlar(self, p, pts, renk, sonuk):
        r = self._rng; g = self.rect()
        gorunen = [q for q in pts if g.contains(int(q.x()), int(q.y()))]
        if gorunen and len(self._kivilcim) < 26:
            for _ in range(2):
                q = r.choice(gorunen)
                self._kivilcim.append([q.x(), q.y(), r.uniform(-14, 22), r.uniform(-46, -14), 0.0, r.uniform(0.22, 0.42), r.uniform(0.9, 2.0)])
        canli = []
        for k in self._kivilcim:
            k[4] += 0.016; k[0] += k[2] * 0.016; k[1] += k[3] * 0.016
            if k[4] < k[5]:
                yas = 1 - k[4] / k[5]
                p.setPen(Qt.NoPen); p.setBrush(QColor(*renk, int(220 * yas * sonuk)))
                p.drawEllipse(QPointF(k[0], k[1]), k[6] * yas + 0.4, k[6] * yas + 0.4); canli.append(k)
        self._kivilcim = canli


class _Yonetici:
    def __init__(self):
        self.ortuler = []; self.an = None

    def aktif(self):
        return bool(self.ortuler)

    def temizle(self):
        if self.an is not None:
            self.an.stop(); self.an.deleteLater(); self.an = None
        for o in self.ortuler:
            try:
                o.hide(); o.setParent(None); o.deleteLater()
            except RuntimeError:
                pass
        self.ortuler = []

    def baslat(self, hedef):
        """Eski görüntüleri al; temayı uygulayınca çağrılacak 'başlat' işlevini döndürür."""
        self.temizle()
        app = QApplication.instance()
        kaplar = []
        for w in app.topLevelWidgets():
            try:
                if w.isVisible() and w.width() > 80 and w.height() > 80 and w.windowType() not in (Qt.Popup, Qt.ToolTip, Qt.SplashScreen) and not w.isMinimized():
                    kaplar.append((w, w.grab(), self._kaynak(w)))
            except Exception:
                continue
        if not kaplar:
            return None

        def calistir():
            try:
                for w, pm, k in kaplar:
                    w.setProperty("_gecis_hedef", hedef)
                    o = _Ortu(w, pm, k); o.ilerle(0.0, 0.0); o.show(); o.raise_(); self.ortuler.append(o)
                an = QVariantAnimation(); an.setDuration(SURE_MS); an.setStartValue(0.0); an.setEndValue(1.0)
                an.setEasingCurve(QEasingCurve.OutQuad)
                an.valueChanged.connect(lambda v: self._kare(float(v), an))
                an.finished.connect(self.temizle); self.an = an; an.start()
            except Exception:
                self.temizle()
        return calistir

    def _kare(self, v, an):
        t = an.currentTime() / 1000.0
        bitti = True
        for o in self.ortuler:
            try:
                bitti = o.ilerle(v, t) and bitti
            except RuntimeError:
                pass
        if bitti or v >= 1.0:
            self.temizle()

    @staticmethod
    def _kaynak(w):
        from .tema_anahtari import TemaAnahtari
        for a in w.findChildren(TemaAnahtari):
            if a.isVisible():
                c = a.mapTo(w, a.rect().center()); return (c.x(), c.y())
        return None


_yon = _Yonetici()


def baslat(hedef):
    """tema._uygula'dan: efekt kapalı / azaltılmış hareketse None (anında geçiş)."""
    if not acik_mi() or azaltilmis_hareket():
        return None
    try:
        return _yon.baslat(hedef)
    except Exception:
        _yon.temizle(); return None


def aktif():
    return _yon.aktif()


def temizle():
    _yon.temizle()
