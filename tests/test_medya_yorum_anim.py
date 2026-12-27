"""olayani.medya.yorum_anim: ffmpeg ifadesi == Python konumu, yığın itmesi, şablon CRUD, sablondan_ogeler (ağsız, hızlı)."""
import importlib

import pytest


@pytest.fixture
def ya(kok, monkeypatch, tmp_path):
    monkeypatch.setenv("OLAYANI_YORUM_SABLON_KLASORU", str(tmp_path / "sablonlar"))
    return importlib.import_module("olayani.medya.yorum_anim")


def _oge(giris, cikis=None, **kw):
    d = {"id": "a", "w": 600, "h": 100, "x": 540, "y": 900, "giris": giris, "cikis": cikis or {"tur": "yok"}, "gecikme": 0.5}
    d.update(kw)
    return d


def _girisler(ya):
    out = [{"tur": t, "sure": 0.5} for t in ya.GIRIS_TURLERI if t not in ("ekran_disindan", "kayarak")]
    for yn in ya.YONLER:
        out += [{"tur": "ekran_disindan", "yon": yn, "sure": 0.4}, {"tur": "kayarak", "yon": yn, "sure": 0.5}]
    return out


def test_ifade_konumla_ayni_tum_giris_cikis_yon(ya):
    cikislar = [{"tur": "yok"}] + [{"tur": "solarak", "sure": 0.3}, {"tur": "ansizin"}] + \
               [{"tur": "kayarak", "yon": yn, "sure": 0.4} for yn in ya.YONLER]
    sayac = 0
    for g in _girisler(ya):
        for c in cikislar:
            o = _oge(g, c, kalis=1.0)
            f = ya.ffmpeg_ifadeleri(o, ornekle=False)
            for t in (0.0, 0.55, 0.8, 1.2, 1.9, 2.4, 3.5):
                x, y, al, ol, _ = ya.konum(o, t)
                assert abs(ya.ifade_degerlendir(f["x"], t) - x) < 1e-3, (g, c, t, "x")
                assert abs(ya.ifade_degerlendir(f["y"], t) - y) < 1e-3, (g, c, t, "y")
                a = ya.ifade_degerlendir(f["alpha"], t)
                assert abs(min(1.0, max(0.0, a)) - al) < 1e-3, (g, c, t, "alpha")
                ov = f["olcek_deger"] if f["olcek"] is None else ya.ifade_degerlendir(f["olcek"], t)
                assert abs(ov - ol) < 1e-3, (g, c, t, "olcek")
                sayac += 1
    assert sayac > 1000


def test_ifade_t0_ve_olcek_kaymasi(ya):
    o = _oge({"tur": "kayarak", "yon": "sol", "sure": 0.5})
    f = ya.ffmpeg_ifadeleri(o, T="T", t0=10.0, k=0.5, ornekle=False)
    x, y, *_ = ya.konum(o, 1.0)
    assert abs(ya.ifade_degerlendir(f["x"], 11.0, T="T") - x * 0.5) < 1e-3
    assert abs(ya.ifade_degerlendir(f["y"], 11.0, T="T") - y * 0.5) < 1e-3
    assert f["aralik"][0] == pytest.approx(10.5)


def test_ornekleme_yontemi_yaklasik(ya):
    o = _oge({"tur": "ziplama", "sure": 0.8})
    f = ya.ffmpeg_ifadeleri(o, ornekle=True)
    assert f["yontem"] == "ornek"
    for t in (0.6, 0.9, 1.1, 1.3):
        assert abs(ya.ifade_degerlendir(f["y"], t) - ya.konum(o, t)[1]) < 3.0


def test_yigin_itmesi(ya):
    ogeler = [{"id": f"y{i}", "x": 540, "y": 1500, "h": 100, "w": 800, "gecikme": i * 1.0, "giris": {"tur": "yigin", "sure": 0.3}} for i in range(3)]
    h = ya.hazirla(ogeler)
    assert len(h[0]["_itme"]) == 2 and len(h[1]["_itme"]) == 1 and h[2]["_itme"] == []
    assert all(p[1] < 0 for p in h[0]["_itme"])
    assert "_itme" not in ogeler[0]                                   # girdi değişmez
    y_once = ya.konum(h[0], 0.9)[1]
    y_sonra = ya.konum(h[0], 3.0)[1]
    assert y_sonra < y_once - 150                                     # iki yeni yorum yukarı itti
    assert ya.konum(h[2], 3.0)[1] == pytest.approx(1500, abs=1)       # sonuncu yerinde
    ids = [i for i, _ in ya.konum_listesi(ogeler, 3.0)]
    assert ids == ["y0", "y1", "y2"]


