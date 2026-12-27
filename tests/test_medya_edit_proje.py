"""olayani.medya.edit_proje + oto_edit.plan_kur (ağsız; yalnız küçük sentetik ffmpeg kaynakları)."""
import importlib
import json
import random
import shutil
import subprocess

import pytest

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
ffmpeg_var = pytest.mark.skipif(not FF, reason="ffmpeg yok")


@pytest.fixture
def ep(kok):
    return importlib.import_module("olayani.medya.edit_proje")


def _mp4(yol, sn, boyut="160x90"):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=10:duration={sn}",
                        "-f", "lavfi", "-i", f"sine=frequency=440:duration={sn}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(yol)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def _proje(ep, **kaynak):
    p = ep.varsayilan_proje({"sure": 40.0, **kaynak}, 40.0)
    p["bolumler"] = {"kanca": {"bas": 10.0, "bit": 11.5}, "ana": {"bas": 0.0, "bit": 30.0, "kesilenler": [[5.0, 8.0]]},
                     "son": {"bas": 30.0, "bit": 34.0, "ses_modu": "azalarak", "azalma_sn": 2.0}}
    return p


# ------------------------------------------------------------------ dogrula
def test_varsayilan_gecerli(ep):
    t, h, u = ep.dogrula(ep.varsayilan_proje())
    assert h == [] and u == []


def test_dogrula_kirpma_sinirlari_ve_uyari(ep):
    p = _proje(ep)
    p["kirpma"]["kareler"] = [{"t": 99, "cx": 2, "cy": -1, "olcek": 10}, {"t": 1, "cx": "x", "cy": 0.5, "olcek": 0.2}]
    p["bolumler"]["ana"]["bit"] = 500
    p["ses"]["seviye_db"] = 99
    t, h, u = ep.dogrula(p)
    assert h == []
    k = t["kirpma"]["kareler"]
    assert [q["t"] for q in k] == [1.0, 40.0]                                   # t sıralı, süreye kırpılmış
    assert k[1]["cx"] == 1.0 and k[1]["cy"] == 0.0 and k[1]["olcek"] == 6.0 and k[0]["olcek"] == 1.0 and k[0]["cx"] == 0.5
    assert t["bolumler"]["ana"]["bit"] == 40.0 and t["ses"]["seviye_db"] == 20.0
    assert any("kirpma.olcek" in x for x in u) and any("ana.bit" in x for x in u)
    assert p["kirpma"]["kareler"][0]["olcek"] == 10                              # girdi değişmedi


def test_dogrula_kesilenler_birlesir_ve_kirpilir(ep):
    p = _proje(ep)
    p["bolumler"]["ana"]["kesilenler"] = [[5, 8], [7.5, 10], [-5, 1], [29, 99], [3, 3.01], "bozuk", [1]]
    t, h, u = ep.dogrula(p)
    assert t["bolumler"]["ana"]["kesilenler"] == [[0.0, 1.0], [5.0, 10.0], [29.0, 30.0]]
    assert sum("geçersiz öge" in x for x in u) == 2


def test_dogrula_hatalar(ep):
    t, h, u = ep.dogrula("bozuk")
    assert h and t["surum"] == ep.SURUM
    p = _proje(ep)
    p["kaynak"]["dosya"] = "../gizli.mp4"
    assert any("kaynak.dosya" in x for x in ep.dogrula(p)[1])
    p = _proje(ep)
    p["bolumler"]["kanca"] = {"bas": 0, "bit": 0}
    p["bolumler"]["ana"] = {"bas": 5, "bit": 5, "kesilenler": []}
    assert any("hiç süre" in x for x in ep.dogrula(p)[1])
    p = _proje(ep)
    p["kapak"] = {"mod": "dosya"}
    assert any("kapak" in x for x in ep.dogrula(p)[1])
    p = _proje(ep)
    p["bolumler"]["son"]["bas"], p["bolumler"]["son"]["bit"] = 30, 20
    t, h, _ = ep.dogrula(p)
    assert t["bolumler"]["son"]["bit"] >= 20                                      # çökmez; hata ya da düzeltme


