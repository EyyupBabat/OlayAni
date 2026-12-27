"""Yayıncı profil fotoğrafı: dosyadan okuma (webp dahil, Pillow yedekli) + çevrimdışı kart/video sahnesi.
Sahne: karartılmış-bulanık avatar zemin + ortada yuvarlak avatar. Her şey (yol, mtime) ve (boyut) başına bir kez üretilir."""
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap

_oku_onb = {}      # yol -> (mtime, QPixmap|None)
_sahne_onb = {}    # (cacheKey, w, h, daire_y) -> QPixmap


def avatar_oku(yol):
    """Yerel avatar dosyasını QPixmap yapar; yol boş / dosya yok / okunamıyorsa None. mtime değişince yeniden okur."""
    if not yol: return None
    try: mt = Path(yol).stat().st_mtime
    except Exception: return None
    o = _oku_onb.get(yol)
    if o is not None and o[0] == mt: return o[1]
    img = QImageReader(str(yol)).read()
    if img.isNull():
        try:
            from PIL import Image
            with Image.open(yol) as im:
                im = im.convert("RGBA"); img = QImage(im.tobytes("raw", "RGBA"), im.width, im.height, QImage.Format_RGBA8888).copy()
        except Exception: img = QImage()
    pm = QPixmap.fromImage(img) if not img.isNull() else None
    if pm is not None and max(pm.width(), pm.height()) > 512: pm = pm.scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if len(_oku_onb) > 32: _oku_onb.clear()
    _oku_onb[yol] = (mt, pm); return pm


def avatar_sahne(av, w, h, daire_y=0.5, kose=0):
    """w x h sahne pixmap'i (önbellekli). daire_y: dairenin dikey merkezi (0-1)."""
    if av is None or w <= 0 or h <= 0: return None
    k = (av.cacheKey(), w, h, round(daire_y, 2), kose); s = _sahne_onb.get(k)
    if s is not None: return s
    if len(_sahne_onb) > 6: _sahne_onb.clear()
    s = QPixmap(w, h); s.fill(QColor("#12161B")); p = QPainter(s); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
    kucuk = av.scaled(10, 10, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)          # ucuz bulanıklık: küçült -> büyüt
    z = kucuk.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    p.drawPixmap((w - z.width()) // 2, (h - z.height()) // 2, z); p.fillRect(0, 0, w, h, QColor(11, 14, 17, 170))
    d = max(24, min(int(min(w, h * 0.72)), 84 if h < 200 else int(h * 0.34)))
    cx, cy = w / 2, h * daire_y; r = QRectF(cx - d / 2, cy - d / 2, d, d)
    a = av.scaled(d * 2, d * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    yol = QPainterPath(); yol.addEllipse(r); p.save(); p.setClipPath(yol)
    p.drawPixmap(int(cx - a.width() / 4), int(cy - a.height() / 4), a.width() // 2, a.height() // 2, a); p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 60), 1.5)); p.setBrush(Qt.NoBrush); p.drawEllipse(r); p.end()
    _sahne_onb[k] = s; return s


_daire_onb = {}    # (cacheKey, boyut, dpr, soluk) -> QPixmap
SOLUK_OPAKLIK = 0.55     # çevrimdışı yayıncı: fotoğraf/ad bu opaklıkta çizilir
SOLUK_DESATURE = 0.45    # çevrimdışı fotoğrafın griye karışma oranı


def avatar_daire(av, boyut, dpr=1.0, soluk=False):
    """boyut x boyut (mantıksal px) yuvarlak kırpılmış avatar; (foto, boyut, dpr, soluk) başına BİR KEZ üretilir, sonra önbellekten gelir.
    soluk=True: kısmen desatüre (gri karışımı) sürüm — opaklığı çizen taraf uygular."""
    if av is None or boyut <= 0: return None
    k = (av.cacheKey(), int(boyut), round(dpr, 2), bool(soluk)); c = _daire_onb.get(k)
    if c is not None: return c
    if len(_daire_onb) > 400: _daire_onb.clear()
    px = max(1, int(round(boyut * dpr)))
    kare = av.scaled(px, px, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    kare = kare.copy((kare.width() - px) // 2, (kare.height() - px) // 2, px, px)
    out = QPixmap(px, px); out.fill(Qt.transparent); p = QPainter(out); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    yol = QPainterPath(); yol.addEllipse(QRectF(0, 0, px, px)); p.setClipPath(yol); p.drawPixmap(0, 0, kare)
    if soluk:
        gri = kare.toImage().convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_ARGB32)
        p.setOpacity(SOLUK_DESATURE); p.drawImage(0, 0, gri)
    p.end(); out.setDevicePixelRatio(dpr); _daire_onb[k] = out; return out
