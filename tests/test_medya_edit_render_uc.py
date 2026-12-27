"""edit_render: uç değerlerde (bitiş 0, çok kısa parça, kısılma/ses uçları) render düşmez ve kilitlenmez (sentetik 320x180, ağsız)."""
import importlib
import shutil
import subprocess

import pytest

pytestmark = [pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg yok")]


@pytest.fixture
def M(kok, tmp_path):
    class _M: pass
    m = _M()
    m.er = importlib.import_module("olayani.medya.edit_render")
    m.ep = importlib.import_module("olayani.medya.edit_proje")
    k = tmp_path / "001_tst_00-01-00_puan5"
    k.mkdir()
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=6",
                        "-f", "lavfi", "-i", "sine=duration=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(k / "kesit.mp4")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    m.k = k
    return m


def _p(M, kanca=(1.0, 2.5), ana=(0.0, 4.0), son=(4.0, 6.0), **son_ek):
    p = M.ep.varsayilan_proje({"sure": 6.0, "genislik": 320, "yukseklik": 180, "fps": 10.0}, 6.0)
    p["bolumler"] = {"kanca": {"bas": kanca[0], "bit": kanca[1]}, "ana": {"bas": ana[0], "bit": ana[1], "kesilenler": []},
                     "son": {"bas": son[0], "bit": son[1], "ses_modu": "normal", "azalma_sn": 2.0, **son_ek}}
    return p


def _render(M, p):
    return M.er.render(M.k, p, M.k / "edit" / "o.mp4", onizleme=True)


def test_yere_kadar_bitis_sifir(M):
    """Kullanıcı hatası: 'Seçilen yere kadar' + bitiş 0,0 -> mod yok sayılır, ana akış sonuna sabitlenir, render tamam."""
    p = _p(M, ana=(0.0, 0.0), son=(0.0, 3.0), secim="yere_kadar")
    t, hata, uy = M.ep.dogrula(p)
    assert not hata and any("yere_kadar" in u for u in uy)
    assert t["bolumler"]["ana"]["bit"] == 6.0 and "secim" not in t["bolumler"]["son"]
    r = _render(M, p)
    assert r["durum"] == "tamam", r


def test_sifir_sureli_ana(M):
    r = _render(M, _p(M, ana=(0.0, 0.0), son=(0.0, 2.0)))
    assert r["durum"] == "tamam", r


def test_cok_kisa_parcalar_atlanir(M):
    r = _render(M, _p(M, kanca=(0.0, 0.0), ana=(0.0, 0.03), son=(0.03, 0.06), azalma_sn=2.0))
    assert r["durum"] == "hata" and "süre" in " ".join(r["hatalar"]).lower()      # hiç parça kalmadı -> anlaşılır hata, kilitlenme yok


def test_kisa_parca_digerlerini_bozmaz(M):
    r = _render(M, _p(M, kanca=(1.0, 1.03), ana=(0.0, 2.0), son=(2.0, 2.05)))
    assert r["durum"] == "tamam", r
    assert any("kısa" in u for u in r["uyarilar"])


@pytest.mark.parametrize("ek,ses", [({"ses_modu": "azalarak", "azalma_sn": 0.0}, {}),
                                    ({"ses_modu": "azalarak", "azalma_sn": 10.0, "azalma_hedef_db": -20.0}, {}),
                                    ({"ses_modu": "azalarak", "azalma_sn": 10.0}, {"seviye_db": -60, "giris_fade_sn": 5, "cikis_fade_sn": 10}),
                                    ({}, {"seviye_db": 20})])
def test_ses_uc_degerleri(M, ek, ses):
    p = _p(M, **ek)
    p["ses"].update(ses)
    r = _render(M, p)
    assert r["durum"] == "tamam", r


def test_yere_kadar_sifir_yorumlu_kancasiz(M):
    p = _p(M, kanca=(0.0, 0.0), ana=(0.0, 0.0), son=(0.0, 3.0), secim="yere_kadar")
    p["yorumlar"]["ogeler"] = [{"id": "a", "metin": "oha ne oldu", "nick": "t", "gecikme": 0.1,
                                "giris": {"tur": "kayarak", "yon": "ust", "mesafe": 45, "sure": 0.25}, "x": 540, "y": 1300}]
    p["altyazi"]["parcalar"] = [{"bas": 0.0, "bit": 0.0, "metin": "x"}, {"bas": 0.1, "bit": 1.0, "metin": "merhaba"}]
    r = _render(M, p)
    assert r["durum"] == "tamam", r


@pytest.mark.parametrize("onizleme", [True, False])
def test_gercek_proje_yapisi_zoom_tek_kutu(M, tmp_path, onizleme):
    """Gerçek hata: 16:9 kaynak + zoom (hareketli kadraj) + sıfır süreli son + ana akış dışı altyazı. Şerit yuvarlaması çıktıdan dar kalıp
    ffmpeg crop 'Invalid too big' ile düşüyordu."""
    k = M.k
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=6",
                        "-f", "lavfi", "-i", "sine=duration=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(k / "kesit.mp4")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = M.ep.varsayilan_proje({"sure": 6.0, "genislik": 640, "yukseklik": 360, "fps": 10.0}, 6.0)
    p["bolumler"] = {"kanca": {"bas": 3.0, "bit": 4.0}, "ana": {"bas": 0.0, "bit": 5.0, "kesilenler": []},
                     "son": {"bas": 5.0, "bit": 5.0, "ses_modu": "normal", "azalma_sn": 2.0}}
    p["zoomlar"] = [{"bas": 1.0, "bit": 2.5, "oran": 0.07, "rampa": 0.45}, {"bas": 3.0, "bit": 4.0, "oran": 0.04, "rampa": 0.45}]
    p["altyazi"]["parcalar"] = [{"bas": 5.0, "bit": 6.0, "metin": "disarida"}]
    p = M.ep.dogrula(p)[0]
    s = M.er.render(k, p, k / "edit" / "c.mp4", onizleme=onizleme)
    assert s["durum"] == "tamam", s