def test_dogrula_bilinmeyeni_korur_ve_yeni_surum(ep):
    p = _proje(ep)
    p.update(surum=ep.SURUM + 4, gelecek_alani={"a": [1, 2]})
    p["altyazi"]["yeni_ozellik"] = 7
    p["bolumler"]["ana"]["ek"] = "x"
    p["yorumlar"]["ileri"] = True
    p["cikti"]["kodek"] = "hevc"
    t, h, u = ep.dogrula(p)
    assert h == [] and t["surum"] == ep.SURUM + 4 and t["gelecek_alani"] == {"a": [1, 2]}
    assert t["altyazi"]["yeni_ozellik"] == 7 and t["bolumler"]["ana"]["ek"] == "x" and t["yorumlar"]["ileri"] is True and t["cikti"]["kodek"] == "hevc"
    assert any("yeni" in x and str(ep.SURUM + 4) in x for x in u)
    assert ep.dogrula(ep.dogrula(p)[0])[0] == t                                    # idempotent


def test_dogrula_renk_vurgu_ust_alt(ep):
    p = _proje(ep)
    p["altyazi"]["stil"].update(renk="kirmizi", vurgu="havai", boyut=9999)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 0, "y": 0, "w": -1, "h": 10}})
    t, h, u = ep.dogrula(p)
    st = t["altyazi"]["stil"]
    assert st["renk"] == "#FFFFFF" and st["vurgu"] == "yok" and st["boyut"] == 300
    assert t["kirpma"]["mod"] == "tek" and t["kirpma"]["ust_alt"] is None
    p["kirpma"]["ust_alt"] = {"kamera": {"x": 10, "y": 20, "w": 300, "h": 200}}
    assert ep.dogrula(p)[0]["kirpma"]["mod"] == "ust_alt"


def test_dogrula_yorum_png_yol_tuzagi(ep):
    p = _proje(ep)
    p["yorumlar"]["ogeler"] = [{"id": "a", "png": "../../etc/passwd"}, {"png": "yorumlar/01.png", "metin": "x" * 900}]
    o = ep.dogrula(p)[0]["yorumlar"]["ogeler"]
    assert o[0]["png"] is None and o[1]["png"] == "yorumlar/01.png" and len(o[1]["metin"]) == 500 and o[1]["id"] == "y2"
    assert all("_itme" not in x for x in o)


# ------------------------------------------------------------------ yaz / oku
def test_yaz_oku_atomik(ep, tmp_path):
    k = tmp_path / "olay"
    assert ep.oku(k) is None
    p = _proje(ep)
    yol = ep.yaz(k, p)
    assert yol.endswith("edit/proje.json") or yol.endswith("edit\\proje.json")
    assert not list((k / "edit").glob("*.gecici"))
    assert ep.oku(k) == ep.dogrula(p)[0]
    (k / "edit" / "proje.json").write_text("{bozuk", encoding="utf-8")
    assert ep.oku(k) is None


def test_hatali_proje_yazilmaz(ep, tmp_path):
    k = tmp_path / "olay"
    ep.yaz(k, _proje(ep))
    once = (k / "edit" / "proje.json").read_text(encoding="utf-8")
    kotu = _proje(ep)
    kotu["kaynak"]["dosya"] = "a/b.mp4"
    with pytest.raises(ValueError):
        ep.yaz(k, kotu)
    assert (k / "edit" / "proje.json").read_text(encoding="utf-8") == once
    k2 = tmp_path / "yeni"
    with pytest.raises(ValueError):
        ep.yaz(k2, "x")
    assert not (k2 / "edit").exists()


