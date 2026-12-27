"""YouTube kanal başlığı (banner) YouTube'daki gibi: ~6,2:1 şerit, orijinal çözünürlükte (bulanık değil), ortadan kırpılır, yuvarlak köşe.
Ağsız; sahte (sentetik) görsel. OLAYANI_YT_GORSEL=1 ile docs/denetim/youtube_sekme_*.png yazılır."""
import os
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage, QPainter

KOK = Path(__file__).resolve().parents[2]


def _banner_dosyasi(tmp_path, w=1707, h=960):
    """Orta şeridi kırmızı, üst ve alt kısmı mavi 16:9 görsel: doğru kırpmada yalnız kırmızı görünmelidir."""
    im = QImage(w, h, QImage.Format_RGB32); im.fill(QColor("#2040c0"))
    p = QPainter(im); p.fillRect(0, int(h * 0.36), w, int(h * 0.28), QColor("#d02020")); p.end()
    yol = tmp_path / "banner.png"; im.save(str(yol)); return str(yol)


@pytest.fixture
def baslik(gercek_kok, qtbot):
    from arayuz.ekranlar.youtube_kanal import KanalBasligi
    b = KanalBasligi(); b.resize(1400, 400); qtbot.addWidget(b); b.show(); return b


def test_banner_orani_ve_ortadan_kirpma(baslik, tmp_path, qtbot):
    from arayuz.ekranlar import youtube_kanal as YK
    baslik.ata({"ad": "K", "banner_yol": _banner_dosyasi(tmp_path)}); baslik.uyum(1400); qtbot.wait(30)
    b = baslik.banner
    assert abs(b.width() / b.height() - YK.BANNER_ORAN) < 0.1
    pm = b.grab().toImage()
    for x in (40, pm.width() // 2, pm.width() - 40):                 # köşe yuvarlağından uzak noktalar
        for y in (8, pm.height() // 2, pm.height() - 8):
            assert QColor(pm.pixel(x, y)).red() > 150 and QColor(pm.pixel(x, y)).blue() < 100, (x, y)     # hep orta (kırmızı) şerit


def test_banner_orijinal_cozunurlukte_okunur(tmp_path):
    from arayuz.ekranlar.youtube_kanal import banner_oku
    img = banner_oku(_banner_dosyasi(tmp_path))
    assert (img.width(), img.height()) == (1707, 960)                 # 512 px'e küçültülmez


def test_banner_yok_yer_tutucu_ve_dar_pencerede_gizli(baslik, qtbot):
    baslik.ata({"ad": "K"}); baslik.uyum(1000); qtbot.wait(30)
    assert baslik.banner.isVisibleTo(baslik) and baslik.banner.grab().width() > 0
    baslik.uyum(500)
    assert not baslik.banner.isVisibleTo(baslik)


def test_youtube_sekme_goruntuleri(pencere_yap, qtbot, tmp_path):
    if not os.environ.get("OLAYANI_YT_GORSEL"):
        pytest.skip("yalnız istenince")
    from arayuz.ortak import tema
    hedef = KOK / "docs" / "denetim"; hedef.mkdir(parents=True, exist_ok=True)
    yol = os.environ.get("OLAYANI_YT_BANNER") or _banner_dosyasi(tmp_path)      # gerçek banner yalnız görüntü almak için (okunur, kopyalanmaz)
    veri = {"kanal": {"ad": "Örnek Kanal", "handle": "@ornek", "abone": 128, "video_sayisi": 4, "izlenme": 900, "banner_yol": yol, "kanal_id": "x"},
            "videolar": {"liste": []}, "listeler": {"liste": []}}
    for boyut in ((1280, 720), (1920, 1080)):
        p = pencere_yap(boyut); p.gezin("youtube"); s = p.sayfa("youtube"); qtbot.wait(1500); s.kanal.ata(veri); qtbot.wait(300)
        for mod in ("koyu", "acik"):
            tema.mod_ata(mod, kaydet=False, yumusak=False); qtbot.wait(300)
            p.grab().save(str(hedef / f"youtube_sekme_{mod}_{boyut[0]}x{boyut[1]}.png"))
