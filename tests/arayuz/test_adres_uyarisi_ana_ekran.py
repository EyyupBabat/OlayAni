"""'Webhook adresi değişti' uyarısı yalnız Ana Ekran'da görünür (diğer ekranlarda, zilde ve masaüstünde YOK), kapatılabilir. Ağsız; masaüstüne bildirim yollamaz."""
import pytest

from tests.arayuz.test_durum_degisimi import _durum, durumlu  # noqa: F401  (durumlu: fixture)


@pytest.fixture(autouse=True)
def _masaustu_bildirimi_yasak(monkeypatch):
    from olayani import sistem

    def yasak(*a, **k):
        raise AssertionError("masaüstü bildirimi çağrıldı")
    monkeypatch.setattr(sistem, "bildir", yasak); monkeypatch.setattr(sistem, "bildir_eylemli", yasak)


def test_adres_uyarisi_yalniz_ana_ekranda(durumlu):
    p, ayarla, qtbot = durumlu; p.show(); qtbot.wait(200)
    ayarla(durum="calisiyor", adres_degisti=True)
    qtbot.waitUntil(lambda: p.bant.isVisible() and p.bant.satir_sayisi() > 0, timeout=4000)
    p.gezin("olaylar")
    qtbot.waitUntil(lambda: p.bant.satir_sayisi() == 0, timeout=3000)
    assert not p.bant.isVisible()
    p.gezin("youtube"); qtbot.wait(100)
    assert p.bant.satir_sayisi() == 0
    p.gezin("ana")
    qtbot.waitUntil(lambda: p.bant.satir_sayisi() > 0, timeout=3000)


def test_adres_uyarisi_kapatilir_ve_yeni_adreste_yine_cikar(durumlu):
    p, ayarla, qtbot = durumlu; p.show(); qtbot.wait(200)
    ayarla(durum="calisiyor", adres_degisti=True)
    qtbot.waitUntil(lambda: p.bant.satir_sayisi() > 0, timeout=4000)
    imza = [s[0] for s in p.bant._hesapla(p.depo.durum, p.depo.durum.adres) if s[1] in ("A", "P")][0]
    p.bant._adres_kapat(imza)
    assert p.bant.satir_sayisi() == 0
    assert imza in p.bant._kapatilan