# ------------------------------------------------------------------ farklar / esit_mi
def test_farklar_esit_mi(ep):
    a = _proje(ep)
    b = ep.kopya(a)
    assert ep.farklar(a, b) == [] and ep.esit_mi(a, b)
    b["bolumler"]["ana"]["bit"] = 25.0
    b["yazilar"].append({"metin": "x"})
    b["kirpma"]["kareler"][0]["cx"] = 0.1
    f = ep.farklar(a, b)
    assert set(f) == {"bolumler.ana.bit", "yazilar", "kirpma.kareler[0].cx"}
    assert not ep.esit_mi(a, b)
    b["yeni"] = 1
    assert "yeni" in ep.farklar(a, b)
    b2 = ep.kopya(a)
    b2["bolumler"]["ana"]["kesilenler"] = []
    assert ep.farklar(a, b2) == ["bolumler.ana.kesilenler"]                       # uzunluk farkı: liste yolu
    b["bolumler"]["ana"]["bit"] = 1
    assert a["bolumler"]["ana"]["bit"] == 30.0                                    # kopya derin


# ------------------------------------------------------------------ zaman haritası
def test_zaman_haritasi_tutarli(ep):
    p = ep.dogrula(_proje(ep))[0]
    h = ep.zaman_haritasi(p)
    assert [x[4] for x in h] == ["kanca", "ana", "ana", "son"]
    assert h[0][:4] == (0.0, 1.5, 10.0, 11.5) and h[1][:4] == (1.5, 6.5, 0.0, 5.0) and h[2][:4] == (6.5, 28.5, 8.0, 30.0)
    assert ep.toplam_sure(p) == pytest.approx(32.5) and ep.son_bas_cikti(p) == pytest.approx(28.5)
    assert all(h[i][1] == h[i + 1][0] for i in range(len(h) - 1))                  # boşluksuz
    assert ep.ana_parcalar(p) == [(0.0, 5.0), (8.0, 30.0)]


def test_cikti_kaynak_gidis_donus(ep):
    p = ep.dogrula(_proje(ep))[0]
    h = ep.zaman_haritasi(p)
    for ob, oe, kb, ke, ad in h:
        ort = (ob + oe) / 2
        ks = ep.ciktidan_kaynaga(h, ort)
        assert ks == pytest.approx(kb + (ort - ob))
        assert any(a - 0.02 <= ort <= b + 0.02 for a, b in ep.kaynaktan_ciktilar(h, ks - 0.1, ks + 0.1))
    assert ep.ciktidan_kaynaga(h, 0.5) == pytest.approx(10.5) and ep.ciktidan_kaynaga(h, 99) is None
    assert ep.kaynaktan_ciktilar(h, 4.0, 9.0) == [(5.5, 6.5), (6.5, 7.5)]          # kesilen 5-8 atlanır
    assert len(ep.kaynaktan_ciktilar(h, 10.0, 11.0)) == 2                          # hem kanca hem ana
    assert ep.kaynaktan_ciktilar(h, 35.0, 39.0) == []


def test_kirpma_kutusu_ara_deger(ep):
    p = ep.dogrula(_proje(ep))[0]
    p["kirpma"]["kareler"] = [{"t": 0.0, "cx": 0.25, "cy": 0.5, "olcek": 1.0}, {"t": 10.0, "cx": 0.75, "cy": 0.5, "olcek": 2.0}]
    W, H = 1920, 1080
    assert ep.kirpma_kutusu(p, 0.0, W, H) == (176, 0, 606, 1080)
    assert ep.kirpma_kutusu(p, -3.0, W, H) == ep.kirpma_kutusu(p, 0.0, W, H)
    assert ep.kirpma_kutusu(p, 5.0, W, H) == (756, 180, 404, 720)                   # cx .5, ölçek 1.5
    x, y, w, h = ep.kirpma_kutusu(p, 10.0, W, H)
    assert (w, h) == (302, 540) and x == 1288
    assert ep.kirpma_kutusu(p, 99.0, W, H) == (x, y, w, h)
    p["kirpma"]["kareler"] = [{"t": 0.0, "cx": 0.0, "cy": 1.0, "olcek": 1.0}]
    x, y, w, h = ep.kirpma_kutusu(p, 3.0, W, H)
    assert x == 0 and y + h <= H and all(v % 2 == 0 for v in (x, y, w, h))           # kare içine kıstırılır
    xk, yk, wk, hk = ep.kirpma_kutusu(p, 3.0, 400, 1000)                               # zaten dikey kaynak: genişliğe sığar
    assert wk <= 400 and xk + wk <= 400 and yk + hk <= 1000


