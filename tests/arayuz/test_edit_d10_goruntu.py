"""10 Aralık düzeltmeleri sonrası ekran görüntüleri (docs/denetim/d10_edit_sonra_*.png). Yalnız OLAYANI_EKRAN=1 ile çalışır; sahte kaynak, ağ yok."""
import os
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)
from test_ui_edit_konsolu import _yap, _kapat
from test_ui_youtube_v4 import servis_yt                                           # noqa: F401 (fixture)

pytestmark = [ffmpeg_gerek, pytest.mark.skipif(not os.environ.get("OLAYANI_EKRAN"), reason="ekran görüntüsü yalnız istenince")]
DENETIM = Path(__file__).resolve().parents[2] / "docs" / "denetim"
BOYUTLAR = [(1920, 1080), (1280, 720), (1024, 640), (960, 1040), (800, 600)]


def _kaydet(w, ad, boyut, tema):
    DENETIM.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(DENETIM / f"d10_edit_sonra_{ad}_{boyut[0]}x{boyut[1]}_{tema}.png"))


@pytest.mark.parametrize("tema", ["koyu", "acik"])
@pytest.mark.parametrize("boyut", BOYUTLAR)
def test_goruntu(hafif_kok, olay_klasoru, servis_yt, qtbot, tmp_path, monkeypatch, boyut, tema):
    from arayuz.ortak import tema as T
    T.baslat(QApplication.instance())
    T.mod_ata(tema, kaydet=False, yumusak=False)
    qtbot.wait(250)
    monkeypatch.setattr(servis_yt, "durum", lambda: {"bagli": False, "taklit": False})
    monkeypatch.setattr(servis_yt, "kota", lambda: {"kalan": 5})
    p = _yap(olay_klasoru, qtbot, *boyut)
    (olay_klasoru / "edit").mkdir(exist_ok=True)
    shutil.copy2(olay_klasoru / "kesit_genis.mp4", olay_klasoru / "edit" / "son.mp4")      # Kapak 'Videodan' sekmesi gerçek bir dosya açsın
    try:
        qtbot.wait(500)
        _kaydet(p, "varsayilan", boyut, tema)
        # çekmece (dar pencerede ray)
        if p.sutun.ray:
            p.sutun.ray_ac("proje")
            qtbot.wait(600)
            _kaydet(p, "cekmece_proje", boyut, tema)
            p.sutun.sekme_ata("oge")
            p.sutun.goster("yorum", -1)
            qtbot.wait(100)
            _kaydet(p, "cekmece_yorum", boyut, tema)
            p.sutun.cekmece_ac(False, animasyon=False)
            qtbot.wait(300)
        # kamera + chat + render kartı + balon
        p.onizleme.yerlesim_ayarla(True, True)
        qtbot.wait(300)
        p._render_goster("Video hazırlanıyor…")
        p.toast("Yorumlar Son bölümde görünür; önce Son bölümü ekle.")
        qtbot.wait(300)
        _kaydet(p, "kamera_chat_render", boyut, tema)
        p._render_bitti({"durum": "iptal"}, "son")
        p.onizleme.yerlesim_ayarla(False, False)
        # Dışa aktar (başlık boş, YouTube bağlı değil, kota dolu)
        p._disa_aktar()
        d = p._disa
        qtbot.waitUntil(lambda: d.form.liste.count() >= 1, timeout=5000)
        d.resize(*boyut)
        qtbot.wait(400)
        _kaydet(d, "disa_bos", boyut, tema)
        d.form.baslik.setText("Harika bir an")
        d.b_kaydet.click()
        qtbot.wait(500)
        _kaydet(d, "disa_kaydedildi", boyut, tema)
        d.video_yolu = str(tmp_path / "yok.mp4")
        d.kaydet()
        qtbot.wait(300)
        _kaydet(d, "disa_hata", boyut, tema)
        # Kapak (Dışa aktar'dan Geri)
        d.b_geri.click()
        k = p._kapak
        k.resize(*boyut)
        qtbot.wait(400)
        for i, ad in enumerate(("kapak_dosya", "kapak_oto", "kapak_video")):
            k.sekmeler.sec(i)
            qtbot.wait(700 if i == 1 else 300)
            _kaydet(k, ad, boyut, tema)
        p._adim_kapat("_kapak")
        p._adim_kapat("_disa")
        # Stüdyo
        from arayuz.yorum_studyo import StudyoPenceresi
        s = StudyoPenceresi(olay_klasoru, sablon_klasoru=tmp_path)
        s.resize(*boyut)
        s.show()
        qtbot.wait(500)
        _kaydet(s, "studyo", boyut, tema)
        s.close()
    finally:
        p._adim_kapat("_disa")
        p._adim_kapat("_kapak")
        _kapat(p)
        from conftest import _mesajlar
        _mesajlar.clear()           # yalnız görüntü alma testi: Qt çok ortamlı ses/medya uyarıları denetim konusu değil
        T.mod_ata("sistem", kaydet=False, yumusak=False)
