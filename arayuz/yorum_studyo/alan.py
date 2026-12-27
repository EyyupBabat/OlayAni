"""Düzenleme alanı: 9:16 kare (1080x1920 sahne birimi) + etrafında ekran dışı alan. Kutular, giriş okları, yerinde metin düzenleme.
Animasyon önizlemesi YALNIZCA olayani.medya.yorum_anim.konum ile hesaplanır (render ile birebir)."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QCursor)
from PySide6.QtWidgets import (QApplication, QGraphicsObject, QGraphicsScene, QGraphicsView, QLineEdit)

from arayuz.ortak import tema as T
from olayani.medya import yorum_anim as ya
from .model import gorunen_metin

W, H = ya.TUVAL
PAY = 1080                     # karenin her yanında bir kare genişliği ekran dışı alan
SAHNE = QRectF(-PAY, -PAY, W + 2 * PAY, H + 2 * PAY)
MIME = "application/x-olayani-yorum"
YON_SIRASI = ["sol_ust", "ust", "sag_ust", "sol", None, "sag", "sol_alt", "alt", "sag_alt"]
YON_AD = {"sag": "sağ", "sol": "sol", "ust": "üst", "alt": "alt", "sag_ust": "sağ üst", "sol_ust": "sol üst", "sag_alt": "sağ alt", "sol_alt": "sol alt"}
TUR_AD = {"ansizin": "Ansızın", "isinlanma": "Işınlan", "kayarak": "Yavaş kay", "belirme": "Belir", "sarsintili": "Sarsıntılı",
          "ziplama": "Zıpla", "ekran_disindan": "Ekran dışından", "yigin": "Yığın"}


def _fmt(v):
    return f"{v:.1f}".replace(".", ",")


class KutuOgesi(QGraphicsObject):
    """Bir yorum kutusu. Yerel koordinat: merkez (0,0); konum = kutu merkezi."""
    sec_istendi = Signal(str)
    duzenle_istendi = Signal(str)
    tasindi = Signal(str, float, float, bool)      # kimlik, x, y, bitti
    olcek_istendi = Signal(str, float, bool)

    def __init__(self, oge, olay_klasoru):
        super().__init__()
        self.oge = oge
        self.kimlik = oge["id"]
        self._klasor = Path(olay_klasoru) if olay_klasoru else None
        self._pm = None
        self._pm_yol = None
        self._tut = None
        self._yakala = None
        self.setFlag(QGraphicsObject.ItemIsSelectable, False)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.OpenHandCursor)
        self.yenile(oge)

    # ---- veri
    def yenile(self, oge):
        self.oge = oge
        self.prepareGeometryChange()
        self.setZValue(float(oge.get("z", 0)))
        self.setScale(float(oge.get("olcek", 1.0)))
        self.setRotation(float(oge.get("aci", 0.0)))
        self.setPos(float(oge["x"]), float(oge["y"]))
        self._yukle_png()
        self.update()

    @staticmethod
    def anahtar(oge):
        return (oge.get("metin") or "", oge.get("nick") or "", oge.get("nick_renk") or "")

    def png_ata(self, yol, anahtar=None):
        """Çalışan iş parçacığının ürettiği Kick görünümlü PNG'yi gösterir (anahtar uyuşmuyorsa eski sonuçtur, yok sayılır)."""
        if anahtar is not None and anahtar != self.anahtar(self.oge):
            return
        pm = QPixmap(str(yol))
        self._pm = pm if not pm.isNull() else None
        self._pm_yol = str(yol)
        self._anahtar = self.anahtar(self.oge)
        self.update()

    def _yukle_png(self):
        if self.oge.get("metin"):
            if getattr(self, "_anahtar", None) != self.anahtar(self.oge):
                self._pm = None            # yeni metin: PNG gelene dek yedek kutu görünür
                self._pm_yol = None
            return
        yol = self._klasor / self.oge["png"] if (self._klasor and self.oge.get("png")) else None
        if yol is None:
            self._pm, self._pm_yol = None, None
        elif str(yol) != self._pm_yol:
            pm = QPixmap(str(yol))
            self._pm = pm if not pm.isNull() else None
            self._pm_yol = str(yol)

    def _zoom(self):
        v = self.scene().views()[0] if self.scene() and self.scene().views() else None
        return (v.transform().m11() if v else 0.2) * max(0.05, self.scale())

    def _tutamaklar(self):
        w, h = self.oge["w"], self.oge["h"]
        s = 4.5 / self._zoom()
        pts = {"nw": (-w / 2, -h / 2), "n": (0, -h / 2), "ne": (w / 2, -h / 2), "w": (-w / 2, 0),
               "e": (w / 2, 0), "sw": (-w / 2, h / 2), "s": (0, h / 2), "se": (w / 2, h / 2)}
        return {k: QRectF(x - s, y - s, 2 * s, 2 * s) for k, (x, y) in pts.items()}

    def boundingRect(self):
        w, h = self.oge["w"], self.oge["h"]
        m = 30 / max(0.02, self._zoom() if self.scene() else 0.2)
        return QRectF(-w / 2 - m, -h / 2 - m, w + 2 * m, h + 2 * m)

    def shape(self):
        p = QPainterPath()
        w, h = self.oge["w"], self.oge["h"]
        p.addRect(QRectF(-w / 2, -h / 2, w, h))
        if self.secili():
            for r in self._tutamaklar().values():
                p.addRect(r)
        return p

    def secili(self):
        return bool(getattr(self, "_secili", False))

    def sec_ata(self, v):
        self._secili = bool(v)
        self.prepareGeometryChange()
        self.update()

    # ---- çizim
    def paint(self, p, opt, widget=None):
        w, h = self.oge["w"], self.oge["h"]
        r = QRectF(-w / 2, -h / 2, w, h)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self._pm is not None:
            p.drawPixmap(r, self._pm, QRectF(self._pm.rect()))
        else:
            self._yedek_ciz(p, r)
        if self.secili():
            z = self._zoom()
            p.setPen(QPen(QColor(T.tok('vurgu')), 2.5 / z))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-4 / z, -4 / z, 4 / z, 4 / z), 10 / z, 10 / z)
            p.setPen(QPen(QColor(T.tok('zemin')), 1.2 / z))
            p.setBrush(QColor(T.tok('vurgu')))
            for k, tr in self._tutamaklar().items():
                p.drawRect(tr)

    def _yedek_ciz(self, p, r):
        """Gerçek PNG yokken (ya da hazırlanırken) Kick görünümüne benzer yedek kutu."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(11, 14, 17, 215))
        p.drawRoundedRect(r, 26, 26)
        f = QFont(T.SANS)
        f.setPixelSize(max(24, int(min(72, r.height() * 0.5))))
        nick = str(self.oge.get("nick") or "izleyici") + ":"
        renk = QColor(self.oge.get("nick_renk") or T.NICKRENK_VARSAYILAN)
        fb = QFont(f); fb.setBold(True)
        fm_b, fm = QFontMetricsF(fb), QFontMetricsF(f)
        x = r.left() + 26
        y = r.center().y() + fm.ascent() / 2 - fm.descent() / 2
        p.setFont(fb); p.setPen(renk)
        p.drawText(QPointF(x, y), nick)
        x += fm_b.horizontalAdvance(nick + " ")
        p.setFont(f); p.setPen(QColor(T.tok("metin1")))
        metin = gorunen_metin(self.oge.get("metin") or "") or "Yorum"
        mevcut = r.right() - 26 - x
        p.drawText(QPointF(x, y), fm.elidedText(metin, Qt.ElideRight, max(40, mevcut)))

    # ---- fare
    def _tutamak_bul(self, pos):
        if not self.secili():
            return None
        for k, r in self._tutamaklar().items():
            if r.contains(pos):
                return k
        return None

    def hoverMoveEvent(self, e):
        k = self._tutamak_bul(e.pos())
        if k:
            self.setCursor({"nw": Qt.SizeFDiagCursor, "se": Qt.SizeFDiagCursor, "ne": Qt.SizeBDiagCursor, "sw": Qt.SizeBDiagCursor,
                            "n": Qt.SizeVerCursor, "s": Qt.SizeVerCursor, "e": Qt.SizeHorCursor, "w": Qt.SizeHorCursor}[k])
        else:
            self.setCursor(Qt.OpenHandCursor)
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            e.ignore()
            return
        self.sec_istendi.emit(self.kimlik)
        k = self._tutamak_bul(e.pos())
        merkez = self.scenePos()
        if k:
            d0 = math.hypot(e.scenePos().x() - merkez.x(), e.scenePos().y() - merkez.y())
            self._yakala = ("olcek", max(1.0, d0), float(self.oge.get("olcek", 1.0)))
        else:
            self._yakala = ("tasi", e.scenePos() - merkez)
            self.setCursor(Qt.ClosedHandCursor)
        e.accept()

    def mouseMoveEvent(self, e):
        if not self._yakala:
            return
        if self._yakala[0] == "olcek":
            m = self.scenePos()
            d = math.hypot(e.scenePos().x() - m.x(), e.scenePos().y() - m.y())
            self.olcek_istendi.emit(self.kimlik, max(0.2, min(4.0, self._yakala[2] * d / self._yakala[1])), False)
        else:
            q = e.scenePos() - self._yakala[1]
            self.tasindi.emit(self.kimlik, q.x(), q.y(), False)

    def mouseReleaseEvent(self, e):
        y, self._yakala = self._yakala, None
        self.setCursor(Qt.OpenHandCursor)
        if not y:
            return
        if y[0] == "olcek":
            self.olcek_istendi.emit(self.kimlik, float(self.oge.get("olcek", 1.0)), True)
        else:
            self.tasindi.emit(self.kimlik, self.oge["x"], self.oge["y"], True)

    def mouseDoubleClickEvent(self, e):
        self.duzenle_istendi.emit(self.kimlik)


class OkOgesi(QGraphicsObject):
    """Kutunun ekran dışındaki başlangıcından kare içindeki yerine giriş oku. Kuyruğu sürükleyerek yön seçilir."""
    yon_istendi = Signal(str, str, bool)           # kimlik, yön, bitti

    def __init__(self, kimlik):
        super().__init__()
        self.kimlik = kimlik
        self.a = QPointF(); self.b = QPointF()
        self.etiket = ""
        self.vurgulu = False
        self.surukle_izin = False
        self._tut = False
        self.setZValue(9000)
        self.setAcceptHoverEvents(True)

    def ata(self, a, b, etiket, vurgulu, surukle_izin):
        self.prepareGeometryChange()
        self.a, self.b, self.etiket, self.vurgulu, self.surukle_izin = a, b, etiket, vurgulu, surukle_izin
        self.update()

    def _z(self):
        v = self.scene().views()[0] if self.scene() and self.scene().views() else None
        return max(0.03, v.transform().m11() if v else 0.2)

    def boundingRect(self):
        m = 160 / self._z()
        return QRectF(self.a, self.b).normalized().adjusted(-m, -m, m, m)

    def shape(self):
        p = QPainterPath()
        if self.surukle_izin and self.vurgulu:
            r = 14 / self._z()
            p.addEllipse(self.a, r, r)
        return p

    def paint(self, p, opt, widget=None):
        z = self._z()
        if (self.b - self.a).manhattanLength() < 20:
            return
        renk = QColor(T.tok('vurgu_metin') if self.vurgulu else T.tok('vurgu'))
        renk.setAlphaF(1.0 if self.vurgulu else 0.45)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(renk, (3.2 if self.vurgulu else 2.0) / z, Qt.SolidLine, Qt.RoundCap))
        dx, dy = self.b.x() - self.a.x(), self.b.y() - self.a.y()
        n = math.hypot(dx, dy)
        ux, uy = dx / n, dy / n
        uc = QPointF(self.b.x() - ux * 60, self.b.y() - uy * 60)            # ok ucu kutunun kenarında biter
        p.drawLine(self.a, uc)
        s = 11 / z
        ok = QPolygonF([uc, QPointF(uc.x() - ux * s * 1.6 - uy * s, uc.y() - uy * s * 1.6 + ux * s),
                        QPointF(uc.x() - ux * s * 1.6 + uy * s, uc.y() - uy * s * 1.6 - ux * s)])
        p.setBrush(renk); p.setPen(Qt.NoPen)
        p.drawPolygon(ok)
        if self.surukle_izin and self.vurgulu:
            p.setBrush(QColor(T.tok('vurgu'))); p.setPen(QPen(QColor(T.tok('zemin')), 1.5 / z))
            p.drawEllipse(self.a, 9 / z, 9 / z)
        if self.vurgulu and self.etiket:
            f = QFont(T.SANS); f.setPixelSize(max(12, int(12 / z))); f.setWeight(QFont.DemiBold)
            fm = QFontMetricsF(f)
            gen = fm.horizontalAdvance(self.etiket) + 16 / z
            uzun = math.hypot(uc.x() - self.a.x(), uc.y() - self.a.y())
            if uzun * z < 90:                      # ok kısa: etiket sığmaz, ipucuna bırak (üzerine gelince görünür)
                self.setToolTip(self.etiket)
                return
            self.setToolTip("")
            # etiket okun yanında (dik yönde kaydırılmış), kuyruğa yakın; oka binmez
            nx, ny = -uy, ux
            if ny > 0:
                nx, ny = -nx, -ny                  # her zaman yukarı bakan yan
            mid = QPointF(self.a.x() + (uc.x() - self.a.x()) * 0.3 + nx * 26 / z, self.a.y() + (uc.y() - self.a.y()) * 0.3 + ny * 26 / z)
            r = QRectF(0, 0, gen, fm.height() + 8 / z)
            r.moveCenter(mid)
            p.setBrush(QColor(11, 14, 17, 235)); p.setPen(QPen(renk, 1 / z))
            p.drawRoundedRect(r, 6 / z, 6 / z)
            p.setFont(f); p.setPen(QColor(T.tok('metin1')))
            p.drawText(r, Qt.AlignCenter, self.etiket)

    def mousePressEvent(self, e):
        self._tut = self.surukle_izin
        e.accept()

    def mouseMoveEvent(self, e):
        if self._tut:
            self._yon_yolla(e.scenePos(), False)

    def mouseReleaseEvent(self, e):
        if self._tut:
            self._yon_yolla(e.scenePos(), True)
        self._tut = False

    def _yon_yolla(self, nokta, bitti):
        dx, dy = nokta.x() - self.b.x(), nokta.y() - self.b.y()
        if math.hypot(dx, dy) < 5:
            return
        en, ad = -2.0, "sol"
        for yon, (ux, uy) in ya._BIRIM.items():
            c = (dx * ux + dy * uy) / (math.hypot(dx, dy) * math.hypot(ux, uy))
            if c > en:
                en, ad = c, yon
        self.yon_istendi.emit(self.kimlik, ad, bitti)


class AlanSahnesi(QGraphicsScene):
    pass


class AlanGorunumu(QGraphicsView):
    """Sürükle-bırak, yakınlaştırma (tekerlek), kaydırma (orta tuş), yerinde metin düzenleme."""
    kutu_secildi = Signal(str)
    kutu_tasindi = Signal(str, float, float, bool)
    kutu_olcek = Signal(str, float, bool)
    kutu_duzenlendi = Signal(str, str)
    yon_istendi = Signal(str, str, bool)
    havuzdan_birakildi = Signal(int, float, float)
    bos_tiklandi = Signal()

    def __init__(self, olay_klasoru, parent=None):
        super().__init__(parent)
        self._klasor = olay_klasoru
        self.sahne = AlanSahnesi(self)
        self.sahne.setSceneRect(SAHNE)
        self.setScene(self.sahne)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setAcceptDrops(True)
        self.setMinimumSize(320, 220)
        self._arka = None
        self.kutular: dict[str, KutuOgesi] = {}
        self.oklar: dict[str, OkOgesi] = {}
        self._oynuyor = False
        self._orta = None
        self._elle_yakin = False
        self._edit = None
        self._ipucu = False
        from arayuz.ortak.f2_tok import tema_izle
        tema_izle(self, lambda: (self.viewport().update(), self.sahne.update()))

    # ---- içerik
    def arka_ata(self, pm: QPixmap | None):
        self._arka = pm
        self.viewport().update()

    def uyar(self):
        """Kareyi (ve çevresindeki ekran dışı alanın bir kısmını) pencereye sığdırır."""
        self.fitInView(QRectF(-W * 0.62, -H * 0.05, W * 2.24, H * 1.10), Qt.KeepAspectRatio)
        self._elle_yakin = False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self._elle_yakin:
            self.uyar()

    def esitle(self, ogeler, secili):
        """Model → sahne: kutu ve ok öğelerini oluştur/güncelle/sil."""
        kimlikler = {o["id"] for o in ogeler}
        for k in [k for k in self.kutular if k not in kimlikler]:
            self.sahne.removeItem(self.kutular.pop(k))
            self.sahne.removeItem(self.oklar.pop(k))
        for o in ogeler:
            k = self.kutular.get(o["id"])
            if k is None:
                k = KutuOgesi(o, self._klasor)
                k.sec_istendi.connect(self.kutu_secildi)
                k.tasindi.connect(self.kutu_tasindi)
                k.olcek_istendi.connect(self.kutu_olcek)
                k.duzenle_istendi.connect(self.metin_duzenle)
                self.sahne.addItem(k)
                self.kutular[o["id"]] = k
                ok = OkOgesi(o["id"])
                ok.yon_istendi.connect(self.yon_istendi)
                self.sahne.addItem(ok)
                self.oklar[o["id"]] = ok
            if not self._oynuyor:
                k.yenile(o)
            else:
                k.oge = o
        self.secim_ata(secili)
        if not self._oynuyor:
            self.oklari_guncelle(ogeler, secili)

    def secim_ata(self, kimlik):
        for k, it in self.kutular.items():
            it.sec_ata(k == kimlik)

    def oklari_guncelle(self, ogeler, secili):
        for o in ogeler:
            ok = self.oklar.get(o["id"])
            if ok is None:
                continue
            n = ya.normallestir(o)
            tur = n["giris"]["tur"]
            hedef = QPointF(n["x"], n["y"])
            ok.setVisible(not self._oynuyor)
            if tur in ("ekran_disindan", "kayarak", "yigin"):
                x0, y0 = ya.konum(ya.hazirla([n])[0], n["gecikme"])[:2]
                bas = QPointF(x0, y0)
                et = f"{TUR_AD[tur]} · {YON_AD.get(n['giris'].get('yon', ''), '')} · {_fmt(n['giris']['sure'])} sn".replace(" ·  ·", " ·")
                ok.ata(bas, hedef, et, o["id"] == secili, tur in ("ekran_disindan", "kayarak"))
            else:
                ok.ata(hedef, hedef, "", False, False)

    # ---- animasyon (tek kaynak: yorum_anim.konum)
    def zamani_goster(self, t, ogeler):
        """t (sn) anındaki görüntü. t None → düzenleme görünümü."""
        if t is None:
            self._oynuyor = False
            for o in ogeler:
                k = self.kutular.get(o["id"])
                if k:
                    k.setOpacity(1.0)
                    k.yenile(o)
            self.oklari_guncelle(ogeler, "")
            self.esitle(ogeler, "")
            return
        self._oynuyor = True
        hazir = ya.hazirla(ogeler)
        for i, o in enumerate(hazir):
            k = self.kutular.get(o["id"])
            if not k:
                continue
            x, y, op, ol, aci = ya.konum(o, t)
            k.setPos(x, y); k.setOpacity(op); k.setScale(ol); k.setRotation(aci)
            k.setZValue(float(o["z"]))
            k.sec_ata(False)
        for ok in self.oklar.values():
            ok.setVisible(False)

    # ---- yerinde metin
    def metin_duzenle(self, kimlik):
        k = self.kutular.get(kimlik)
        if not k or self._oynuyor:
            return
        self.metin_duzenle_bitir(False)
        r = self.mapFromScene(k.mapToScene(QRectF(-k.oge["w"] / 2, -k.oge["h"] / 2, k.oge["w"], k.oge["h"]))).boundingRect()
        r = r.adjusted(-2, -2, 2, 2)
        r.setHeight(max(r.height(), 38)); r.setWidth(max(r.width(), 180))
        le = QLineEdit(self.viewport())
        le.setText(k.oge.get("metin") or "")
        le.setPlaceholderText("Yorumu yaz…")
        le.setGeometry(r)
        le.setStyleSheet(f"QLineEdit {{ background:{T.tok('yuzey2')}; border:2px solid {T.tok('vurgu')}; border-radius:8px; padding:0 10px; min-height:0; }}")
        le.setMaxLength(200)
        le.returnPressed.connect(lambda: self.metin_duzenle_bitir(True))
        le.show(); le.setFocus(); le.selectAll()
        le.installEventFilter(self)
        self._edit = (kimlik, le)

    def metin_duzenle_bitir(self, kaydet):
        if not self._edit:
            return
        kimlik, le = self._edit
        self._edit = None
        metin = le.text().strip()
        le.removeEventFilter(self)
        le.hide(); le.deleteLater()
        if kaydet and metin:
            self.kutu_duzenlendi.emit(kimlik, metin)
        self.setFocus()

    def duzenleniyor(self):
        return self._edit is not None

    def eventFilter(self, o, e):
        if self._edit and o is self._edit[1]:
            if e.type() == e.Type.KeyPress and e.key() == Qt.Key_Escape:
                self.metin_duzenle_bitir(False)
                return True
            if e.type() == e.Type.FocusOut:
                self.metin_duzenle_bitir(True)
        return super().eventFilter(o, e)

    # ---- girdi
    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        s = self.transform().m11() * f
        if 0.04 < s < 1.2:
            self.scale(f, f)
            self._elle_yakin = True
            self.sahne.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._orta = e.position()
            self.setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        if self._edit:
            self.metin_duzenle_bitir(True)
        was = self.itemAt(e.position().toPoint())
        super().mousePressEvent(e)
        if was is None and e.button() == Qt.LeftButton:
            self.bos_tiklandi.emit()

    def mouseMoveEvent(self, e):
        if self._orta is not None:
            d = e.position() - self._orta
            self._orta = e.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            self._elle_yakin = True
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._orta = None
            self.unsetCursor()
            return
        super().mouseReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dropEvent(self, e):
        if not e.mimeData().hasFormat(MIME):
            return
        try:
            i = int(bytes(e.mimeData().data(MIME)).decode())
        except ValueError:
            return
        p = self.mapToScene(e.position().toPoint())
        self.havuzdan_birakildi.emit(i, p.x(), p.y())
        e.acceptProposedAction()

    # ---- arka plan: ekran dışı alan, noktalı ızgara, kare
    def drawBackground(self, p, rect):
        z = self.transform().m11()
        p.fillRect(rect, QColor(T.tok("zemin")))
        adim = 90
        p.setPen(QPen(QColor(T.tok('ayrac')), max(2.0, 2.2 / z), Qt.SolidLine, Qt.RoundCap))
        x0, y0 = math.floor(max(rect.left(), SAHNE.left()) / adim) * adim, math.floor(max(rect.top(), SAHNE.top()) / adim) * adim
        if z > 0.06:
            y = y0
            while y <= min(rect.bottom(), SAHNE.bottom()):
                x = x0
                while x <= min(rect.right(), SAHNE.right()):
                    p.drawPoint(QPointF(x, y))
                    x += adim
                y += adim
        kare = QRectF(0, 0, W, H)
        p.fillRect(kare, QColor(T.tok("zemin")))
        if self._arka is not None:
            p.setOpacity(0.38)
            p.drawPixmap(kare, self._arka, QRectF(self._arka.rect()))
            p.setOpacity(1.0)
        p.setPen(QPen(QColor(T.tok('ayrac_guclu')), 2.5 / z))
        p.setBrush(Qt.NoBrush)
        p.drawRect(kare)
        f = QFont(T.SANS); f.setPixelSize(max(13, int(13 / z))); f.setWeight(QFont.DemiBold)
        p.setFont(f); p.setPen(QColor(T.tok('metin1')))
        p.drawText(QRectF(0, 12 / z, W, 30 / z), Qt.AlignCenter, "Short ekranı · 9:16")

    def ipucu_ata(self, v):
        if v != self._ipucu:
            self._ipucu = v
            self.viewport().update()

    def drawForeground(self, p, rect):
        if not self._ipucu:
            return
        p.save()
        p.resetTransform()
        f = QFont(T.SANS); f.setPixelSize(14); f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(T.tok('metin2')))
        r = QRectF(self.viewport().rect())
        p.drawText(r.adjusted(20, 0, -20, 0), Qt.AlignCenter | Qt.TextWordWrap,
                   "Aşağıdaki havuzdan bir yorumu sürükleyip bu kareye bırak.\nKutuya çift tıklayınca metnini yazabilirsin.")
        p.restore()