# ------------------------------------------------------------------ oto_plandan_proje
@ffmpeg_var
def test_oto_plan_genis_ofset(ep, tmp_path):
    k = tmp_path / "001_x_00-10-00_puan8"
    k.mkdir()
    _mp4(k / "kesit.mp4", 3)
    _mp4(k / "kesit_genis.mp4", 40)
    (k / "kesit_durumu.json").write_text(json.dumps({"pencere": {"kesit": {"once_sn": 1.5}, "genis": {"once_sn": 36.5}}}), encoding="utf-8")
    (k / "neden_olay.json").write_text(json.dumps({"saniye": 1.0}), encoding="utf-8")
    p = ep.oto_plandan_proje(k)
    assert p["kaynak"]["dosya"] == "kesit_genis.mp4" and p["kaynak"]["sure"] == pytest.approx(40, abs=0.5)
    assert p["bolumler"]["kanca"]["bas"] == pytest.approx(35.6, abs=0.01)           # 1.0 + ofset 35 - 0.4
    assert p["bolumler"]["ana"]["bit"] <= p["kaynak"]["sure"] and p["bolumler"]["son"]["bas"] == p["bolumler"]["ana"]["bit"]
    assert ep.dogrula(p)[1] == []
    ep.yaz(k, p)
    assert ep.oku(k)["kaynak"]["dosya"] == "kesit_genis.mp4"


@ffmpeg_var
def test_oto_plan_genissiz_ve_kaynak_yok(ep, tmp_path):
    k = tmp_path / "002"
    k.mkdir()
    with pytest.raises(FileNotFoundError):
        ep.oto_plandan_proje(k)
    _mp4(k / "kesit.mp4", 8)
    p = ep.oto_plandan_proje(k)
    assert p["kaynak"]["dosya"] == "kesit.mp4" and ep.dogrula(p)[1] == []
    assert 0.0 <= p["bolumler"]["kanca"]["bas"] <= 8.0 and ep.toplam_sure(p) > 0


@ffmpeg_var
def test_oto_plan_oto_edit_json_ofsetli(ep, tmp_path):
    k = tmp_path / "003"
    k.mkdir()
    _mp4(k / "kesit.mp4", 3)
    _mp4(k / "kesit_genis.mp4", 40)
    (k / "kesit_durumu.json").write_text(json.dumps({"pencere": {"kesit": {"once_sn": 1.0}, "genis": {"once_sn": 11.0}}}), encoding="utf-8")   # ofset 10
    oe = {"durum": "tamam", "kanca": {"bas": 1.0, "bit": 2.5}, "tutulan_parcalar": [[0.0, 20.0]],
          "bolumler": [{}, {"kaynak_pencere": [0.0, 20.0]}, {"cikti_bas": 20.0, "cikti_bit": 24.0, "kesit_bas": 20.0, "ses_mod": "azalarak"}],
          "kesimler": [{"kaynak_bas": 5.0, "kaynak_bit": 7.0}], "altyazi": {"gruplar": []}, "zoom": [], "yorumlar": [], "yerlesim": {"tur": "dikey"},
          "ayar": {"yorum": {"azalma_sn": 1.5}}}
    (k / "oto_edit.json").write_text(json.dumps(oe), encoding="utf-8")
    p = ep.oto_plandan_proje(k)
    b = p["bolumler"]
    assert b["kanca"] == {"bas": 11.0, "bit": 12.5}
    assert b["ana"]["bas"] == 10.0 and b["ana"]["bit"] == 30.0 and b["ana"]["kesilenler"] == [[15.0, 17.0]]
    assert b["son"]["bas"] == 30.0 and b["son"]["bit"] == 34.0 and b["son"]["azalma_sn"] == 1.5
    assert ep.dogrula(p)[1] == []


# ------------------------------------------------------------------ oto_edit.plan_kur
def _plan_a(**yorum):
    oe = importlib.import_module("olayani.medya.oto_edit")
    a = oe.ayar_birlestir()
    a["bosluk"]["aktif"] = False
    a["zoom"]["aktif"] = False
    a["yorum"].update(yorum)
    return oe, a


