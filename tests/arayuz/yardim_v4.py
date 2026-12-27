"""v4 arayüz testleri için ortak düzenek (Edit Konsolu, Yorum Stüdyosu, Kapak, YouTube): hafif kök + küçük sahte olay klasörü.
Gerçek output/ KOPYALANMAZ; kaynak videolar ffmpeg lavfi ile 3 sn 320x180. Ağ yok, masaüstüne bildirim yok."""
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

GERCEK_KOK = Path(__file__).resolve().parents[2]
FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
ffmpeg_gerek = pytest.mark.skipif(not FF, reason="ffmpeg yok")


def sahte_mp4(yol, sn=3, boyut="320x180"):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=10:duration={sn}",
                        "-f", "lavfi", "-i", f"sine=frequency=440:duration={sn}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(yol)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def _temizle():
    for ad in [m for m in sys.modules if m in ("olayani", "dinle", "arayuz") or m.startswith(("olayani.", "arayuz."))]:
        del sys.modules[ad]


@pytest.fixture(scope="session")
def sahte_kesit_dosyasi(tmp_path_factory):
    y = tmp_path_factory.mktemp("sahte_kesit") / "kesit_genis.mp4"
    if FF:
        sahte_mp4(y, 3)
    return y


@pytest.fixture
def hafif_kok(tmp_path, monkeypatch):
    """Boş geçici kök (config kopyası). olayani.*/arayuz.* temiz yeniden içe aktarılır."""
    shutil.copy2(GERCEK_KOK / "paket" / "config.varsayilan.yaml", tmp_path / "config.yaml")      # gerçek config.yaml okunmaz
    (tmp_path / "data" / "durum").mkdir(parents=True)
    monkeypatch.setenv("OLAYANI_KOK", str(tmp_path))
    monkeypatch.delenv("OLAYANI_TAKLIT", raising=False)
    _temizle()
    yield tmp_path
    _temizle()


@pytest.fixture
def olay_klasoru(hafif_kok, sahte_kesit_dosyasi):
    """Küçük sahte olay klasörü: kesit.mp4 + kesit_genis.mp4 (3 sn, 320x180) + kesit_durumu.json (ofset 0, olay 1. sn)."""
    k = hafif_kok / "output" / "2026-12-01" / "001_tstyay_00-10-00_puan5"
    k.mkdir(parents=True)
    shutil.copy2(sahte_kesit_dosyasi, k / "kesit_genis.mp4")
    shutil.copy2(sahte_kesit_dosyasi, k / "kesit.mp4")
    (k / "kesit_durumu.json").write_text(json.dumps({"pencere": {"genis": {"once_sn": 1.0}, "kesit": {"once_sn": 1.0}}}), encoding="utf-8")
    return k
