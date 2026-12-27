"""frontend-2 dosyalarında ham hex / 700 ağırlık / emoji ikon yok (v5.1) ve ortak bileşenler tema değişince boyanır."""
import re
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[2]
DOSYALAR = [*(KOK / "arayuz/ekranlar").glob("*.py"), *(KOK / "arayuz/yorum_studyo").glob("*.py"), *(KOK / "arayuz/kapak").glob("*.py"),
            *(KOK / "arayuz/yukle").glob("*.py"), KOK / "arayuz/sihirbaz.py", KOK / "arayuz/ortak/kick_dersi.py", KOK / "arayuz/ortak/yon_secici.py",
            KOK / "arayuz/ortak/rehber_bilesenleri.py", KOK / "arayuz/edit/yorum_ekle.py", KOK / "arayuz/ortak/f2_tok.py"]
# ana ekran / yayıncı detay frontend-1'indir; Kick sohbetinin kendi (veri) renkleri ve Kick nick paleti ham kalabilir
SERBEST = {("ayarlar.py", "#FF6B8A"), ("ayarlar.py", "#4DA3FF"), ("ayarlar.py", "#fff"), ("model.py", None)}
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
ANA = {"ana_ekran.py", "yayinci_detay.py"}


def _dosyalar():
    return [d for d in DOSYALAR if d.name not in ANA and d.exists()]


@pytest.mark.parametrize("d", _dosyalar(), ids=lambda d: d.name)
def test_ham_hex_yok(d):
    if d.name == "model.py":
        return
    for n, satir in enumerate(d.read_text(encoding="utf-8").splitlines(), 1):
        if satir.lstrip().startswith(("#", '"""')):
            continue
        for h in HEX.findall(satir):
            assert (d.name, h) in SERBEST, f"{d.name}:{n} ham renk {h}"


@pytest.mark.parametrize("d", _dosyalar(), ids=lambda d: d.name)
def test_700_agirlik_ve_gradyan_yok(d):
    if d.name == "bildirim.py":      # toast = yüzen katman: gölge serbest (v5.1)
        return
    s = d.read_text(encoding="utf-8")
    assert not re.search(r"font-weight:\s*700|font\([^)]*,\s*700\)|QLinearGradient\(|qlineargradient|QGraphicsDropShadowEffect\(", s), d.name


def test_yon_secici_ve_anim_karti_tema_degisince_boyanir(qtbot):
    from arayuz.ortak import tema as T
    from arayuz.ortak.yon_secici import AnimKarti, YonSecici
    y = YonSecici(); k = AnimKarti("belirme", "Belirip kaybolma", "eye"); qtbot.addWidget(y); qtbot.addWidget(k); y.show(); k.show()
    renk = lambda w: w.grab().toImage().pixelColor(30, 30).name()      # noqa: E731
    T.mod_ata("koyu", kaydet=False, yumusak=False); qtbot.wait(50); a = (renk(y), renk(k))
    T.mod_ata("acik", kaydet=False, yumusak=False); qtbot.wait(50); b = (renk(y), renk(k))
    T.mod_ata("sistem", kaydet=False, yumusak=False)
    assert a[0] != b[0] and a[1] != b[1]
    assert y.yon() is None; y.yon_ata("sag_ust"); assert y.yon() == "sag_ust"


@pytest.mark.skipif(not __import__("os").environ.get("OLAYANI_EKRAN"), reason="ekran görüntüsü yalnız istenince")
@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_goruntu_ekranlar(pencere_yap, qtbot, mod):
    from arayuz.ortak import tema as T
    p = pencere_yap((1280, 800)); T.mod_ata(mod, kaydet=False, yumusak=False); qtbot.wait(300)
    d = KOK / "docs" / "denetim"; d.mkdir(parents=True, exist_ok=True)
    def al(ad):
        qtbot.wait(900); p.grab().save(str(d / f"v5_{ad}_{mod}.png"))
    p.gezin("olaylar"); al("olaylar")
    o = p.depo.olay_bul(p.depo.sv.bugun(), 1) if hasattr(p.depo, "olay_bul") else None
    if o is not None:
        p.gezin("olay_detay", olay=o); al("olay_detay")
    p.gezin("ayarlar", bolum="gorseller"); al("ayarlar_gorunum")
    p.gezin("youtube"); al("youtube")
    T.mod_ata("sistem", kaydet=False, yumusak=False)