def _pk(oe, a, D, tepki, olay, n, genis=None, tohum=3):
    return oe.plan_kur(D, 1 / 30, tepki, olay, None, [], 0.1, [], a, random.Random(tohum), n, genis)


def test_plan_kuyruk_tepkiyi_tekrarlamaz(kok):
    oe, a = _plan_a()
    T = {"baslangic_sn": 8.0, "bitis_sn": 9.5, "tepe_sn": 8.3}
    p = _pk(oe, a, 30.0, T, 8.5, 6)
    assert p["kuyruk"]["kesit_bas"] == p["ana"]["pencere"][1]                    # kuyruk ana akışın bittiği yerden
    assert p["kuyruk"]["kesit_bas"] >= T["bitis_sn"] and p["kuyruk"]["kaynak"] == "kesit"
    assert p["kuyruk"]["bas"] + p["kuyruk"]["sure"] <= 30.0 + 0.06
    assert p["toplam"] == pytest.approx(p["kanca"]["sure"] + p["ana"]["sure"] + p["kuyruk"]["sure"], abs=0.01)


def test_plan_genis_ile_devam(kok):
    oe, a = _plan_a()
    T = {"baslangic_sn": 8.0, "bitis_sn": 9.5, "tepe_sn": 8.3}
    p = _pk(oe, a, 30.0, T, 8.5, 6, genis={"ofset": 10.0, "sure": 70.0})
    assert p["ana"]["pencere"] == [0.0, 30.0] and p["kuyruk"]["kaynak"] == "genis"
    assert p["kuyruk"]["kesit_bas"] == 30.0 and p["kuyruk"]["bas"] == 40.0          # genis zamanı = kesit + ofset
    assert not p["kuyruk"]["sikistirildi"] and p["kuyruk"]["yorum_sayisi"] == 6


def test_plan_kaynak_yetmezse_sikistirir(kok):
    oe, a = _plan_a()
    T = {"baslangic_sn": 2.0, "bitis_sn": 3.0, "tepe_sn": 2.4}
    p = _pk(oe, a, 6.0, T, 2.5, 8)
    k = p["kuyruk"]
    assert k["sikistirildi"] and k["yorum_sayisi"] <= 8 and k["sure"] <= 6.0 - k["kesit_bas"] + 0.01
    assert k["kesit_bas"] >= 3.0 - 1e-6                                              # tepkiyi kesmez
    p2 = _pk(oe, a, 3.5, T, 2.5, 8)                                                  # neredeyse hiç yer yok -> yorum yok
    assert p2["kuyruk"]["yorum_sayisi"] == 0 and p2["kuyruk"]["sure"] == 0.0


def test_plan_son_mod(kok):
    T = {"baslangic_sn": 8.0, "bitis_sn": 9.5, "tepe_sn": 8.3}
    oe, a = _plan_a(son_mod="azalarak", azalma_sn=2.0)
    k = _pk(oe, a, 30.0, T, 8.5, 6)["kuyruk"]
    assert k["ses_mod"] == "azalarak" and k["azalma_sn"] == 2.0 and k["sure"] >= 2.6
    k0 = _pk(oe, a, 30.0, T, 8.5, 0)["kuyruk"]
    assert k0["sure"] == 0.0 and k0["azalma_sn"] == 0.0                              # kuyruk yoksa azalma yok
    oe, a = _plan_a(son_mod="normal")
    kn = _pk(oe, a, 30.0, T, 8.5, 6)["kuyruk"]
    assert kn["ses_mod"] == "normal" and kn["azalma_sn"] == 0.0
    oe, a = _plan_a(son_mod="azalarak", azalma_sn=9.0, ilk_sn=[0.1, 0.1], aralik_sn=[0.2, 0.2], son_ek_sn=0.1)
    ka = _pk(oe, a, 40.0, T, 8.5, 2)["kuyruk"]
    assert ka["sure"] >= 9.6 - 1e-6 and ka["azalma_sn"] <= ka["sure"]                  # azalma süresi kuyruğa sığar
