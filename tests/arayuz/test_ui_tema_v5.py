"""v5.1 tema: belirteç kontrastı (≥4,5:1), mod değişimi, eski adlar, ham hex yasağı, sistem izleme. Ağsız; gerçek ayara yazmaz (conftest XDG_CONFIG_HOME)."""
import os
import re
from pathlib import Path

import pytest
from PySide6.QtGui import QColor

KOK = Path(__file__).resolve().parents[2]
GORSEL = KOK / "docs" / "denetim"


def _lum(h):
    c = QColor(h); r = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        r.append(v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4)
    return .2126 * r[0] + .7152 * r[1] + .0722 * r[2]


def _oran(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True); return (la + .05) / (lb + .05)


@pytest.fixture
def tema(gercek_kok):
    from arayuz.ortak import tema as T
    return T


@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_kontrast_belirtec_tablosu(tema, mod):
    t = tema.tum_belirtecler(mod)
    for fg in ("metin1", "metin2"):
        for bg in ("zemin", "yuzey1", "yuzey2", "yuzey3"):
            assert _oran(t[fg], t[bg]) >= 4.5, (mod, fg, bg)
    for bg in ("zemin", "yuzey1"):            # metin3 yalnız zemin ve yuzey1 üstünde
        assert _oran(t["metin3"], t[bg]) >= 4.5, (mod, "metin3", bg)
    for fg in ("vurgu_metin", "basari", "uyari", "hata", "canli"):
        for bg in ("zemin", "yuzey1"):
            assert _oran(t[fg], t[bg]) >= 4.5, (mod, fg, bg)
    assert _oran(t["vurgu_ustu"], t["vurgu"]) >= 4.5, mod


def test_kontrast_yuzey2_durum_renkleri(tema):
    for mod in ("koyu", "acik"):
        t = tema.tum_belirtecler(mod)
        assert _oran(t["vurgu_metin"], t["yuzey2"]) >= 4.5, mod


def test_belirtecler_iki_modda_cakismaz(tema):
    k, a = tema.tum_belirtecler("koyu"), tema.tum_belirtecler("acik")
    for n, v in a.items():
        for n2, v2 in k.items():
            if n != n2 and v.lower() == v2.lower() and len(v) == 7:
                pytest.fail(f"{n} (açık) = {n2} (koyu): canlı tema çevirisi karışır")


def test_mod_ata_sinyal_ve_eski_adlar(tema, qtbot):
    from PySide6.QtWidgets import QApplication
    tema.font_kur(QApplication.instance())
    gelen = []
    tema.temaDegisti.connect(gelen.append)
    tema.mod_ata("koyu", yumusak=False); koyu = (tema.YAZI, tema.tok("metin1"), tema.MARKA)
    tema.mod_ata("acik", yumusak=False)
    assert tema.etkin() == "acik" and tema.mod() == "acik"
    assert tema.YAZI == tema.tok("metin1") != koyu[0]
    assert gelen[-1] == "acik"
    assert QColor(tema.tok("secim")).alpha() > 0 and tema.rgba("vurgu", .5).startswith("rgba(")
    tema.mod_ata("sistem", yumusak=False); assert tema.mod() == "sistem"
    with pytest.raises(ValueError): tema.mod_ata("mor")


def test_stil_metni_canli_cevrilir(tema, qtbot):
    from PySide6.QtWidgets import QApplication, QLabel
    tema.baslat(QApplication.instance(), izle=False)
    tema.mod_ata("koyu", kaydet=False, yumusak=False)
    l = QLabel("x"); qtbot.addWidget(l); l.setStyleSheet(f"color:{tema.tok('metin2')}; background:{tema.karisim('hata', 'yuzey1', .16)};")
    tema.mod_ata("acik", kaydet=False, yumusak=False)
    assert tema.tok("metin2").lower() in l.styleSheet().lower()
    tema.mod_ata("koyu", kaydet=False, yumusak=False)
    assert tema.tok("metin2").lower() in l.styleSheet().lower()


def test_tema_anahtari(tema, qtbot):
    from arayuz.ortak.tema_anahtari import TemaAnahtari
    a = TemaAnahtari(); qtbot.addWidget(a); a.resize(200, 44); a.show()
    from PySide6.QtCore import QPoint, Qt
    qtbot.mouseClick(a, Qt.LeftButton, pos=QPoint(40, 22)); assert tema.mod() == "sistem"
    qtbot.mouseClick(a, Qt.LeftButton, pos=QPoint(100, 22)); assert tema.mod() == "koyu"
    qtbot.mouseClick(a, Qt.LeftButton, pos=QPoint(170, 22)); assert tema.mod() == "acik"
    a.dar_ata(True); qtbot.mouseClick(a, Qt.LeftButton, pos=QPoint(20, 22)); assert tema.mod() == "sistem"


_YASAK_ESKI = re.compile(r"\bT\.(YAZI|YAZI2|YAZI3|KART|HOVER|SARI|MARKA|CIZGI|ZEMIN|YUKSELTILMIS)\b")


@pytest.mark.parametrize("dosya", ["pencere.py", "ortak/kartlar.py", "ortak/bilesenler.py", "ortak/bilesenler2.py", "ortak/v3_bilesenler.py",
                                   "ekranlar/ana_ekran.py", "ekranlar/yayinci_detay.py", "ortak/tema_anahtari.py"])
def test_f1_dosyalarinda_ham_hex_yok(dosya):
    s = (KOK / "arayuz" / dosya).read_text(encoding="utf-8")
    ham = [m for m in re.findall(r"[\"'](#[0-9A-Fa-f]{6,8})[\"']", s)]
    assert ham == [] or dosya == "pencere.py" and ham == ["#FFFFFF"], (dosya, ham)       # pencere.py: yalnız tepsi simgesinin beyaz halkası
    assert not _YASAK_ESKI.search(s), dosya
    assert not re.search(r"font-weight:\s*700|T\.font\([^)]*,\s*700", s), dosya


def test_ekran_goruntuleri(pencere_yap, qtbot):
    """v5 denetim görüntüleri (docs/denetim/v5_*.png): koyu + aydınlık x 1280x720 / 1920x1080 x ana + yayıncı detay. OLAYANI_V5_GORSEL=1 ile yazılır."""
    if not os.environ.get("OLAYANI_V5_GORSEL"):
        pytest.skip("yalnız istenince")
    from arayuz.ortak import tema
    GORSEL.mkdir(parents=True, exist_ok=True)
    for boyut in ((1280, 720), (1920, 1080)):
        p = pencere_yap(boyut)
        for mod in ("koyu", "acik"):
            tema.mod_ata(mod, kaydet=False, yumusak=False)
            for sayfa in ("ana", "yayinci"):
                if sayfa == "yayinci":
                    p.yayinciya_git("yayinci_a"); s = p.sayfa("yayinci")
                    qtbot.waitUntil(lambda: s.chat.mesaj_sayisi() > 0, timeout=10000)
                else:
                    p.gezin("ana")
                qtbot.wait(900)
                p.grab().save(str(GORSEL / f"v5_{sayfa}_{mod}_{boyut[0]}x{boyut[1]}.png"))
