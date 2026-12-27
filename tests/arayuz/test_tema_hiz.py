"""Tema geçişi anında tepki verir: hızlı art arda basışta son basış kazanır, ara geçişler birleşir, ana iş parçacığı kilitlenmez. Ağsız."""
import time

import pytest

T = G = None            # conftest modülleri yeniden yükler: içe aktarma fixture içinde yapılır


@pytest.fixture
def pencere(pencere_yap, monkeypatch, gercek_kok):
    global T, G
    from arayuz.ortak import tema as T
    from arayuz.ortak import tema_gecis as G
    monkeypatch.setattr(G, "azaltilmis_hareket", lambda: False)
    G.ata(True)
    from PySide6.QtWidgets import QApplication
    p = pencere_yap((1280, 800))
    T.baslat(QApplication.instance(), izle=False)
    T.mod_ata("koyu", yumusak=False)
    yield p
    G.temizle(); G.ata(True); T.bekleyeni_uygula(); T.mod_ata("koyu", yumusak=False)


def _sayac(monkeypatch):
    n = {"uygula": 0}
    asil = T._uygula

    def sar(*a, **k):
        n["uygula"] += 1
        return asil(*a, **k)
    monkeypatch.setattr(T, "_uygula", sar)
    return n


def test_hizli_basista_son_secim_kazanir(pencere, qtbot, monkeypatch, capsys):
    """10 hızlı basış (aç/koyu dönüşümlü, sonuncusu 'acik'): her basış anında döner, tek uygulama yapılır, sonuç = son seçim."""
    n = _sayac(monkeypatch)
    anahtar = pencere.tema_anahtari
    modlar = ["acik", "koyu"] * 4 + ["koyu", "acik"]
    tepki = []
    t0 = time.perf_counter()
    for m in modlar:
        t = time.perf_counter(); T.mod_ata_gec(m); tepki.append((time.perf_counter() - t) * 1000)
        assert T.mod() == m                                   # seçim anında görünür
    cagri_toplam = (time.perf_counter() - t0) * 1000
    assert n["uygula"] == 0                                    # henüz ağır iş yok
    qtbot.waitUntil(lambda: T.etkin() == "acik" and not G.aktif() or n["uygula"] >= 1, timeout=5000)
    qtbot.waitUntil(lambda: not G.aktif(), timeout=5000)
    toplam = (time.perf_counter() - t0) * 1000
    assert n["uygula"] == 1 and T.mod() == "acik" and T.etkin() == "acik"
    assert max(tepki) < 25, tepki                              # basış tepkisi (ana iş parçacığı)
    assert cagri_toplam < 150
    with capsys.disabled():
        print(f"\nTEMA10 SONRA: 10 basış çağrı toplam {cagri_toplam:.0f} ms | en yavaş tepki {max(tepki):.1f} ms | 1 uygulama | uçtan uca {toplam:.0f} ms")
    assert anahtar is None or anahtar._sec == 2


def test_yeni_basis_suren_animasyonu_keser(pencere, qtbot):
    T.mod_ata_gec("acik"); qtbot.waitUntil(G.aktif, timeout=3000)
    T.mod_ata_gec("koyu")
    assert not G.aktif()                                       # anında kesildi
    qtbot.waitUntil(lambda: T.etkin() == "koyu", timeout=3000)
    qtbot.waitUntil(lambda: not G.aktif(), timeout=3000)
    assert len(G._yon.ortuler) == 0


def test_anahtar_tiklaninca_secim_hemen_boyanir(pencere, qtbot):
    a = pencere.tema_anahtari
    a._sec_yay(2)
    assert a._sec == 2 and T.mod() == "acik"
    qtbot.waitUntil(lambda: T.etkin() == "acik", timeout=3000)
    qtbot.waitUntil(lambda: not G.aktif(), timeout=3000)
