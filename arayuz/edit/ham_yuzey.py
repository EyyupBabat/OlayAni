"""Edit Konsolu SOL yüzey: ham 16:9 kare + düzenleme kutuları.
 - Sarı kutu: Short'ta görünecek yer (tek kadrajda 8 tutamaklı: kaydır, uzat/küçült = yakınlaştır; kamera düzeninde oyun bölgesi, yalnız gösterilir).
 - Mavi kutu: kamera (webcam). Gövdeden taşınır, 4 köşeden boyutlanır; `kirpma.ust_alt.kamera`ya yazılır (geri alınabilir tek adım).
Çizilen her renk tema.tok() ile okunur; tema değişince yeniden boyanır."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from arayuz.edit.edit_depo import ik_piksel
from arayuz.ortak import tema as T
from olayani.medya import edit_proje as ep

TUTAMAC = 12          # görünür boyut
IC_BOSLUK = 9          # video çevresinde iç boşluk (kutu tutamaçları tam görünür)
TIKLAMA = 44          # tıklanan alan (dokunmatik/fare kolaylığı; kutu küçükse komşu kutuyu örtmesin diye en çok kutu/3)
YAPISMA = 8
KAM_MIN = 64          # yuz_kamera.kutu_coz alt sınırı


def _q(ad, alfa=None):
    c = QColor(T.tok(ad))
    if alfa is not None:
        c.setAlphaF(alfa)
    return c


class HamYuzey(QWidget):
    secildi = Signal(str, int)         # ("kadraj", i) | ("kamera", 0) | ("", -1)
    hata = Signal(str)
    cift_tik = Signal()

    def _tema_sinyali(self, *_):
        self.update()

    def __init__(self, core, depo, parent=None):
        super().__init__(parent)
        self.core, self.depo = core, depo
        self.setMouseTracking(True)
        self.setMinimumSize(160, 90)
        self.setFocusPolicy(Qt.StrongFocus)
        self._vrect = QRectF()
        self._mod = None          # ("sari"|"mavi", "tasi"|tutamaç adı)
        self._ilk = None
        self._ustunde = None
        self._fark = QPointF()
        self._oncelik = "sari"
        self.secili = None        # "sari" | "mavi" | None
        self._hedef = None
        self._kilavuz = []
        self._cizim_kutusu = None
        self._kilavuz_yazisi = True
        core.kare_geldi.connect(self.update)
        core.plan_degisti.connect(self.update)
        depo.degisti.connect(self.update)
        T.temaDegisti.connect(self._tema_sinyali)

    # ------------------------------------------------------------ geometri
    def _kaynak_boyut(self):
        k = self.depo.proje["kaynak"] if self.depo.proje else {"genislik": 1920, "yukseklik": 1080}
        return float(k["genislik"]), float(k["yukseklik"])

    def _yerlestir(self):
        W, H = self._kaynak_boyut()
        sw, sh = self.width(), self.height()
        s = max(0.01, min((sw - 2 * IC_BOSLUK) / W, (sh - 2 * IC_BOSLUK) / H))          # tutamaçlar video kenarında yarım kesilmesin
        self._vrect = QRectF((sw - W * s) / 2, (sh - H * s) / 2, W * s, H * s)

    def _k2w(self, x, y):
        W, H = self._kaynak_boyut()
        s = self._vrect.width() / W
        return QPointF(self._vrect.left() + x * s, self._vrect.top() + y * s)

    def _w2k(self, p):
        W, H = self._kaynak_boyut()
        s = self._vrect.width() / W
        return (p.x() - self._vrect.left()) / s, (p.y() - self._vrect.top()) / s

    def kamera_var(self):
        return self.depo.proje is not None and ep.kamera_aktif(self.depo.proje)

    def _kamera_kutusu(self):
        """Kaynak pikselinde (x, y, w, h) ya da None."""
        if not self.kamera_var():
            return None
        kb = self.depo.proje["kirpma"]["ust_alt"]["kamera"]
        W, H = self._kaynak_boyut()
        x, y, w, h = (float(kb[a]) for a in "xywh")
        if max(x, y, w, h) <= 1.0:
            x, y, w, h = x * W, y * H, w * W, h * H
        return x, y, w, h

    def chat_var(self):
        from arayuz.edit import koprusu
        return self.depo.proje is not None and koprusu.chat_acik(self.depo.proje)

    def _chat_kutusu(self):
        """Kaynak pikselinde (x, y, w, h) ya da None (chat işaretli değilse)."""
        from arayuz.edit import koprusu
        if not self.chat_var():
            return None
        c = koprusu.chat_kutusu(self.depo.proje)
        W, H = self._kaynak_boyut()
        x, y, w, h = (c[a] for a in "xywh")
        return (x * W, y * H, w * W, h * H) if max(x, y, w, h) <= 1.0 else (x, y, w, h)

    def _sari_duzenlenebilir(self):
        return True            # kamera düzeninde de: `kirpma.ust_alt.oyun` kutusunu yazar (en-boy oranı Short'taki oyun alanına kilitli)

    def _oyun_oran(self):
        """Kamera düzeninde sarı kutunun en-boy oranı = Short'taki oyun alanı (plan hedef_kutu)."""
        d = self.core.plan_kare()
        if d:
            for k in d["katmanlar"]:
                if k["ad"] == "oyun":
                    hx, hy, hw, hh = k["hedef_kutu"]
                    return (hw * 1080.0) / max(1.0, hh * 1920.0)
        return 1080.0 / 1280.0

    def _sari_kutu(self):
        """Sarı kutu kaynak pikselinde (x, y, w, h)."""
        W, H = self._kaynak_boyut()
        if self.kamera_var() or self.chat_var():            # dilimli yerleşim: oyun kutusu planın (= render'ın) oyun dilimi oranında
            d = self.core.plan_kare()
            if d:
                for k in d["katmanlar"]:
                    if k["ad"] == "oyun":
                        x, y, w, h = k["kaynak_kutu"]
                        return x * W, y * H, w * W, h * H
        return tuple(float(v) for v in ep.kirpma_kutusu(self.depo.proje, self.core.ks, int(W), int(H)))

    def _rect(self, kutu):
        x, y, w, h = kutu
        return QRectF(self._k2w(x, y), self._k2w(x + w, y + h))

    @staticmethod
    def _tutamac_noktalari(r, sekiz):
        c = r.center()
        n = {"sol_ust": r.topLeft(), "sag_ust": r.topRight(), "sag_alt": r.bottomRight(), "sol_alt": r.bottomLeft()}
        if sekiz:
            n.update({"ust": QPointF(c.x(), r.top()), "alt": QPointF(c.x(), r.bottom()), "sol": QPointF(r.left(), c.y()), "sag": QPointF(r.right(), c.y())})
        return n

    def _tutamac_bul(self, r, sekiz, p):
        pay = max(6.0, min(TIKLAMA / 2, min(r.width(), r.height()) / 3))
        for ad, n in self._tutamac_noktalari(r, sekiz).items():
            if abs(p.x() - n.x()) <= pay and abs(p.y() - n.y()) <= pay:
                return ad
        return None

    # ------------------------------------------------------------ çizim
    def paintEvent(self, e):
        self._yerlestir()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), _q("zemin"))
        v = self._vrect
        if self.depo.proje is None:
            return
        img = self.core.kare
        if img is not None and not img.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(v, img)
        else:
            p.fillRect(v, _q("yuzey2"))
            p.setPen(_q("metin2"))
            p.setFont(T.font(14, 400))
            p.drawText(v, Qt.AlignCenter, "Hazırlanıyor…")
        s = self._rect(self._sari_kutu())
        yol = QPainterPath()
        yol.addRect(v)
        ic = QPainterPath()
        ic.addRect(s.intersected(v))
        p.fillPath(yol.subtracted(ic), _q("perde", 0.55))
        for ek, deger in self._kilavuz:
            p.setPen(QPen(_q("vurgu"), 1))
            a = self._k2w(deger, 0)
            p.drawLine(QPointF(a.x(), v.top()), QPointF(a.x(), v.bottom()))
        # kamera kutusu (mavi) önce, sarı üstte
        kam = self._kamera_kutusu()
        kr = self._rect(kam) if kam else None
        if kr is not None:
            self._kutu_ciz(p, kr, "kamera", dort=True, etiket="Kamera", ikon="video", secili=self.secili == "mavi")
        cb = self._chat_kutusu()
        if cb:
            self._kutu_ciz(p, self._rect(cb), "iz_yorum", dort=False, sekiz=True, etiket="Chat", ikon="message-square", secili=self.secili == "chat")
        self._kutu_ciz(p, s, "vurgu", dort=False, sekiz=self._sari_duzenlenebilir(), secili=self.secili == "sari",
                       kesik=False)
        kr_ = self.depo.proje["kirpma"]["kareler"]
        if self._sari_duzenlenebilir() and len(kr_) > 1 and any(abs(k["t"] - self.core.ks) <= 0.2 for k in kr_):
            self._elmas(p, QPointF(s.left() + 12, s.top() + 12), 6)
        if self._mod or self._ustunde:
            W, H = self._kaynak_boyut()
            x, y, bw, bh = self._sari_kutu()
            et = f"x {round((x + bw / 2) / W * 100)}% · {round(H / max(1.0, bh) * 100)}%"
            p.setFont(T.font(12, 500, mono=True))
            tw = QFontMetrics(p.font()).horizontalAdvance(et) + 16
            tx = QRectF(s.center().x() - tw / 2, s.top() - 28 if s.top() - 28 > v.top() else s.top() + 4, tw, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(_q("perde", 0.8))
            p.drawRoundedRect(tx, 6, 6)
            p.setPen(_q("metin1"))
            p.drawText(tx, Qt.AlignCenter, et)

    def _kutu_ciz(self, p, r, renk_ad, dort, sekiz=False, etiket=None, ikon=None, secili=False, kesik=False):
        r = r.intersected(self._vrect.adjusted(-1, -1, 1, 1))
        kalem = QPen(_q(renk_ad), 2, Qt.DashLine if kesik else Qt.SolidLine)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)
        if etiket and r.width() > 70 and r.height() > 28:
            p.setFont(T.font(12, 500))
            tw = QFontMetrics(p.font()).horizontalAdvance(etiket) + 30
            e = QRectF(r.left(), r.top(), tw, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(_q(renk_ad))
            p.drawRect(e)
            p.drawPixmap(QPointF(e.left() + 5, e.top() + 4), ik_piksel(ikon or "video", 14, T.tok("zemin")))
            p.setPen(_q("zemin"))
            p.drawText(e.adjusted(24, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, etiket)
        if dort or sekiz:
            for ad, n in self._tutamac_noktalari(r, sekiz).items():
                sec = self._ustunde == (renk_ad, ad)
                p.setPen(QPen(_q("zemin"), 1))
                p.setBrush(_q("metin1") if sec else _q(renk_ad))
                p.drawRoundedRect(QRectF(n.x() - TUTAMAC / 2, n.y() - TUTAMAC / 2, TUTAMAC, TUTAMAC), 3, 3)

    @staticmethod
    def _elmas(p, c, r):
        from PySide6.QtCore import QPointF as P
        from PySide6.QtGui import QPolygonF
        poly = QPolygonF([P(c.x(), c.y() - r), P(c.x() + r, c.y()), P(c.x(), c.y() + r), P(c.x() - r, c.y())])
        p.setPen(QPen(_q("zemin"), 1))
        p.setBrush(_q("vurgu"))
        p.drawPolygon(poly)

    # ------------------------------------------------------------ yardımcılar (düzenleme)
    def _anahtar_indeksi(self, t, ekle):
        kr = self.depo.proje["kirpma"]["kareler"]
        if len(kr) == 1:
            return 0
        for i, k in enumerate(kr):
            if abs(k["t"] - t) <= 0.2:
                return i
        if not ekle:
            return -1
        W, H = self._kaynak_boyut()
        x, y, w, h = ep.kirpma_kutusu(self.depo.proje, t, int(W), int(H))
        yeni = {"t": round(t, 3), "cx": (x + w / 2) / W, "cy": (y + h / 2) / H, "olcek": max(1.0, H / h)}
        kr.append(yeni)
        kr.sort(key=lambda k: k["t"])
        return kr.index(yeni)

    def oncelik_degistir(self):
        self._oncelik = "mavi" if self._oncelik == "sari" else "sari"
        self.sec("mavi" if self.kamera_var() and self._oncelik == "mavi" else "sari")

    def sec(self, ad):
        """'sari' | 'mavi' | None; pencereye bildirir."""
        self.secili = ad
        if (ad == "mavi" and not self.kamera_var()) or (ad == "chat" and not self.chat_var()):
            self.secili = ad = None
        self.update()
        if ad == "chat":
            self.secildi.emit("chat", 0)
        elif ad == "mavi":
            self.secildi.emit("kamera", 0)
        elif ad == "sari":
            self.secildi.emit("kadraj", self._anahtar_indeksi(self.core.ks, False) if self._anahtar_indeksi(self.core.ks, False) >= 0 else 0)
        else:
            self.secildi.emit("", -1)

    # ------------------------------------------------------------ fare
    def _vurulan(self, p):
        """-> (kutu, tutamaç|'tasi') | None. Tutamaçlar gövdeden önce; çakışmada öncelik `_oncelik`."""
        kam = self._kamera_kutusu()
        sar = self._rect(self._sari_kutu())
        adaylar = []
        cb = self._chat_kutusu()
        if cb:
            adaylar.append(("chat", self._rect(cb), True))
        if kam:
            adaylar.append(("mavi", self._rect(kam), False))
        adaylar.append(("sari", sar, self._sari_duzenlenebilir()))
        for ad, r, sekiz in adaylar:
            if ad == "sari" and not sekiz:
                continue
            h = self._tutamac_bul(r, sekiz, p)
            if h:
                return ad, h
        sirali = sorted(adaylar, key=lambda a: a[0] != self._oncelik)
        # sarı üstte çizilir ama mavi'nin gövdesine tıklanabilmeli: mavi önceliğiyse önce mavi
        for ad, r, sekiz in sirali:
            if r.contains(p) and (ad in ("mavi", "chat") or sekiz):
                return ad, "tasi"
        return None

    def mousePressEvent(self, e):
        self.setFocus()
        if self.depo.proje is None or e.button() != Qt.LeftButton:
            return
        p = e.position()
        h = self._vurulan(p)
        if h is None:
            self._mod = None
            self.sec(None)
            return
        kutu, nasil = h
        self.sec(kutu)
        self._mod = (kutu, nasil)
        self._ilk = self.depo.surukle_basla()
        self._hedef = None
        kb_ = self._chat_kutusu() if kutu == "chat" else (self._kamera_kutusu() if kutu == "mavi" else self._sari_kutu())
        r = self._rect(kb_)
        self._fark = QPointF(p.x() - r.center().x(), p.y() - r.center().y())
        self._baslangic = kb_
        self._oran_kilit = None if kutu in ("mavi", "chat") else (self._oyun_oran() if self.kamera_var() else None)

    def mouseMoveEvent(self, e):
        p = e.position()
        if self._mod is None:
            h = self._vurulan(p) if self.depo.proje is not None else None
            yeni = None if h is None else (("kamera" if h[0] == "mavi" else ("iz_yorum" if h[0] == "chat" else "vurgu")), h[1])
            if yeni != self._ustunde:
                self._ustunde = yeni
                self.update()
            imlec = Qt.ArrowCursor
            if h:
                n = h[1]
                imlec = (Qt.SizeAllCursor if n == "tasi" else Qt.SizeVerCursor if n in ("ust", "alt") else Qt.SizeHorCursor if n in ("sol", "sag")
                         else Qt.SizeFDiagCursor if n in ("sol_ust", "sag_alt") else Qt.SizeBDiagCursor)
            self.setCursor(imlec)
            return
        kutu, nasil = self._mod
        x, y = self._w2k(p)
        self._kilavuz = []
        if kutu == "chat":
            self._kamera_surukle(nasil, x, y, "chat")
        elif kutu == "mavi":
            self._kamera_surukle(nasil, x, y)
        else:
            self._sari_surukle(nasil, x, y, p)
        self.update()

    def _kamera_surukle(self, nasil, x, y, hedef="kamera"):
        W, H = self._kaynak_boyut()
        bx, by, bw, bh = self._baslangic
        alt_sinir, ust_kisit = (KAM_MIN, 0.6) if hedef == "kamera" else (32, 1.0)
        oran = (self._oran_kilit or bw / max(1.0, bh)) if hedef == "oyun" else bw / max(1.0, bh)
        serbest = hedef == "chat"
        if nasil == "tasi":
            s = self._vrect.width() / W
            cx, cy = x - self._fark.x() / s, y - self._fark.y() / s
            nx, ny, nw, nh = cx - bw / 2, cy - bh / 2, bw, bh
        else:
            sag = "sag" in nasil
            alt = "alt" in nasil
            ax = bx if sag else bx + bw           # karşı köşe sabit
            ay = by if alt else by + bh
            if serbest:                           # chat kutusu: en-boy serbest, kenar tutamaçları tek yönü değiştirir
                yatay = nasil in ("sol", "sag") or ("sol" in nasil or "sag" in nasil)
                dikey = nasil in ("ust", "alt") or ("ust" in nasil or "alt" in nasil)
                nw = max(alt_sinir, abs(x - ax)) if yatay else bw
                nh = max(alt_sinir, abs(y - ay)) if dikey else bh
                ax = ax if yatay else bx
                ay = ay if dikey else by
                nx = (ax if sag else ax - nw) if yatay else bx
                ny = (ay if alt else ay - nh) if dikey else by
            else:
                nw = max(alt_sinir, abs(x - ax))
                nh = nw / oran
                if nh < alt_sinir:
                    nh = alt_sinir
                    nw = nh * oran
                nx = ax if sag else ax - nw
                ny = ay if alt else ay - nh
        # sınırlar: ekran içi ve kutu_coz sınırı (<=%60)
        if not serbest and (nw > W * ust_kisit or nh > H * ust_kisit):                  # oran korunarak sığdır
            k_ = min(W * ust_kisit / nw, H * ust_kisit / nh)
            nw, nh = nw * k_, nh * k_
        nw = max(alt_sinir, nw)
        nh = max(alt_sinir, nh)
        nx = min(max(0.0, nx), W - nw)
        ny = min(max(0.0, ny), H - nh)
        deger = {"x": float(round(nx)), "y": float(round(ny)), "w": float(round(nw)), "h": float(round(nh))}

        if hedef == "chat":
            from arayuz.edit import koprusu
            self.depo.gecici(lambda pr, d=deger: koprusu.chat_yaz(pr, d, True))
            return

        def fn(pr):
            kr = pr["kirpma"]
            ua = dict(kr.get("ust_alt") or {})
            ua[hedef] = deger
            if hedef == "kamera":
                ua["acik"] = True
            kr["mod"], kr["ust_alt"] = "ust_alt", ua
        self.depo.gecici(fn)

    def _sari_surukle(self, nasil, x, y, p):
        if self.kamera_var():
            self._kamera_surukle(nasil, x, y, "oyun")
            return
        W, H = self._kaynak_boyut()
        r = self._oyun_oran() if self.chat_var() else 9 / 16        # yalnız oyun: 9:16; chat açıkken oyun diliminin oranı
        H0 = H if W >= H * r else W / r
        if self._hedef is None:
            self._hedef = self._anahtar_indeksi(self.core.ks, True)
            self.secildi.emit("kadraj", self._hedef)
        i = self._hedef
        bx, by, bw, bh = self._baslangic
        if nasil == "tasi":
            s = self._vrect.width() / W
            cx = (p.x() - self._fark.x() - self._vrect.left()) / s
            cy = (p.y() - self._fark.y() - self._vrect.top()) / s
            esik = YAPISMA / s
            for hedef_x, kenar in ((W / 2, 0), (bw / 2, 1), (W - bw / 2, 2)):
                if abs(cx - hedef_x) <= esik:
                    cx = hedef_x
                    self._kilavuz.append(("x", hedef_x + (0 if kenar == 0 else (-bw / 2 if kenar == 1 else bw / 2))))
                    break
            yeni = {"cx": min(max(0.0, cx / W), 1.0)}
            if bh < H - 2:
                yeni["cy"] = min(max(0.0, cy / H), 1.0)
        else:
            # karşı kenar/köşe sabit; oran 9:16 kilitli
            sol, sag = "sol" in nasil, "sag" in nasil
            ust, alt = "ust" in nasil, "alt" in nasil
            ax = bx + bw if sol else bx
            ay = by + bh if ust else by
            cx0, cy0 = bx + bw / 2, by + bh / 2
            if (sol or sag) and not (ust or alt):             # yan kenar: genişlikten
                nw = max(8.0, abs(x - ax))
                nh = nw / r
                cx_, cy_ = (ax - nw / 2 if sol else ax + nw / 2), cy0
            elif (ust or alt) and not (sol or sag):           # üst/alt kenar: yükseklikten
                nh = max(8.0, abs(y - ay))
                nw = nh * r
                cx_, cy_ = cx0, (ay - nh / 2 if ust else ay + nh / 2)
            else:                                              # köşe
                nh = max(8.0, abs(y - ay), abs(x - ax) / r)
                nw = nh * r
                cx_ = ax - nw / 2 if sol else ax + nw / 2
                cy_ = ay - nh / 2 if ust else ay + nh / 2
            olcek = min(6.0, max(1.0, H0 / max(1.0, nh)))
            nh = H0 / olcek
            nw = nh * r
            yeni = {"olcek": round(olcek, 4), "cx": min(max(0.0, cx_ / W), 1.0)}
            if nh < H - 2:
                yeni["cy"] = min(max(0.0, cy_ / H), 1.0)
        self.depo.gecici(lambda pr, yn=yeni: pr["kirpma"]["kareler"][i].update(yn) if i < len(pr["kirpma"]["kareler"]) else None)

    def mouseReleaseEvent(self, e):
        if self._mod is None:
            return
        kutu, nasil = self._mod
        ad = ("Chat kutusunu taşı" if nasil == "tasi" else "Chat kutusunu boyutlandır") if kutu == "chat" else ("Kamera kutusunu taşı" if nasil == "tasi" else "Kamera kutusunu boyutlandır") if kutu == "mavi" else ("Kadrajı kaydır" if nasil == "tasi" else "Kadraj boyutu")
        self.depo.surukle_bitir(ad, self._ilk)
        self._mod, self._ilk, self._kilavuz = None, None, []
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.depo.proje is None:
            return
        h = self._vurulan(e.position())
        if h and h[0] == "sari" and self._sari_duzenlenebilir():
            self.kadraji_ortala()
        else:
            self.cift_tik.emit()

    def leaveEvent(self, e):
        if self._ustunde:
            self._ustunde = None
            self.update()

    def kadraji_ortala(self):
        if self.kamera_var():                       # kamera düzeni: elle oyun kutusunu sil -> otomatiğe dön
            def sil(p):
                ua = p["kirpma"].get("ust_alt")
                if ua:
                    ua.pop("oyun", None)
            self.depo.uygula("Kadrajı sıfırla", sil)
            return
        t = self.core.ks

        def fn(p):
            kr = p["kirpma"]["kareler"]
            i = min(range(len(kr)), key=lambda j: abs(kr[j]["t"] - t))
            kr[i]["cx"], kr[i]["cy"] = 0.5, 0.5
        self.depo.uygula("Kadrajı ortala", fn)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Tab:
            self.oncelik_degistir()
            return
        super().keyPressEvent(e)