def test_normallestir_bozuk_girdi(ya):
    n = ya.normallestir({"giris": {"tur": "uydurma"}, "cikis": {"tur": "x"}, "w": "a", "olcek": -3})
    assert n["giris"]["tur"] == "belirme" and n["cikis"]["tur"] == "yok" and n["olcek"] >= 0.05 and n["w"] == 800
    assert ya.bitis_sn(n) is None
    assert ya.bitis_sn({"gecikme": 1, "giris": {"tur": "ansizin"}, "cikis": {"tur": "solarak", "sure": 0.5}, "kalis": 2}) == pytest.approx(3.5)


def test_gomulu_sablonlar_degismez(ya, tmp_path):
    kl = tmp_path / "sablonlar"
    ids = {d["id"] for d in ya.listele() if d["gomulu"]}
    assert ids == {"belir_kaybol", "her_yonden", "yigin", "sarsintili", "isinlanma"}
    with pytest.raises(ValueError):
        ya.sil("yigin")
    with pytest.raises(ValueError):
        ya.kaydet({"id": "yigin", "slotlar": [{"x": .5, "y": .5}]})
    with pytest.raises(ValueError):
        ya.kaydet({"ad": "Yigin", "slotlar": [{"x": .5, "y": .5}]})     # ada göre aynı kimliğe düşer
    (kl).mkdir(parents=True, exist_ok=True)
    (kl / "yigin.json").write_text('{"ad":"sahte","slotlar":[{"x":0.1,"y":0.1}]}', encoding="utf-8")
    assert ya.yukle("yigin")["ad"] == "Yığın"                            # dosya gömülüyü ezemez
    assert sum(d["id"] == "yigin" for d in ya.listele()) == 1
    y = ya.yukle("yigin")
    y["slotlar"].clear()
    assert len(ya.yukle("yigin")["slotlar"]) == 8                       # kopya döner


def test_sablon_crud(ya, tmp_path):
    with pytest.raises(ValueError):
        ya.sablon_dogrula({"slotlar": []})
    with pytest.raises(ValueError):
        ya.sablon_dogrula({"slotlar": [{}] * 65})
    sid = ya.kaydet({"ad": "Şık Deneme", "slotlar": [{"x": 0.3, "y": 0.4, "giris": {"tur": "zzz"}, "bas": 5}]})
    assert sid == "sik_deneme"
    s = ya.yukle(sid)
    assert s["slotlar"][0]["giris"]["tur"] == "belirme" and s["slotlar"][0]["bas"] == 1.0 and not s["gomulu"]
    assert not list((tmp_path / "sablonlar").glob("*.gecici"))
    c = ya.cogalt(sid)
    c2 = ya.cogalt(sid)
    assert len({sid, c, c2}) == 3
    assert {d["id"] for d in ya.listele() if not d["gomulu"]} == {sid, c, c2}
    assert ya.sil(c) is True and ya.sil(c) is False
    g = ya.cogalt("her_yonden", "Benim")
    assert [(a["x"], a["y"], a["giris"]) for a in ya.yukle(g)["slotlar"]] == [(a["x"], a["y"], a["giris"]) for a in ya.HAZIR["her_yonden"]["slotlar"]]
    assert not ya.yukle(g)["gomulu"]
    with pytest.raises(KeyError):
        ya.yukle("yok_boyle")
    (tmp_path / "sablonlar" / "bozuk.json").write_text("{", encoding="utf-8")
    assert "bozuk" not in {d["id"] for d in ya.listele()}                # bozuk dosya listeyi bozmaz


def test_sablondan_ogeler(ya):
    s = ya.yukle("belir_kaybol")
    metinler = [f"yorum {i}" for i in range(12)]
    o = ya.sablondan_ogeler(s, metinler, bolum_sure=8.0)
    assert len(o) == 12 and [x["id"] for x in o][:2] == ["y1", "y2"]
    assert all(0.3 <= x["gecikme"] <= 8.0 for x in o)
    assert o[0]["x"] == pytest.approx(0.30 * 1080) and o[0]["y"] == pytest.approx(0.38 * 1920)
    assert o[0]["gecikme"] == pytest.approx(0.3)
    o2 = ya.sablondan_ogeler("yigin", [{"metin": "a", "png": "x.png", "w": 400, "h": 60}], boyutlar=[(10, 20)])
    assert o2[0]["png"] == "x.png" and (o2[0]["w"], o2[0]["h"]) == (10, 20) and o2[0]["giris"]["tur"] == "yigin"
    assert ya.sablondan_ogeler(s, []) == []
