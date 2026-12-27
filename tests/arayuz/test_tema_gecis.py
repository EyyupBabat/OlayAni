"""Tema geçiş efekti: başlar, bitince örtü kalkar, art arda tek örtü, ayar kapalıyken örtü yok, kare süresi. Ağsız; ayar geçici XDG_CONFIG_HOME'a yazar."""
import time

import pytest
from PySide6.QtWidgets import QApplication, QHBoxLayout, QWidget

from arayuz.ortak import tema as T
from arayuz.ortak import tema_gecis as G
from arayuz.ortak.tema_anahtari import TemaAnahtari


@pytest.fixture
def pencere(qtbot, monkeypatch):
    monkeypatch.setattr(G, "azaltilmis_hareket", lambda: False)      # CI'daki Windows'ta sistem animasyonu kapalı olabilir: ortamdan bağımsız
    T.baslat(QApplication.instance(), izle=False)
    T.mod_ata("koyu", yumusak=False)
    G.ata(True)
    w = QWidget(); w.resize(900, 600); h = QHBoxLayout(w); h.addWidget(TemaAnahtari()); qtbot.addWidget(w); w.show()
    qtbot.waitExposed(w)
    yield w
    G.temizle(); G.ata(True); T.mod_ata("koyu", yumusak=False)


def _ortu(w):
    return [o for o in G._yon.ortuler if o.parent() is w]


def test_efekt_baslar_ve_biter(pencere, qtbot):
    T.mod_ata("acik")
    assert G.aktif() and len(_ortu(pencere)) == 1
    qtbot.waitUntil(lambda: not G.aktif(), timeout=3000)
    assert not _ortu(pencere)


def test_art_arda_tek_ortu(pencere, qtbot):
    T.mod_ata("acik"); T.mod_ata("koyu"); T.mod_ata("acik")
    assert len(_ortu(pencere)) == 1 and len(G._yon.ortuler) == 1
    qtbot.waitUntil(lambda: not G.aktif(), timeout=3000)


def test_ayar_kapaliyken_ortu_yok(pencere):
    G.ata(False)
    assert not G.acik_mi()
    T.mod_ata("acik")
    assert not G.aktif()


def test_azaltilmis_hareket_ortu_yok(pencere, monkeypatch):
    monkeypatch.setattr(G, "azaltilmis_hareket", lambda: True)
    T.mod_ata("acik")
    assert not G.aktif()


def test_kare_suresi(pencere):
    T.mod_ata("acik")
    o = _ortu(pencere)[0]; G._yon.an.pause()
    ms = []
    for i in range(1, 30):
        G._yon.an.setCurrentTime(int(G.SURE_MS * 0.4 * i / 30))
        o.repaint(); ms.append(o.son_kare_ms)
    ms.sort()
    assert ms[len(ms) // 2] < 8, ms          # ortanca kare: 60 fps bütçesi (16 ms) içinde rahat
