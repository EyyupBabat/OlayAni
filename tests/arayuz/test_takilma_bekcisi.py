"""Takılma bekçisi: yapay 500 ms bloklamada logs/takilma.log'a yığın yazar, normalde yazmaz; yaml önbelleği dosya değişince tazelenir."""
import time

from PySide6.QtCore import QCoreApplication

from arayuz.ortak.takilma_bekcisi import TakilmaBekcisi


def _dondur(sn):
    t = time.monotonic()
    while time.monotonic() - t < sn:
        QCoreApplication.processEvents(); time.sleep(0.01)


def _yavas_is():
    time.sleep(0.5)          # ana iş parçacığını bloklayan sahte iş


def test_normalde_yazmaz(qapp, tmp_path):
    log = tmp_path / "logs" / "takilma.log"
    b = TakilmaBekcisi(qapp, log).baslat()
    try:
        _dondur(0.8)
    finally:
        b.durdur()
    assert not log.exists() and b.kayitlar == []


def test_500ms_blokta_yigin_yazar(qapp, tmp_path):
    log = tmp_path / "logs" / "takilma.log"
    b = TakilmaBekcisi(qapp, log).baslat(); b.ekran_ata("olaylar")
    try:
        _dondur(0.3); _yavas_is(); _dondur(0.4); _yavas_is(); _dondur(0.4)      # iki ayrı takılma, aynı yığın
    finally:
        b.durdur()
    metin = log.read_text(encoding="utf-8")
    assert "ekran=olaylar" in metin and "_yavas_is" in metin
    assert "×2" in metin                                # aynı yığın tekrarı sayıldı (tam yığın bir kez)
    assert metin.count("_yavas_is  |") == 1
    assert all(k[0] >= 0.3 for k in b.kayitlar)


def test_dosya_boyutu_sinirli(qapp, tmp_path):
    log = tmp_path / "takilma.log"; log.write_text("x" * 1_000_010, encoding="utf-8")
    b = TakilmaBekcisi(qapp, log)
    assert b.en_cok == 3_000_000                           # olayani.saglam.log_dondur ile 3 MB
    b.en_cok = 1_000_000
    b._yaz(0.4, [("a.py", "f", 1, "x")])
    assert log.with_suffix(".log.1").exists() and log.stat().st_size < 1000


def test_yaml_onbellek(hafif_kok_yaml=None):
    import pytest
    pytest.importorskip("olayani.kesit.ayar")
    from olayani.kesit import ayar
    from arayuz.ortak import yaml_onbellek
    asil = ayar._ham
    try:
        assert yaml_onbellek.kur()
        a = ayar._ham(); a["__x"] = 1
        assert "__x" not in ayar._ham()                 # kopya döner, önbellek bozulmaz
    finally:
        ayar._ham = asil; ayar._olayani_onbellekli = False
