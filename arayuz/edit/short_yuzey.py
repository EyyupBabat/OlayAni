"""Edit Konsolu SAĞ yüzey: Short'un CANLI hali (9:16). `CanliCekirdek.plan_kare()` katmanlarını QPainter ile 1080x1920 tuvale çizer
(kamera üstte / oyun altta, altyazı, yazı, yorumlar). Oynatma durunca altyazı / yazı / yorum kutuları doğrudan tutulup sürüklenir;
tıklanan öğe için `secildi(tur, idx)` yayılır (sağ panel o öğeye geçer). Çift tık = metni yerinde yaz."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QLineEdit, QWidget

from arayuz.ortak import tema as T

GEN, YUK = 1080.0, 1920.0
TUT = 12
YAPISMA = 10


def _q(ad, alfa=None):
    c = QColor(T.tok(ad))
    if alfa is not None:
        c.setAlphaF(alfa)
    return c


def satirlara_bol(metin, fm, en):
    out = []
    for ham in str(metin).split("\n"):
        satir = ""
        for k in ham.split():
            deneme = (satir + " " + k).strip()
            if fm.horizontalAdvance(deneme) <= en or not satir:
                satir = deneme
            else:
                out.append(satir)
                satir = k
        out.append(satir)
    return out or [""]


def _altyazi_font(st):
    f = T.font(max(6, int(st["boyut"])), 600)
    f.setBold(True)
    if st.get("yazi_tipi") in QFontDatabase.families():
        f.setFamily(st["yazi_tipi"])
    return f


def _yazi_font(boyut):
    f = T.font(max(6, int(boyut)), 600)
    f.setBold(True)
    return f


class ShortYuzey(QWidget):
    secildi = Signal(str, int)         # ("altyazi"|"yazi"|"yorum", indeks) | ("", -1)
    hata = Signal(str)

    def _tema_sinyali(self, *_):
        self.update()

    def __init__(self, core, depo, parent=None):
        super().__init__(parent)
        self.core, self.depo = core, depo
        self.setMouseTracking(True)
        self.setMinimumSize(90, 160)
        self.setFocusPolicy(Qt.StrongFocus)
        self.guvenli_alan = False
        self.secili = ("", -1)
        self._canvas = QRectF()
        self._k = 1.0
        self._kutular = []            # [(tur, idx, QRectF merkezli kutu tasarım px, aci)] üstteki önde
        self._mod = None
        self._ilk = None
        self._son = None
        self._arka_imza = None
        self._arka = None
        self._duzen = None            # inline düzenleyici
        core.kare_geldi.connect(self.update)
        core.plan_degisti.connect(self.update)
        depo.degisti.connect(self.update)
        T.temaDegisti.connect(self._tema_sinyali)

    # ------------------------------------------------------------ geometri
    def _yerlestir(self):
        sw, sh = self.width(), self.height()
        h = max(40.0, min(sh - 4.0, (sw - 4.0) * 16 / 9))
        w = h * 9 / 16
        self._canvas = QRectF((sw - w) / 2, (sh - h) / 2, w, h)
        self._k = w / GEN

    def _w2d(self, p):
        """widget noktası -> tasarım (1080x1920) noktası."""
        return QPointF((p.x() - self._canvas.left()) / self._k, (p.y() - self._canvas.top()) / self._k)

    # ------------------------------------------------------------ çizim
    def paintEvent(self, e):
        self._yerlestir()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.fillRect(self.rect(), _q("zemin"))
        c = self._canvas
        self._kutular = []
        yol = QPainterPath()
        yol.addRoundedRect(c, 6, 6)
        p.save()
        p.setClipPath(yol)
        p.fillRect(c, QColor(8, 8, 10))
        d = self.core.plan_kare() if self.depo.proje is not None else None
        img = self.core.kare
        if d is None or img is None or img.isNull():
            p.setPen(_q("metin2"))
            p.setFont(T.font(13, 400))
            p.drawText(c, Qt.AlignCenter, "Hazırlanıyor…")
        else:
            self._katmanlar(p, d, img)
            p.translate(c.topLeft())
            p.scale(self._k, self._k)
            self._ustler(p, d)
            if self.guvenli_alan:
                p.fillRect(QRectF(0, 1500, GEN, 420), QColor(0, 0, 0, 90))
                p.fillRect(QRectF(940, 0, 140, 1500), QColor(0, 0, 0, 70))
        p.restore()
        p.setPen(QPen(_q("ayrac"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(c.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        if d is not None and not self.core.oynuyor:
            self._secim_ciz(p)

    def _katmanlar(self, p, d, img):
        c = self._canvas
        iw, ih = float(img.width()), float(img.height())
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        for k in d["katmanlar"]:
            hx, hy, hw, hh = k["hedef_kutu"]
            dst = QRectF(c.left() + hx * c.width(), c.top() + hy * c.height(), hw * c.width(), hh * c.height())
            if k["ad"] == "arka":
                self._arka_ciz(p, img, dst, k)
                continue
            sx, sy, sw, sh = k["kaynak_kutu"]
            p.drawImage(dst, img, QRectF(sx * iw, sy * ih, sw * iw, sh * ih))

    def _arka_ciz(self, p, img, dst, k):
        """Bulanık, karartılmış zemin: kareyi 9:16'ya kırp, küçült, düzgün büyüt (ucuz bulanıklık)."""
        imza = (id(img), img.cacheKey())
        if imza != self._arka_imza:
            iw, ih = img.width(), img.height()
            gw = min(iw, ih * 9 / 16)
            kes = img.copy(int((iw - gw) / 2), 0, int(gw), ih)
            self._arka = kes.scaled(36, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self._arka_imza = imza
        p.drawImage(dst, self._arka)
        a = min(0.85, max(0.0, -float(k.get("parlaklik", -0.3)) * 1.5))
        p.fillRect(dst, QColor(0, 0, 0, int(a * 255)))

    def _ustler(self, p, d):
        """Tasarım uzayında (1080x1920): altyazı, yazı, yorum; tıklama kutularını da biriktirir."""
        pr = self.depo.proje
        st = pr["altyazi"]["stil"]
        for a in d["altyazi"]:
            kutu = self._altyazi_ciz(p, a, st)
            self._kutular.append(("altyazi", self._altyazi_indeksi(a, d), kutu, 0.0))
        for q in d["yazilar"]:
            kutu = self._yazi_ciz(p, q, st)
            self._kutular.append(("yazi", self._yazi_indeksi(q), kutu, 0.0))
        for y in sorted(d["yorumlar"], key=lambda z: z["z"]):
            kutu = self._yorum_ciz(p, y)
            self._kutular.append(("yorum", y.get("_idx", -1), kutu, y["aci"]))

    # --- indeks eşleme (plan çıktısı -> proje listesi)
    def _altyazi_indeksi(self, a, d):
        pc = self.depo.proje["altyazi"]["parcalar"]
        ks = d["kaynak_sn"]
        for i, q in enumerate(pc):
            if q["metin"] == a["metin"] and q["bas"] - 0.05 <= ks < q["bit"] + 0.05:
                return i
        return next((i for i, q in enumerate(pc) if q["metin"] == a["metin"]), -1)

    def _yazi_indeksi(self, q):
        for i, z in enumerate(self.depo.proje["yazilar"]):
            if z["metin"] == q["metin"] and abs(z["x"] - q["x"]) < 1e-6 and abs(z["y"] - q["y"]) < 1e-6:
                return i
        return next((i for i, z in enumerate(self.depo.proje["yazilar"]) if z["metin"] == q["metin"]), -1)

    # --- metin çizimi (tasarım px)
    @staticmethod
    def _kontur(p, metin_satir, font, x, y, renk, kenar, kalinlik, kutu=False):
        yol = QPainterPath()
        yol.addText(x, y, font, metin_satir)
        if not kutu and kalinlik > 0:
            p.setPen(QPen(kenar, kalinlik * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(yol)
        p.setPen(Qt.NoPen)
        p.setBrush(renk)
        p.drawPath(yol)

    def _metin_kutusu(self, p, metin, font, cx, ust, en, st, kutu_rengi=None, gorunen=None, olcek=1.0, orta_ust=False):
        fm = QFontMetrics(font)
        satirlar = satirlara_bol(metin, fm, int(en))
        sh = fm.lineSpacing()
        top = ust - (len(satirlar) * sh / 2 if orta_ust else 0)
        gen = max(fm.horizontalAdvance(s) for s in satirlar) + 24
        yuk = sh * len(satirlar) + 8
        tum = QRectF(cx - gen / 2, top, gen, yuk)
        p.save()
        if olcek != 1.0:
            p.translate(tum.center())
            p.scale(olcek, olcek)
            p.translate(-tum.center())
        if kutu_rengi:
            kc = QColor(kutu_rengi[:7])
            if len(kutu_rengi) == 9:
                kc.setAlpha(int(kutu_rengi[7:9], 16))
            p.setPen(Qt.NoPen)
            p.setBrush(kc)
            p.drawRoundedRect(tum, 10, 10)
        goster = satirlar if gorunen is None else satirlara_bol(" ".join(str(metin).split()[:gorunen]), fm, int(en))
        for i, s in enumerate(goster):
            self._kontur(p, s, font, cx - fm.horizontalAdvance(s) / 2, top + i * sh + fm.ascent(), QColor(st["renk"]), QColor(st["kenar_renk"]),
                         st["kenar_kalinlik"], bool(kutu_rengi))
        p.restore()
        return tum

    def _altyazi_ciz(self, p, a, st):
        f = _altyazi_font(st)
        gor = a["gorunen_kelime"] if a.get("vurgu") == "kelime_kelime" else None
        return self._metin_kutusu(p, a["metin"], f, GEN / 2, a["konum_y"], 900, st, st.get("arka_kutu"), gor, a.get("olcek", 1.0))

    def _yazi_ciz(self, p, q, st):
        f = _yazi_font(q["boyut"])
        s2 = dict(st, renk=q["renk"])
        return self._metin_kutusu(p, q["metin"], f, q["x"], q["y"], 960, s2, None, None, 1.0, orta_ust=True)

    def _yorum_ciz(self, p, y):
        ol = y["olcek"]
        w, h = float(y["w"]) * ol, float(y["h"]) * ol
        p.save()
        p.setOpacity(max(0.0, min(1.0, y["opaklik"])))
        p.translate(y["x"], y["y"])
        p.rotate(y["aci"])
        hedef = QRectF(-w / 2, -h / 2, w, h)
        pm = y.get("pm")
        if pm is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(hedef, pm, QRectF(pm.rect()))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 24, 28, 225))
            p.drawRoundedRect(hedef, 14, 14)
            f = T.font(max(6, int(h * 0.38)), 500)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(hedef.adjusted(14, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(f).elidedText(str(y.get("metin", "")), Qt.ElideRight, int(w - 28)))
        p.restore()
        return QRectF(y["x"] - w / 2, y["y"] - h / 2, w, h)

    # ------------------------------------------------------------ seçim çerçevesi
    def sec_ata(self, tur, idx):
        self.secili = (tur, idx)
        self.update()

    def _secili_kutu(self):
        for tur, idx, r, aci in reversed(self._kutular):
            if (tur, idx) == self.secili:
                return tur, idx, r, aci
        return None

    def _secim_ciz(self, p):
        s = self._secili_kutu()
        if s is None:
            return
        tur, idx, r, aci = s
        p.save()
        p.translate(self._canvas.topLeft())
        p.scale(self._k, self._k)
        p.translate(r.center())
        p.rotate(aci)
        yerel = QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height())
        p.setPen(QPen(_q("vurgu"), 2 / self._k))
        p.setBrush(_q("secim"))
        p.drawRect(yerel)
        if tur in ("yazi", "yorum"):
            u = TUT / self._k
            p.setPen(QPen(_q("zemin"), 1 / self._k))
            p.setBrush(_q("vurgu"))
            for n in self._koseler(yerel):
                p.drawRoundedRect(QRectF(n.x() - u / 2, n.y() - u / 2, u, u), 3 / self._k, 3 / self._k)
        p.restore()

    @staticmethod
    def _koseler(r):
        return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

    # ------------------------------------------------------------ fare
    def _vurgu_bul(self, pt):
        """Tasarım noktası -> (tur, idx, kutu, aci) | None (üstteki önde)."""
        for tur, idx, r, aci in reversed(self._kutular):
            if idx < 0:
                continue
            tr = QTransform()
            tr.translate(r.center().x(), r.center().y())
            tr.rotate(aci)
            ters, ok = tr.inverted()
            if ok and QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height()).adjusted(-6, -6, 6, 6).contains(ters.map(pt)):
                return tur, idx, r, aci
        return None

    def _tutamac(self, pt):
        s = self._secili_kutu()
        if s is None or s[0] not in ("yazi", "yorum"):
            return None
        tur, idx, r, aci = s
        tr = QTransform()
        tr.translate(r.center().x(), r.center().y())
        tr.rotate(aci)
        ters, _ = tr.inverted()
        yp = ters.map(pt)
        yerel = QRectF(-r.width() / 2, -r.height() / 2, r.width(), r.height())
        pay = max(TUT, 22 / self._k)
        for n in self._koseler(yerel):
            if abs(yp.x() - n.x()) <= pay and abs(yp.y() - n.y()) <= pay:
                return True
        return False

    def mousePressEvent(self, e):
        self.setFocus()
        if self._duzen is not None:
            self._duzen_bitir(True)
        if self.depo.proje is None or e.button() != Qt.LeftButton or self.core.oynuyor:
            return
        pt = self._w2d(e.position())
        if self._tutamac(pt):
            tur, idx, r, aci = self._secili_kutu()
            self._mod = ("boyut", tur, idx, r, pt)
            self._ilk = self.depo.surukle_basla()
            return
        h = self._vurgu_bul(pt)
        if h is None:
            self._mod = None
            self.secili = ("", -1)
            self.secildi.emit("", -1)
            self.update()
            return
        tur, idx, r, aci = h
        self.secili = (tur, idx)
        self.secildi.emit(tur, idx)
        self._mod = ("tasi", tur, idx, r, pt)
        self._ilk = self.depo.surukle_basla()
        self._son = pt
        self.update()

    def mouseMoveEvent(self, e):
        pt = self._w2d(e.position())
        if self._mod is None:
            if self.core.oynuyor or self.depo.proje is None:
                self.setCursor(Qt.ArrowCursor)
            elif self._tutamac(pt):
                self.setCursor(Qt.SizeFDiagCursor)
            else:
                self.setCursor(Qt.SizeAllCursor if self._vurgu_bul(pt) else Qt.ArrowCursor)
            return
        kip, tur, idx, r, pt0 = self._mod
        if kip == "tasi":
            dx, dy = pt.x() - self._son.x(), pt.y() - self._son.y()
            self._son = pt
            self._tasi(tur, idx, dx, dy)
        else:
            self._boyutla(tur, idx, r, pt)

    def _tasi(self, tur, idx, dx, dy):
        def fn(pr):
            try:
                if tur == "altyazi":
                    st = pr["altyazi"]["stil"]
                    st["konum_y"] = int(min(1700, max(0, round(st["konum_y"] + dy))))
                elif tur == "yazi":
                    q = pr["yazilar"][idx]
                    q["x"], q["y"] = int(round(min(GEN, max(0, q["x"] + dx)))), int(round(min(YUK, max(0, q["y"] + dy))))
                elif tur == "yorum":
                    o = pr["yorumlar"]["ogeler"][idx]
                    o["x"], o["y"] = round(o.get("x", GEN / 2) + dx, 1), round(o.get("y", YUK / 2) + dy, 1)
            except (IndexError, KeyError):
                pass
        self.depo.gecici(fn)

    def _boyutla(self, tur, idx, r, pt):
        c = r.center()
        d0 = max(8.0, ((self._mod[4].x() - c.x()) ** 2 + (self._mod[4].y() - c.y()) ** 2) ** 0.5)
        d1 = ((pt.x() - c.x()) ** 2 + (pt.y() - c.y()) ** 2) ** 0.5
        oran = min(4.0, max(0.2, d1 / d0))
        ilk = self._ilk

        def fn(pr):
            try:
                if tur == "yazi":
                    pr["yazilar"][idx]["boyut"] = int(min(300, max(12, round(ilk["yazilar"][idx]["boyut"] * oran))))
                elif tur == "yorum":
                    o0 = ilk["yorumlar"]["ogeler"][idx]
                    o = pr["yorumlar"]["ogeler"][idx]
                    w0 = float(o0.get("w", 760))
                    h0 = float(o0.get("h", 110))
                    o["w"], o["h"] = round(min(1060.0, max(80.0, w0 * oran)), 1), round(min(1060.0, max(80.0, w0 * oran)) * h0 / w0, 1)
            except (IndexError, KeyError):
                pass
        self.depo.gecici(fn)

    def mouseReleaseEvent(self, e):
        if self._mod is None:
            return
        tur = self._mod[1]
        ad = {"altyazi": "Altyazı konumu", "yazi": "Yazıyı taşı", "yorum": "Yorumu taşı"}.get(tur, "Taşı")
        if self._mod[0] == "boyut":
            ad = {"yazi": "Yazı boyutu", "yorum": "Yorum boyutu"}.get(tur, "Boyut")
        self.depo.surukle_bitir(ad, self._ilk)
        self._mod = self._ilk = self._son = None
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.core.oynuyor or self.depo.proje is None:
            return
        h = self._vurgu_bul(self._w2d(e.position()))
        if h:
            self._duzen_ac(h[0], h[1], h[2], h[3])

    # ------------------------------------------------------------ yerinde metin düzenleme
    def _duzen_ac(self, tur, idx, r, aci):
        pr = self.depo.proje
        try:
            metin = {"altyazi": lambda: pr["altyazi"]["parcalar"][idx]["metin"], "yazi": lambda: pr["yazilar"][idx]["metin"],
                     "yorum": lambda: pr["yorumlar"]["ogeler"][idx].get("metin", "")}[tur]()
        except (IndexError, KeyError):
            return
        self._duzen_bitir(False)
        w = QLineEdit(metin, self)
        w.setAccessibleName("Metni düzenle")
        k = self._canvas.width() / GEN
        gen = max(140, int(r.width() * k) + 16)
        w.setGeometry(int(self._canvas.left() + r.center().x() * k - gen / 2), int(self._canvas.top() + r.center().y() * k - 16), gen, 32)
        w.setMaxLength(120)
        w.selectAll()
        w.show()
        w.setFocus()
        self._duzen = (w, tur, idx)
        w.returnPressed.connect(lambda: self._duzen_bitir(True))
        w.editingFinished.connect(lambda: self._duzen_bitir(True))

    def _duzen_bitir(self, kaydet):
        if self._duzen is None:
            return
        w, tur, idx = self._duzen
        self._duzen = None
        metin = w.text().strip()
        w.hide()
        w.deleteLater()
        if not kaydet or not metin:
            return

        def fn(pr):
            try:
                if tur == "altyazi":
                    pr["altyazi"]["parcalar"][idx]["metin"] = metin
                elif tur == "yazi":
                    pr["yazilar"][idx]["metin"] = metin
                elif tur == "yorum":
                    pr["yorumlar"]["ogeler"][idx]["metin"] = metin
            except (IndexError, KeyError):
                pass
        self.depo.uygula("Metni değiştir", fn, f"metin_{tur}_{idx}")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and (self.secili[0] or self._duzen is not None):
            if self._duzen is not None:
                self._duzen_bitir(False)
            else:
                self.secili = ("", -1)
                self.secildi.emit("", -1)
                self.update()
            e.accept()
            return
        super().keyPressEvent(e)
