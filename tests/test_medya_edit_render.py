"""olayani.medya.edit_render + kapak: sentetik 320x180 kaynakla önizleme render, iptal, ass_uret, NVENC yedeği, kapak (ağsız)."""
import importlib
import shutil
import subprocess
import threading

import pytest

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
pytestmark = [pytest.mark.skipif(not FF, reason="ffmpeg yok")]


def _mp4(yol, sn, boyut="320x180"):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=10:duration={sn}",
                        "-f", "lavfi", "-i", f"sine=frequency=440:duration={sn}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(yol)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def M(kok):
    class _M: pass
    m = _M()
    m.er = importlib.import_module("olayani.medya.edit_render")
    m.ep = importlib.import_module("olayani.medya.edit_proje")
    m.ar = importlib.import_module("olayani.medya.arac")
    m.kp = importlib.import_module("olayani.medya.kapak")
    m.root = kok.root
    return m


@pytest.fixture
def olay(M, tmp_path):
    k = tmp_path / "001_tst_00-01-00_puan5"
    k.mkdir()
    _mp4(k / "kesit.mp4", 3)
    return k


def _proje(M, **ek):
    p = M.ep.varsayilan_proje({"sure": 3.0, "genislik": 320, "yukseklik": 180, "fps": 10.0}, 3.0)
    p["bolumler"] = {"kanca": {"bas": 0.5, "bit": 1.0}, "ana": {"bas": 0.0, "bit": 2.0, "kesilenler": [[0.5, 0.7]]},
                     "son": {"bas": 2.0, "bit": 3.0, "ses_modu": "azalarak", "azalma_sn": 0.5}}
    p["altyazi"]["parcalar"] = [{"bas": 0.1, "bit": 0.9, "metin": "merhaba dunya"}]
    p["yazilar"] = [{"metin": "BASLIK", "bas": 1.0, "bit": 1.8, "x": 540, "y": 300, "boyut": 72, "renk": "#FFFFFF"}]
    p.update(ek)
    return M.ep.dogrula(p)[0]


def test_onizleme_render_540x960(M, olay):
    ilerleme = []
    p = _proje(M)
    p["yorumlar"]["ogeler"] = [{"id": "a", "metin": "oha ne oldu", "nick": "tester", "gecikme": 0.1,
                                "giris": {"tur": "kayarak", "yon": "ust", "mesafe": 45, "sure": 0.25}, "x": 540, "y": 1300}]
    cikti = olay / "edit" / "onizleme.mp4"
    r = M.er.render(olay, p, cikti, ilerleme=lambda a, y: ilerleme.append((a, y)), onizleme=True)
    assert r["durum"] == "tamam", r
    d = r["dogrulama"]
    assert (d["genislik"], d["yukseklik"]) == (540, 960) and d["ses"] == "aac"
    beklenen = M.ep.toplam_sure(p)                                        # 0.5 + 1.8 + 1.0
    assert abs(r["sure_sn"] - beklenen) < 0.5 and abs(d["sure_sn"] - beklenen) < 0.5
    assert cikti.is_file() and r["boyut_bayt"] == cikti.stat().st_size > 1000
    assert "libx264" in r["kodlayici"]
    assert ilerleme[0][0] == "basliyor" and ilerleme[-1] == ("bitti", 100) and all(0 <= y <= 100 for _, y in ilerleme)
    assert not list(olay.rglob("*.gecici*")) and not (olay / "edit" / "_render").exists()
    assert not any("PNG yok" in u for u in r["uyarilar"])
    assert (olay / "kesit.mp4").stat().st_size > 0                          # kaynak bozulmaz


def test_iptal_ve_hata_durumlari(M, olay):
    ev = threading.Event()
    ev.set()
    cikti = olay / "edit" / "o.mp4"
    r = M.er.render(olay, _proje(M), cikti, iptal=ev, onizleme=True)
    assert r["durum"] == "iptal" and not cikti.exists() and not list(olay.rglob("*.gecici*"))
    kotu = _proje(M)
    kotu["kaynak"]["dosya"] = "yok.mp4"
    r = M.er.render(olay, kotu, cikti, onizleme=True)
    assert r["durum"] == "hata" and "yok.mp4" in " ".join(r["hatalar"])
    kotu["kaynak"]["dosya"] = "../x.mp4"
    assert M.er.render(olay, kotu, cikti, onizleme=True)["durum"] == "hata"
    # iptal sonrası kilit serbest: arkasından normal render çalışır
    assert M.er.render(olay, _proje(M), cikti, onizleme=True)["durum"] == "tamam"


def test_nvenc_yoksa_x264_tam_boyut(M, olay, monkeypatch):
    monkeypatch.setattr(M.ar, "_NVENC", False)
    monkeypatch.setattr(M.ar, "nvenc_var_mi", lambda: False)
    p = _proje(M)
    p["bolumler"]["son"].update(bas=0.0, bit=0.0)
    p["bolumler"]["ana"] = {"bas": 0.0, "bit": 1.0, "kesilenler": []}
    p["bolumler"]["kanca"] = {"bas": 0.0, "bit": 0.0}
    p["altyazi"]["parcalar"], p["yazilar"] = [], []
    r = M.er.render(olay, p, olay / "edit" / "tam.mp4")
    assert r["durum"] == "tamam", r
    assert r["kodlayici"] == "libx264" and (r["dogrulama"]["genislik"], r["dogrulama"]["yukseklik"]) == (1080, 1920)


