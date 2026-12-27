"""Edit Konsolu sağ özellik paneli: hiçbir alt widget panelin görünür genişliğinin dışına taşmaz (4 pencere boyutu, bütün sekmeler)."""
import pytest
from PySide6.QtWidgets import QApplication, QWidget

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)
from test_ui_edit_konsolu import _yap, _kapat

pytestmark = ffmpeg_gerek
BOYUTLAR = [(1300, 800), (1280, 720), (1024, 640), (800, 600)]


def _tasanlar(panel):
    """SagPanel içinde viewport sağ kenarını aşan görünür widget'lar."""
    vp = panel.viewport()
    en = vp.width()
    icerik = panel.widget()
    kotu = []
    if icerik.width() > en:
        kotu.append(f"icerik {icerik.width()}>{en}")
    for w in icerik.findChildren(QWidget):
        if not w.isVisibleTo(icerik) or w.width() <= 0:
            continue
        sag = w.mapTo(icerik, w.rect().topRight()).x()
        if sag > en - 1:
            kotu.append(f"{type(w).__name__}:{getattr(w, 'text', lambda: '')() if hasattr(w, 'text') else ''}:{sag}>{en}")
    return kotu


@pytest.mark.parametrize("boyut", BOYUTLAR)
def test_sag_panel_tasmaz(hafif_kok, olay_klasoru, qtbot, boyut):
    from arayuz.ortak import tema
    tema.baslat(QApplication.instance())
    p = _yap(olay_klasoru, qtbot, *boyut)
    try:
        s = p.sutun
        if s.ray:                       # dar pencere: panel çekmecede açılır
            s.cekmece_ac(True)
            qtbot.wait(450)
        sorun = {}
        s.sekme_ata("proje")
        qtbot.wait(50)
        sorun["proje"] = _tasanlar(s.proje_panel)
        for tur in ("kamera", "kadraj", "altyazi", "yazi", "ses", "yorum", "bolum", "klip", "kesilen"):
            for idx in (-1, 0):
                s.goster(tur, idx)
                qtbot.wait(20)
                sorun[f"{tur}{idx}"] = _tasanlar(s.oge_panel)
        s.sekme_ata("proje")
        sorun = {k: v for k, v in sorun.items() if v}
        assert not sorun, sorun
        # Animasyon sekmesi (galeri)
        s.sekme_ata("animasyon")
        qtbot.wait(20)
        g = s.galeri
        gen = g.width()
        taşan = [type(w).__name__ for w in g.findChildren(QWidget)
                 if w.isVisibleTo(g) and w.width() > 0 and w.mapTo(g, w.rect().topRight()).x() > gen]
        assert not taşan, taşan
    finally:
        _kapat(p)
