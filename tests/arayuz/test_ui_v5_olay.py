"""v5.1 Olaylar + Olay Detay yerleşimi: denetim görüntüleri (OLAYANI_V5_GORSEL=1) ve düzen kontrolleri. Sahte veri kökü, ağ yok."""
import os
from pathlib import Path

import pytest

from test_ui_olay_detay import olay_kesitsiz

GORSEL = Path(__file__).resolve().parents[2] / "docs" / "denetim"


def test_olay_ekranlari_goruntu(pencere_yap, f2, modal_sahte, qtbot, gercek_kok):
    if not os.environ.get("OLAYANI_V5_GORSEL"):
        pytest.skip("yalnız istenince")
    from arayuz.ortak import tema
    modal_sahte.kur(); olay_kesitsiz(gercek_kok.root)
    GORSEL.mkdir(parents=True, exist_ok=True)
    for boyut in ((1280, 720), (1920, 1080)):
        p = pencere_yap(boyut)
        o = next(x for x in p.depo.olaylar if x.no == 5)
        for mod in ("koyu", "acik"):
            tema.mod_ata(mod, kaydet=False, yumusak=False)
            p.gezin("olaylar"); s = p.sayfa("olaylar")
            qtbot.waitUntil(lambda: len(s.tum) == 5, timeout=10000)
            s._sekme_sec("tumu"); qtbot.waitUntil(lambda: len(s.gorunen) == 5, timeout=10000); s.tablo.vurgu.clear(); qtbot.wait(700)
            p.grab().save(str(GORSEL / f"v5_olaylar_{mod}_{boyut[0]}x{boyut[1]}.png"))
            p.olay_ac(o); d = p.sayfa("olay_detay")
            qtbot.waitUntil(lambda: d.paket is not None, timeout=15000); qtbot.wait(900)
            p.grab().save(str(GORSEL / f"v5_olay_detay_{mod}_{boyut[0]}x{boyut[1]}.png"))
