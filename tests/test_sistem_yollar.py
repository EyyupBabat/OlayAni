"""Kurulu modda veri/kurulum kökü seçimi (platform taklidiyle): Linux ~/Programlar/OlayAni (eski ~/.local/share/olayani korunur),
Windows exe yanındaki veri\\ (eski %LOCALAPPDATA%\\OlayAni varsa o). Ağ/diske yazma yok (yalnız tmp_path klasörleri)."""
import sys
from pathlib import Path

import pytest

from olayani import sistem


@pytest.fixture
def ev(tmp_path, monkeypatch):
    for k in ("OLAYANI_KOK", "OLAYANI_KURULUM_KOKU", "XDG_DATA_HOME", "LOCALAPPDATA"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("OLAYANI_KURULU", "1")
    return tmp_path


def test_linux_varsayilan_programlar(ev, monkeypatch):
    monkeypatch.setattr(sistem, "WINDOWS", False)
    assert sistem._linux_veri_koku() == ev / "Programlar" / "OlayAni"
    assert sistem.veri_klasoru() == ev / "Programlar" / "OlayAni" / "veri"
    assert sistem.kurulum_koku() == ev / "Programlar" / "OlayAni"


def test_linux_eski_kurulum_tasinana_kadar_kullanilir(ev, monkeypatch):
    monkeypatch.setattr(sistem, "WINDOWS", False)
    (ev / ".local/share/olayani/veri").mkdir(parents=True)
    assert sistem.veri_klasoru() == ev / ".local/share/olayani/veri"
    (ev / "Programlar" / "OlayAni").mkdir(parents=True)        # taşındı: yeni yer kazanır
    assert sistem.veri_klasoru() == ev / "Programlar" / "OlayAni" / "veri"


def test_linux_eski_yalniz_not_dosyasi_yeniyi_bozmaz(ev, monkeypatch):
    monkeypatch.setattr(sistem, "WINDOWS", False)
    (ev / ".local/share/olayani").mkdir(parents=True)
    (ev / ".local/share/olayani/NEREYE_TASINDI.txt").write_text("x")
    assert sistem.veri_klasoru() == ev / "Programlar" / "OlayAni" / "veri"


def test_linux_ortam_degiskenleri(ev, monkeypatch):
    monkeypatch.setattr(sistem, "WINDOWS", False)
    monkeypatch.setenv("XDG_DATA_HOME", str(ev / "xdg"))
    assert sistem._linux_veri_koku() == ev / "xdg" / "olayani"
    monkeypatch.setenv("OLAYANI_KURULUM_KOKU", str(ev / "ozel"))
    assert sistem._linux_veri_koku() == ev / "ozel"
    monkeypatch.setenv("OLAYANI_KOK", str(ev / "baska" / "veri"))
    assert sistem.veri_klasoru() == (ev / "baska" / "veri").resolve()


def _paketli(ev, monkeypatch):
    exe_dizin = ev / "D" / "Programlar" / "OlayAni"
    exe_dizin.mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dizin / "OlayAni.exe"))
    monkeypatch.setattr(sistem, "WINDOWS", True)
    monkeypatch.setenv("LOCALAPPDATA", str(ev / "AppData" / "Local"))
    return exe_dizin


def test_windows_yeni_kurulum_exe_yanindaki_veri(ev, monkeypatch):
    exe = _paketli(ev, monkeypatch)
    assert sistem.veri_klasoru() == exe.resolve() / "veri"          # ikisi de yok: yeni yer
    (exe / "veri").mkdir()
    (ev / "AppData/Local/OlayAni").mkdir(parents=True)
    assert sistem.veri_klasoru() == exe.resolve() / "veri"          # yeni var: yeni kazanır
    assert sistem.kurulum_koku() == exe.resolve()


def test_windows_eski_kurulum_bozulmaz(ev, monkeypatch):
    exe = _paketli(ev, monkeypatch)
    eski = ev / "AppData/Local/OlayAni"
    eski.mkdir(parents=True)
    assert sistem.veri_klasoru() == eski                            # yalnız eski var: eski kullanılır
