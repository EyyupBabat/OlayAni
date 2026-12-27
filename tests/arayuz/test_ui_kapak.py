"""Kapak adımı (arayuz/kapak/): önizleme yerleşimi == olayani.medya.kapak.kutu_yerlesim, KutuCizici 9:16 kilidi, videodan/dosyadan kapak.jpg 1080x1920.
Sahte 3 sn 320x180 kaynak; ağ yok."""
import pytest
from PySide6.QtCore import QPoint, QThreadPool, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)


def _kaynak_kare():
    """320x180: sol yarı saf kırmızı, sağ yarı saf mavi."""
    im = QImage(320, 180, QImage.Format_RGB32)
    im.fill(QColor(0, 0, 255))
    for y in range(180):
        for x in range(160):
            im.setPixelColor(x, y, QColor(255, 0, 0))
    return im


def _kirmizi(c):
    return c.red() > 200 and c.green() < 60 and c.blue() < 60


# ------------------------------------------------------------------ önizleme == yerleşim
def test_9_16_kutuda_dolgu_yok(hafif_kok, qtbot):
    from arayuz.kapak.onizleme import kutu_kapak_goruntusu
    from olayani.medya import kapak as K
    kutu = (10, 0, 90, 160)                                  # 9:16 (90/160=0,5625)
    assert K.kutu_yerlesim({"w": 90, "h": 160}) == (True, 1080, 1920)
    im = kutu_kapak_goruntusu(_kaynak_kare(), kutu, "ayni_an_bulanik")
    assert (im.width(), im.height()) == (540, 960)
    for x, y in ((0, 0), (539, 0), (0, 959), (539, 959), (270, 480), (3, 480), (536, 480)):
        assert _kirmizi(im.pixelColor(x, y)), (x, y, im.pixelColor(x, y).name())


@pytest.mark.parametrize("kutu", [(0, 0, 160, 90), (0, 0, 60, 180), (5, 5, 120, 120)])
def test_9_16_degilse_yerlesim_olcusu_tutarli(hafif_kok, kutu):
    """Siyah arka planda ön plan (kırmızı) dikdörtgeni, kutu_yerlesim'in verdiği ölçüyle ortalanmış olmalı (540 genişlikte yarı ölçek)."""
    from arayuz.kapak.onizleme import kutu_kapak_goruntusu
    from olayani.medya import kapak as K
    dolu, fw, fh = K.kutu_yerlesim({"w": kutu[2], "h": kutu[3]})
    assert not dolu
    im = kutu_kapak_goruntusu(_kaynak_kare(), kutu, "siyah")
    kirmizi = [(x, y) for y in range(0, im.height(), 2) for x in range(0, im.width(), 2) if _kirmizi(im.pixelColor(x, y))]
    xs, ys = [p[0] for p in kirmizi], [p[1] for p in kirmizi]
    bw, bh = max(xs) - min(xs) + 2, max(ys) - min(ys) + 2
    assert abs(bw - fw / 2) <= 4 and abs(bh - fh / 2) <= 4, (bw, bh, fw / 2, fh / 2)
    assert abs((min(xs) + max(xs)) / 2 - 270) <= 3 and abs((min(ys) + max(ys)) / 2 - 480) <= 3          # ortalı
    assert fw == 1080 or fh == 1920                         # bir kenar tam oturur


def test_dosya_kapak_goruntusu_916_doldurur(hafif_kok):
    from arayuz.kapak.onizleme import dosya_kapak_goruntusu
    im = QImage(108, 192, QImage.Format_RGB32); im.fill(QColor(255, 0, 0))
    out = dosya_kapak_goruntusu(im)
    assert (out.width(), out.height()) == (540, 960) and _kirmizi(out.pixelColor(0, 0)) and _kirmizi(out.pixelColor(539, 959))


# ------------------------------------------------------------------ KutuCizici
@pytest.fixture
def cizici(hafif_kok, qtbot):
    from arayuz.kapak.kapak_videodan import KutuCizici
    w = KutuCizici()
    w.resize(640, 360)
    w.show()
    w.goruntu_ata(_kaynak_kare())
    qtbot.wait(30)
    yield w
    w.close()


