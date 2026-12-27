"""Yerleşim modeli [Oyun][Kamera][Chat]: dilimler, geçiş (eski proje), render (siyah bant yok), oyun_kadrajla (sentetik, ağsız)."""
import importlib
import shutil
import subprocess

import pytest

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.fixture
def ep(kok):
    return importlib.import_module("olayani.medya.edit_proje")


def test_dilimler_dort_olasilik(ep):
    p = ep.varsayilan_proje()
    assert ep.yerlesim_dilimleri(p) == [("oyun", 0.0, 1.0)]
    ep.yerlesim_ata(p, True, True, False)
    d = ep.yerlesim_dilimleri(p)
    assert [x[0] for x in d] == ["kamera", "oyun"] and d[0][2] == d[1][1] and d[1][2] == 1.0
    ep.yerlesim_ata(p, True, True, True)
    assert [x[0] for x in ep.yerlesim_dilimleri(p)] == ["kamera", "oyun", "chat"]
    ep.yerlesim_ata(p, True, False, True)
    assert [x[0] for x in ep.yerlesim_dilimleri(p)] == ["oyun", "chat"]
    px = ep.dilim_pikselleri(p)
    assert px[0][1] == 0 and px[-1][2] == 1920 and all(a[2] == b[1] for a, b in zip(px, px[1:]))
    assert ep.yerlesim_ata(p, False, False, False) == {"oyun": True, "kamera": False, "chat": False}      # oyun hep açık


def test_eski_proje_gecisi_ve_kutu_korunur(ep):
    p = ep.varsayilan_proje()
    del p["kirpma"]["yerlesim"], p["kirpma"]["chat"]
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 1500.0, "y": 700.0, "w": 360.0, "h": 280.0}})
    t, hata, _ = ep.dogrula(p)
    assert not hata and ep.yerlesim_sec(t) == {"oyun": True, "kamera": True, "chat": False}
    ep.yerlesim_ata(t, True, False, True)
    t2 = ep.dogrula(t)[0]
    assert ep.yerlesim_sec(t2) == {"oyun": True, "kamera": False, "chat": True}
    assert t2["kirpma"]["ust_alt"]["kamera"]["x"] == 1500.0 and t2["kirpma"]["chat"]            # kapatılan kutu korunur
    ep.yerlesim_ata(t2, True, True, False)
    assert ep.dogrula(t2)[0]["kirpma"]["ust_alt"]["kamera"]["x"] == 1500.0
    bozuk = ep.varsayilan_proje()
    bozuk["kirpma"]["yerlesim"] = {"chat": True}
    bozuk["kirpma"]["chat"] = {"x": "a"}
    t3, hata, uy = ep.dogrula(bozuk)
    assert not hata and uy and ep.yerlesim_sec(t3)["chat"]            # varsayılan kutu ile


def _ort(yol, y0, y1, W=540, H=960):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(yol), "-vf", f"select=eq(n\\,3),crop={W}:{y1 - y0}:0:{y0},scale=1:1,format=gray",
                        "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True)
    return r.stdout[0]


@pytest.mark.skipif(not FF, reason="ffmpeg yok")
@pytest.mark.parametrize("kamera,chat", [(False, False), (True, False), (True, True), (False, True)])
def test_render_yerlesim_siyah_bant_yok(kok, tmp_path, kamera, chat):
    er = importlib.import_module("olayani.medya.edit_render")
    ep = importlib.import_module("olayani.medya.edit_proje")
    k = tmp_path / "001_t_00-01-00_puan5"
    k.mkdir()
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=10:duration=3",
                        "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                        str(k / "kesit.mp4")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = ep.varsayilan_proje({"sure": 3.0, "genislik": 640, "yukseklik": 360, "fps": 10.0}, 3.0)
    p["bolumler"]["kanca"] = {"bas": 0.0, "bit": 0.0}
    ep.yerlesim_ata(p, True, kamera, chat, kamera_kutusu={"x": 480.0, "y": 10.0, "w": 150.0, "h": 90.0}, chat_kutusu={"x": 0.78, "y": 0.0, "w": 0.22, "h": 1.0})
    p = ep.dogrula(p)[0]
    out = k / "edit" / "o.mp4"
    s = er.render(k, p, out, onizleme=True)
    assert s["durum"] == "tamam", s
    d = ep.dilim_pikselleri(p, 960)
    for tur, y0, y1 in d:
        assert y1 > y0
    oyun = [x for x in d if x[0] == "oyun"][0]
    assert _ort(out, oyun[2] - 40, oyun[2]) > 40          # oyun diliminin alt kenarı dolu (karartılmış arka plan değil)


@pytest.mark.skipif(not FF, reason="ffmpeg yok")
def test_oyun_kadrajla_hareket_ve_merkez(kok, tmp_path):
    ok = importlib.import_module("olayani.medya.oyun_kadraj")
    ep = importlib.import_module("olayani.medya.edit_proje")
    k = tmp_path / "olay"
    k.mkdir()
    # sağ yarıda hareket eden kutu, sol yarı donuk
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=0x202020:size=640x360:rate=10:duration=8",
                        "-vf", "drawbox=x='480+60*sin(t*3)':y='100+60*cos(t*2)':w=80:h=80:color=white:t=fill", "-c:v", "libx264", "-g", "5",
                        "-pix_fmt", "yuv420p", str(k / "kesit.mp4")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = ep.varsayilan_proje({"sure": 8.0, "genislik": 640, "yukseklik": 360, "fps": 10.0}, 8.0)
    b = ok.oyun_kadrajla(k, p)
    assert b["yontem"] == "hareket" and b["cx"] > 0.6 and abs(b["w"] / b["h"] - 9 / 16) < 0.02 and b["x"] + b["w"] <= 640
    ok.kadraj_uygula(p, b)
    assert p["kirpma"]["kareler"][0]["cx"] > 0.6
    assert ok.oyun_kadrajla(tmp_path / "yok", p)["yontem"] == "merkez"        # dosya yok -> merkez, fırlatmaz
