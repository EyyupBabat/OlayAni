"""Yorum ekle diyaloğu (v5.3): 8 yön + 8 giriş + 3 son seçeneği, 5 hazır şablon, uygula() dönüşü. Ağ yok, dosya yazmaz (şablon klasörü geçici)."""
import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from olayani.medya import yorum_anim as ya

DENETIM = Path(__file__).resolve().parents[2] / "docs" / "denetim"


def _proje(bas=30.0, bit=40.0, mod="azalarak"):
    return {"bolumler": {"son": {"bas": bas, "bit": bit, "ses_modu": mod}}, "yorumlar": {"ogeler": []}}


@pytest.fixture
def dlg(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("OLAYANI_YORUM_SABLON_KLASORU", str(tmp_path))
    from arayuz.edit.yorum_ekle import YorumEkleDiyalogu
    sonuc = []
    d = YorumEkleDiyalogu(_proje(), 24.2, sonuc.append, en_cok=[("oha", 142), ("KEKW", 88)])
    qtbot.addWidget(d); d.show(); d.sonuc = sonuc
    yield d
    d.close()


def test_bos_yorum_eklenmez(dlg):
    dlg._onayla(); assert dlg.hata.isVisibleTo(dlg) and not dlg.sonuc and "Yorum boş" in dlg.hata.text()


def test_vazgec_none_dondurur_ve_bir_kez(dlg):
    dlg.reject(); assert dlg.sonuc == [None]


@pytest.mark.parametrize("yon", ya.YONLER)
def test_sekiz_yon(dlg, yon):
    dlg.metin.setText("oha"); dlg.yon._kareler[yon].click(); dlg._yon_secildi(yon)
    dlg._onayla(); g = dlg.sonuc[0]["yorumlar"][0]["giris"]
    assert g["tur"] == "kayarak" and g["yon"] == yon


@pytest.mark.parametrize("tur", ya.GIRIS_TURLERI)
def test_sekiz_giris(dlg, tur):
    assert tur in dlg._kartlar
    dlg.metin.setText("oha"); dlg._kartlar[tur].click(); dlg._onayla()
    o = dlg.sonuc[0]["yorumlar"][0]; assert o["giris"]["tur"] == tur
    if tur in ("kayarak", "ekran_disindan"): assert o["giris"]["yon"] in ya.YONLER
    ya.konum(o, 0.5)       # hesap çökmez


def test_orta_nokta_yonlu_hareketi_belirmeye_cevirir(dlg):
    dlg._kart_secildi("ekran_disindan"); dlg._yon_secildi(None); assert dlg.d["tur"] == "belirme"


def test_cikis_ve_kalma(dlg):
    dlg.metin.setText("a"); dlg._yon_secildi("sag"); dlg.cikis.setCurrentIndex(2); dlg.cikis.activated.emit(2)
    dlg._onayla(); o = dlg.sonuc[0]["yorumlar"][0]; assert o["cikis"]["tur"] == "kayarak" and o["cikis"]["yon"] == "sol" and o["kalis"] == 2.0


def test_uc_son_secenegi_ve_uygula(dlg):
    from arayuz.edit.yorum_ekle import uygula
    for mod, ses, bas in (("yorumlar", "normal", 30.0), ("kis", "azalarak", 30.0), ("kadar", "azalarak", 24.2)):
        dlg.sonuc.clear(); dlg.metin.setText("oha"); dlg._son_sec(mod); dlg._bitti = False; dlg._onayla()
        p = _proje(); idx = uygula(p, dlg.sonuc[0]); so = p["bolumler"]["son"]
        assert so["ses_modu"] == ses and so["bas"] == bas and so["bit"] >= so["bas"] and idx == [0] and len(p["yorumlar"]["ogeler"]) == 1


def test_gecikme_baslangica_gore(dlg):
    from arayuz.edit.yorum_ekle import uygula
    dlg.metin.setText("a"); dlg.baslangic.setValue(35.0); dlg._onayla()
    p = _proje(); uygula(p, dlg.sonuc[0]); assert p["yorumlar"]["ogeler"][0]["gecikme"] == 5.0
    p = _proje(bas=50.0); uygula(p, dlg.sonuc[0]); assert p["yorumlar"]["ogeler"][0]["gecikme"] == 0.0


def test_bes_hazir_sablon_secilir(dlg):
    ids = [dlg.sablon.itemData(i) for i in range(dlg.sablon.count())]
    for s in ("belir_kaybol", "her_yonden", "yigin", "sarsintili", "isinlanma"): assert s in ids
    dlg.metin.setText("oha"); dlg._sablon_sec(ids.index("her_yonden"))
    assert dlg._cok_bar.isVisibleTo(dlg) and "8 yorum" in dlg._cok_et.text()
    dlg._hepsini(); assert len(dlg.sonuc[0]["yorumlar"]) == 8


def test_sablon_sekiz_yorum_yalniz_ilkini(dlg):
    dlg.metin.setText("oha"); dlg._sablon_sec([dlg.sablon.itemData(i) for i in range(dlg.sablon.count())].index("yigin"))
    dlg._cok_bar.findChildren(type(dlg.ekle))[0] if False else None
    dlg._sablon_cok = None; dlg._onayla(); assert len(dlg.sonuc[0]["yorumlar"]) == 1 and dlg.sonuc[0]["yorumlar"][0]["giris"]["tur"] == "yigin"


def test_sablon_kaydet(dlg, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Benim şablonum", True)))
    dlg.metin.setText("a"); dlg._kart_secildi("ziplama"); dlg._sablon_kaydet()
    assert dlg._sablon_kayit and any(s["id"] == dlg._sablon_kayit for s in ya.listele())


def test_cok_yazilan_cipi_metni_doldurur(dlg):
    from PySide6.QtWidgets import QPushButton
    [b for b in dlg.findChildren(QPushButton) if b.text().startswith("oha")][0].click(); assert dlg.metin.text() == "oha"


def test_surukle_yeri_degistirir(dlg):
    dlg._surukle(0.2, 0.9); dlg.metin.setText("x"); dlg._onayla(); o = dlg.sonuc[0]["yorumlar"][0]
    assert abs(o["x"] - 0.2 * 1080) < 1 and abs(o["y"] - 0.9 * 1920) < 1


@pytest.mark.skipif(not os.environ.get("OLAYANI_EKRAN"), reason="ekran görüntüsü yalnız istenince")
@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_goruntu_yorum_ekle(dlg, mod, qtbot):
    from arayuz.ortak import tema as T
    T.mod_ata(mod, kaydet=False, yumusak=False); qtbot.wait(150); dlg.metin.setText("oha"); dlg._yon_secildi("sag"); dlg._kart_secildi("kayarak"); qtbot.wait(450)
    DENETIM.mkdir(parents=True, exist_ok=True); dlg.grab().save(str(DENETIM / f"v5_yorum_ekle_{mod}.png")); T.mod_ata("sistem", kaydet=False, yumusak=False)