def _surukle(w, a, b):
    QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, QPoint(*a))
    for i in range(1, 6):
        QTest.mouseMove(w, QPoint(a[0] + (b[0] - a[0]) * i // 5, a[1] + (b[1] - a[1]) * i // 5))
    QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, QPoint(*b))


def test_cizici_916_kilidinde_oran_korunur(cizici):
    assert cizici.kilit
    al = cizici._alan()
    _surukle(cizici, (int(al.left()) + 60, int(al.top()) + 20), (int(al.left()) + 260, int(al.top()) + 90))     # yatay çizim: oran yine de 9:16
    x, y, w, h = cizici.kutu()
    assert w / h == pytest.approx(9 / 16, rel=0.01)
    assert x >= -0.01 and y >= -0.01 and x + w <= 320.01 and y + h <= 180.01


def test_cizici_kareden_tasmaz(cizici):
    al = cizici._alan()
    _surukle(cizici, (int(al.right()) - 30, int(al.bottom()) - 30), (int(al.right()) + 200, int(al.bottom()) + 200))    # çerçeve dışına sürükle
    k = cizici.kutu()
    if k is not None:
        x, y, w, h = k
        assert w / h == pytest.approx(9 / 16, rel=0.01) and x + w <= 320.01 and y + h <= 180.01 and x >= -0.01 and y >= -0.01
    cizici.kilit_ata(False)
    _surukle(cizici, (int(al.left()) + 10, int(al.top()) + 10), (int(al.right()) + 300, int(al.bottom()) + 300))
    x, y, w, h = cizici.kutu()
    assert x + w <= 320.01 and y + h <= 180.01
    assert abs(w / h - 9 / 16) > 0.1                       # serbest kipte oran korunmaz
    cizici.kilit_ata(True)                                  # kilitlenince kutu 9:16'ya çekilir ve kare içinde kalır
    x, y, w, h = cizici.kutu()
    assert w / h == pytest.approx(9 / 16, rel=0.01) and x + w <= 320.01 and y + h <= 180.01


def test_cizici_tek_tik_kutuyu_kaldirir_ve_varsayilan(cizici):
    cizici.varsayilan_kutu()
    x, y, w, h = cizici.kutu()
    assert w / h == pytest.approx(9 / 16, rel=0.01) and h == pytest.approx(180)
    al = cizici._alan()
    QTest.mouseClick(cizici, Qt.LeftButton, Qt.NoModifier, QPoint(int(al.left()) + 3, int(al.top()) + 3))
    assert cizici.kutu() is None


# ------------------------------------------------------------------ KapakAdimi: kapak.jpg 1080x1920
def _adim(olay_klasoru, qtbot):
    from arayuz.kapak.kapak_adimi import KapakAdimi
    a = KapakAdimi(olay_klasoru, video_yolu=olay_klasoru / "kesit_genis.mp4")
    a.resize(1000, 640)
    a.show()
    qtbot.wait(50)
    return a


def _bitir(a):
    QThreadPool.globalInstance().waitForDone(8000)
    try:
        a.kapat()
        a.close()
        a.deleteLater()
    except RuntimeError:
        pass


def _boyut(yol):
    from PIL import Image
    with Image.open(yol) as im:
        return im.size


@ffmpeg_gerek
@pytest.mark.parametrize("kutu", [(100, 0, 101, 180), (0, 0, 320, 180)], ids=["916_kutu", "yatay_kutu_dolgulu"])
def test_videodan_sec_kapak_1080x1920(olay_klasoru, qtbot, kutu):
    a = _adim(olay_klasoru, qtbot)
    try:
        assert not a.b_kullan.isEnabled()
        a._secim = ("video", {"kutu": kutu, "sn": 1.0, "arka": "ayni_an_bulanik", "ilgili_sn": None, "kare": None, "kare2": None})
        a._guncelle()
        assert a.b_kullan.isEnabled()
        with qtbot.waitSignal(a.kapak_secildi, timeout=30000) as sg:
            a._kullan()
        yol = sg.args[0]
        assert yol == str(olay_klasoru / "edit" / "kapak.jpg") and _boyut(yol) == (1080, 1920)
        assert not (olay_klasoru / "edit" / "kapak.gecici.jpg").exists() and a.not_et.text() == "Kapak hazır."
    finally:
        _bitir(a)


@pytest.mark.parametrize("ad,boyut", [("a.png", (640, 360)), ("b.jpg", (108, 192)), ("c.png", (300, 300))])
def test_dosyadan_sec_png_jpg_kapak_uretir(olay_klasoru, qtbot, tmp_path, ad, boyut):
    im = QImage(boyut[0], boyut[1], QImage.Format_RGB32); im.fill(QColor(200, 30, 30))
    yol = tmp_path / ad
    assert im.save(str(yol))
    a = _adim(olay_klasoru, qtbot)
    try:
        a._dosya_yukle(str(yol))
        assert a._secim[0] == "dosya" and a.b_kullan.isEnabled()
        assert a.mod_kutu.isVisibleTo(a) == (abs(boyut[0] / boyut[1] - 9 / 16) / (9 / 16) >= 0.01)
        with qtbot.waitSignal(a.kapak_secildi, timeout=30000) as sg:
            a._kullan()
        assert _boyut(sg.args[0]) == (1080, 1920)
    finally:
        _bitir(a)


def test_dosyadan_bozuk_gorsel_uyarir(olay_klasoru, qtbot, tmp_path):
    kotu = tmp_path / "kotu.png"
    kotu.write_bytes(b"png degil")
    a = _adim(olay_klasoru, qtbot)
    try:
        a._dosya_yukle(str(kotu))
        assert a._secim is None and "açılamadı" in a.dosya_et.text() and not a.b_kullan.isEnabled()
    finally:
        _bitir(a)