def test_nvenc_patlarsa_x264e_duser(M, olay, monkeypatch):
    cagrilar = []
    gercek = M.ar.ffmpeg_calistir

    def sahte(args, ad, *a, **k):
        cagrilar.append("h264_nvenc" in args)
        if "h264_nvenc" in args:
            raise RuntimeError("nvenc açılamadı")
        return gercek(args, ad, *a, **k)
    monkeypatch.setattr(M.ar, "nvenc_var_mi", lambda: True)
    monkeypatch.setattr(M.ar, "ffmpeg_calistir", sahte)
    p = _proje(M)
    p["bolumler"] = {"kanca": {"bas": 0, "bit": 0}, "ana": {"bas": 0.0, "bit": 1.0, "kesilenler": []}, "son": {"bas": 1.0, "bit": 1.0}}
    p["altyazi"]["parcalar"], p["yazilar"] = [], []
    r = M.er.render(olay, p, olay / "edit" / "tam2.mp4")
    assert r["durum"] == "tamam", r
    assert cagrilar[:2] == [True, False]


# ------------------------------------------------------------------ ass_uret
def test_ass_uret(M, tmp_path):
    p = _proje(M)
    p["altyazi"]["parcalar"] = [{"bas": 0.6, "bit": 1.2, "metin": "bir {iki}\nuc"}]       # kanca 0.5-1.0 + ana 0.0-0.5 / 0.7-2.0
    h = tmp_path / "x" / "a.ass"
    yol = M.er.ass_uret(p, h)
    t = open(yol, encoding="utf-8").read()
    assert t.startswith("[Script Info]") and "PlayResX: 1080" in t and "PlayResY: 1920" in t
    satirlar = [s for s in t.splitlines() if s.startswith("Dialogue")]
    alt = [s for s in satirlar if ",Altyazi," in s]
    assert alt and all("{iki}" not in s and "\\N" in s for s in alt)                           # kaçış: süslü parantez + satır sonu
    assert any(",Yazi," in s and "\\pos(540,300)" in s and "BASLIK" in s for s in satirlar)
    ilk = [s for s in satirlar if ",Yazi," in s][0].split(",")
    assert ilk[1].startswith("0:00:") and ilk[1] != "0:00:00.00"
    p["altyazi"]["stil"]["vurgu"] = "pop"
    assert "\\fscx70" in open(M.er.ass_uret(p, h), encoding="utf-8").read()
    p["altyazi"]["stil"]["vurgu"] = "kelime_kelime"
    assert "\\k" in open(M.er.ass_uret(p, h), encoding="utf-8").read()
    t2 = open(M.er.ass_uret(p, h, k=0.5), encoding="utf-8").read()
    assert "PlayResX: 540" in t2 and "\\pos(270,150)" in t2
    p["altyazi"]["aktif"], p["yazilar"] = False, []
    assert M.er.ass_uret(p, tmp_path / "b.ass") is None
    assert not (tmp_path / "b.ass").exists()


# ------------------------------------------------------------------ kapak
def test_kutu_yerlesim_saf(M):
    kp = M.kp
    assert kp.kutu_yerlesim({"w": 540, "h": 960}) == (True, 1080, 1920)
    assert kp.kutu_yerlesim({"w": 1080, "h": 1910}) == (True, 1080, 1920)                  # ±%1 içinde
    d, w, h = kp.kutu_yerlesim({"w": 1920, "h": 1080})
    assert d is False and w == 1080 and h == 608                                            # yatay: genişliğe oturur
    d, w, h = kp.kutu_yerlesim({"w": 300, "h": 800})
    assert d is False and h == 1920 and w < 1080 and w % 2 == 0 and h % 2 == 0              # çok dar: yüksekliğe oturur
    d, w, h = kp.kutu_yerlesim({"w": 100, "h": 100})
    assert (w, h) == (1080, 1080)                                                           # küçük kutu büyütülüp ortalanır
    with pytest.raises(ValueError):
        kp.kutu_yerlesim({"w": 0, "h": 10})
    assert kp.kutu_yerlesim({"w": 1, "h": 1}, 200, 400)[1:] == (200, 200)


def _boyut(yol):
    from PIL import Image
    with Image.open(yol) as im:
        return im.size


def test_kutudan_kapak(M, olay, tmp_path):
    v = olay / "kesit.mp4"
    # 9:16 kutu -> doldurur
    c = M.kp.kutudan_kapak(v, 1.0, {"x": 100, "y": 0, "w": 100, "h": 178}, cikti=tmp_path / "k1.jpg")
    assert _boyut(c) == (1080, 1920)
    # yatay kutu + her arka plan seçeneği
    for arka in M.kp.ARKA_SECENEKLER:
        c = M.kp.kutudan_kapak(v, 1.0, {"x": 0, "y": 0, "w": 320, "h": 180}, arka=arka, ilgili_sn=2.0, cikti=tmp_path / f"{arka}.jpg")
        assert _boyut(c) == (1080, 1920)
    # varsayılan çıktı yolu: olay klasörü; geçici dosya kalmaz
    c = M.kp.kutudan_kapak(v, 99.0, {"x": 10, "y": 10, "w": 5000, "h": 5000})
    assert c == str(olay / "kapak_kutu.jpg") and _boyut(c) == (1080, 1920)
    assert not list(olay.glob("*.gecici*"))
    with pytest.raises(ValueError):
        M.kp.kutudan_kapak(v, 1.0, {"x": 0, "y": 0, "w": 4, "h": 4})
    with pytest.raises(ValueError):
        M.kp.kutudan_kapak(v, 1.0, {"x": 0, "y": 0, "w": 100, "h": 100}, arka="uydurma")
    # siyah arka planda üst/alt şerit gerçekten siyah
    from PIL import Image
    with Image.open(tmp_path / "siyah.jpg") as im:
        assert sum(im.convert("L").getpixel((540, 20)) for _ in range(1)) < 25
