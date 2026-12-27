"""olayani.medya.onizleme_plani: canlı Short önizleme planı == edit_render hesabı (zaman, kırpma, yerleşim, yorum, ses). Ağsız, sentetik video."""
import importlib
import math
import re
import shutil
import subprocess
import time

import pytest

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _mp4(yol, sn, boyut="320x180"):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=10:duration={sn}",
                        "-f", "lavfi", "-i", f"sine=frequency=440:duration={sn}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", str(yol)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.fixture
def M(kok):
    class _M: pass
    m = _M()
    for ad in ("onizleme_plani", "edit_render", "edit_proje", "yorum_anim", "oto_edit"):
        setattr(m, ad, importlib.import_module("olayani.medya." + ad))
    return m


def _proje(M, W=1920, H=1080, sure=20.0):
    p = M.edit_proje.varsayilan_proje({"sure": sure, "genislik": W, "yukseklik": H, "fps": 30.0}, sure)
    p["bolumler"] = {"kanca": {"bas": 8.0, "bit": 9.5}, "ana": {"bas": 2.0, "bit": 14.0, "kesilenler": [[5.0, 6.0]]},
                     "son": {"bas": 14.0, "bit": 20.0, "ses_modu": "azalarak", "azalma_sn": 2.0}}
    return M.edit_proje.dogrula(p)[0]


def _ev(ifade, t, w=None, h=None):
    s = ifade.replace("PI", repr(math.pi))
    if w is not None:        # overlay ifadesindeki w/h = ölçeklenmiş yorum boyutu
        s = re.sub(r"(?<![A-Za-z_0-9.])w(?![A-Za-z_0-9(])", repr(w), re.sub(r"(?<![A-Za-z_0-9.])h(?![A-Za-z_0-9(])", repr(h), s))
    return M_ya.ifade_degerlendir(s, t)


@pytest.fixture(autouse=True)
def _ya(M):
    global M_ya
    M_ya = M.yorum_anim


def _filtre(M, p, W=1920, H=1080):
    from olayani.medya.yuz_kamera import kutu_coz
    harita = M.edit_proje.zaman_haritasi(p)
    ek = {"kamera": kutu_coz(p["kirpma"]["ust_alt"]["kamera"], W, H)} if M.edit_proje.kamera_aktif(p) else {}
    return M.edit_render.filtre_kur(p, harita, W, H, "30", True, 1080, 1920, True, [], None, ek)


def test_zaman_haritasi_ve_ters(M):
    p = _proje(M)
    pl = M.onizleme_plani.hazirla(p)
    h = M.edit_proje.zaman_haritasi(p)
    assert abs(pl.sure - M.edit_proje.toplam_sure(p)) < 1e-6
    for t in (0.0, 0.7, 1.6, 4.0, 4.9, 6.5, 11.0, pl.sure - 0.1):
        k = pl.kare(t)
        assert abs(k["kaynak_sn"] - M.edit_proje.ciktidan_kaynaga(h, t)) < 1e-3, t
    assert pl.kare(0.2)["bolum"] == "kanca" and pl.kare(pl.sure - 0.1)["bolum"] == "son"
    c = pl.cikti_sn(4.0)                             # ana akış tercih edilir (kanca 8-9,5 ile çakışmaz burada)
    assert abs(pl.kare(c)["kaynak_sn"] - 4.0) < 1e-3
    c = pl.cikti_sn(8.5)                             # kanca ile ana çakışır -> ana tercih
    assert pl.kare(c)["bolum"] == "ana" and abs(pl.kare(c)["kaynak_sn"] - 8.5) < 1e-3
    assert pl.kare(pl.cikti_sn(8.5, ana_tercih=False))["bolum"] == "kanca"
    assert abs(pl.cikti_sn(5.5) - pl.cikti_sn(6.0)) < 1e-3        # kesilmiş an -> sonraki tutulan
    assert pl.cikti_sn(25.0) is None


def test_tek_kutu_anahtar_kare_ve_zoom_ffmpeg_ifadesiyle(M):
    p = _proje(M)
    p["kirpma"]["kareler"] = [{"t": 2.0, "cx": 0.3, "cy": 0.5, "olcek": 1.0}, {"t": 12.0, "cx": 0.7, "cy": 0.4, "olcek": 1.8}]
    p["zoomlar"] = [{"bas": 9.0, "bit": 12.0, "oran": 0.2, "rampa": 0.5}]
    p = M.edit_proje.dogrula(p)[0]
    pl = M.onizleme_plani.hazirla(p)
    W, H = 1920, 1080
    zl = [(z["bas"], z["bit"], z["oran"], z["rampa"]) for z in p["zoomlar"]]
    for kt in (2.0, 3.3, 7.0, 9.4, 10.5, 11.9, 13.0):
        t = pl.cikti_sn(kt)
        L = pl.kare(t)["katmanlar"][0]
        assert L["ad"] == "tek" and L["hedef_kutu"] == (0.0, 0.0, 1.0, 1.0)
        T = "t"
        OL = f"max(1,({M.edit_render._lin(p['kirpma']['kareler'], 'olcek', T)})*{M.oto_edit.zoom_ifade(zl, T)})"
        CX, CY = (M.edit_render._lin(p["kirpma"]["kareler"], a, T) for a in ("cx", "cy"))
        ol = _ev(OL, kt)
        H0 = min(H, W * 16 / 9)
        bw, bh = (int(H0 * 9 / 16) // 2 * 2) / ol, (int(H0) // 2 * 2) / ol
        bx = min(max(_ev(CX, kt) * W - bw / 2, 0), W - bw)
        by = min(max(_ev(CY, kt) * H - bh / 2, 0), H - bh)
        x, y, w, h = L["kaynak_kutu"]
        assert (abs(x * W - bx) < 0.5 and abs(y * H - by) < 0.5 and abs(w * W - bw) < 0.5 and abs(h * H - bh) < 0.5), (kt, L, bx, by, bw, bh)
        assert abs(L["yakinlastirma"] - ol) < 1e-3
    # sabit kutu: edit_proje.kirpma_kutusu ile (çift piksele yuvarlama payı)
    p2 = _proje(M)
    x, y, w, h = M.onizleme_plani.hazirla(p2).kare(1.0)["katmanlar"][0]["kaynak_kutu"]
    kx, ky, kw, kh = M.edit_proje.kirpma_kutusu(p2, 8.5, W, H)
    assert abs(x * W - kx) <= 2 and abs(y * H - ky) <= 2 and abs(w * W - kw) <= 2 and abs(h * H - kh) <= 2


def test_kamera_duzeni_filtre_ile_tutarli_ve_ust_oran(M):
    p = _proje(M)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 1500.0, "y": 700.0, "w": 360.0, "h": 280.0}, "ust_oran": 0.4})
    p = M.edit_proje.dogrula(p)[0]
    fc = _filtre(M, p)
    pl = M.onizleme_plani.hazirla(p)
    ust = round(0.4 * 1920)
    K = {k["ad"]: k for k in pl.kare(3.0)["katmanlar"]}
    assert set(K) == {"arka", "kamera", "oyun"}
    assert "vstack=inputs=2" in fc and abs(K["oyun"]["hedef_kutu"][1] * 1920 - ust) < 1
    assert abs((K["oyun"]["hedef_kutu"][1] + K["oyun"]["hedef_kutu"][3]) * 1920 - 1920) < 1          # oyun alt kenara kadar dolu: siyah bant yok
    m = re.search(r"crop=360:280:1500:700,scale=(\d+):(\d+)", fc)
    assert m and abs(K["kamera"]["hedef_kutu"][2] * 1080 - int(m[1])) < 1 and abs(K["kamera"]["hedef_kutu"][3] * 1920 - int(m[2])) < 1
    m = re.search(r"overlay=(\d+):(\d+),setsar=1\[V0d0\]", fc)
    assert m and abs(K["kamera"]["hedef_kutu"][0] * 1080 - int(m[1])) < 1 and abs(K["kamera"]["hedef_kutu"][1] * 1920 - int(m[2])) < 1
    m = re.search(r"\[V0s1\]crop=(\d+):(\d+):(\d+):\d+", fc)
    gw, gh, gx = (int(m[i]) for i in (1, 2, 3))
    x, y, w, h = K["oyun"]["kaynak_kutu"]
    assert abs(x * 1920 - gx) < 1 and abs(w * 1920 - gw) < 1 and abs(h * 1080 - gh) < 1
    # varsayılan ust_oran eski sabitlerle birebir
    p0 = _proje(M)
    p0["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 1500.0, "y": 700.0, "w": 360.0, "h": 280.0}})
    p0 = M.edit_proje.dogrula(p0)[0]
    y0 = M.edit_proje.yerlesim(p0)
    assert (y0["oyun_ust"], y0["kamera_ust"], y0["kamera_maks_boy"]) == (650, 100, 520)
    # kamera kapalı -> tek kutu, filtrede overlay düzeni yok
    p0["kirpma"]["ust_alt"]["acik"] = False
    p0 = M.edit_proje.dogrula(p0)[0]
    assert p0["kirpma"]["ust_alt"]["acik"] is False
    assert [k["ad"] for k in M.onizleme_plani.hazirla(p0).kare(3.0)["katmanlar"]] == ["tek"]
    assert "overlay=0:650" not in _filtre(M, p0)


def test_dogrula_eski_proje_kamera_alanlari(M):
    p = _proje(M)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 10, "y": 10, "w": 300, "h": 200}})        # eski şema
    t, hata, _ = M.edit_proje.dogrula(p)
    assert not hata and t["kirpma"]["ust_alt"]["acik"] is True and abs(t["kirpma"]["ust_alt"]["ust_oran"] - 650 / 1920) < 1e-9
    p["kirpma"]["ust_alt"]["ust_oran"] = 9
    assert M.edit_proje.dogrula(p)[0]["kirpma"]["ust_alt"]["ust_oran"] == 0.5
    p["kirpma"]["ust_alt"] = {"kamera": {"x": 10, "y": 10, "w": -1, "h": 5}}
    t, _h, uy = M.edit_proje.dogrula(p)
    assert t["kirpma"]["mod"] == "tek" and uy


def test_yorum_altyazi_yazi_ses(M):
    p = _proje(M)
    p["altyazi"].update(aktif=True, parcalar=[{"bas": 3.0, "bit": 4.0, "metin": "bir iki uc dort"}])
    p["altyazi"]["stil"]["vurgu"] = "kelime_kelime"
    p["yazilar"] = [{"metin": "BASLIK", "bas": 10.0, "bit": 11.0, "x": 540, "y": 300, "boyut": 72, "renk": "#FFFFFF"}]
    p["yorumlar"]["ogeler"] = [{"id": "a", "metin": "", "png": None, "w": 600, "h": 100, "x": 540, "y": 1300, "gecikme": 0.5,
                                "giris": {"tur": "kayarak", "yon": "sol", "mesafe": 300, "sure": 0.5}, "cikis": {"tur": "yok"}},
                               {"id": "b", "metin": "", "png": None, "w": 500, "h": 90, "x": 540, "y": 1100, "gecikme": 1.0,
                                "giris": {"tur": "sarsintili", "sure": 0.6}, "cikis": {"tur": "yok"}}]
    p = M.edit_proje.dogrula(p)[0]
    pl = M.onizleme_plani.hazirla(p)
    t0 = M.edit_proje.son_bas_cikti(p)
    # altyazı: kaynak 3-4 sn çıktıda nerede
    ta = pl.cikti_sn(3.01)
    k = pl.kare(ta + 0.3)
    assert k["altyazi"] and k["altyazi"][0]["metin"] == "bir iki uc dort" and 1 <= k["altyazi"][0]["gorunen_kelime"] <= 4
    assert pl.kare(ta + 0.05)["altyazi"][0]["gorunen_kelime"] == 1 and pl.kare(ta + 0.9)["altyazi"][0]["gorunen_kelime"] == 4
    assert not pl.kare(ta + 1.2)["altyazi"]
    assert pl.kare(pl.cikti_sn(10.5))["yazilar"][0]["metin"] == "BASLIK" and not pl.kare(pl.cikti_sn(12.0))["yazilar"]
    # yorumlar: konum == yorum_anim.konum ve ffmpeg overlay ifadesi
    oge = M.yorum_anim.hazirla(p["yorumlar"]["ogeler"])
    for t in (t0 + 0.2, t0 + 0.7, t0 + 1.4, t0 + 3.0):
        y = {c["id"]: c for c in pl.kare(t)["yorumlar"]}
        for o in oge:
            e = M.yorum_anim.ffmpeg_ifadeleri(o, t0=t0)
            bas, son = e["aralik"]
            if t < bas:
                assert o["id"] not in y
                continue
            x, yy, al, ol, ac = M.yorum_anim.konum(o, t - t0)
            if al <= 0:
                continue
            c = y[o["id"]]
            assert abs(c["x"] - x) < 1e-6 and abs(c["y"] - yy) < 1e-6 and abs(c["opaklik"] - al) < 1e-6
            assert abs(_ev(e["overlay_x"], t, o["w"] * ol, o["h"] * ol) - (x - o["w"] * ol / 2)) < 1.5, (t, _ev(e["overlay_x"], t, o["w"] * ol, o["h"] * ol), x, o["w"], ol)
            assert abs(_ev(e["overlay_y"], t, o["w"] * ol, o["h"] * ol) - (yy - o["h"] * ol / 2)) < 1.5
    # ses: son bölümde azalma, filtre ile aynı
    fc = _filtre(M, p)
    T = pl.sure
    m = re.search(r"afade=t=out:st=([\d.]+):d=([\d.]+):curve=tri", fc)
    st, d = float(m[1]), float(m[2])
    assert pl.kare(0.5)["ses_kazanc"] == pytest.approx(1.0) and pl.kare(T)["ses_kazanc"] == pytest.approx(0.0, abs=1e-6)
    assert pl.kare(st + d / 2)["ses_kazanc"] == pytest.approx(0.5, abs=1e-3) and abs(st + d - T) < 1e-2
    p["bolumler"]["son"]["ses_modu"] = "normal"
    assert M.onizleme_plani.hazirla(M.edit_proje.dogrula(p)[0]).kare(T - 0.01)["ses_kazanc"] == pytest.approx(0.2, abs=0.2)


def test_performans_1000_kare(M):
    p = _proje(M)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 1500.0, "y": 700.0, "w": 360.0, "h": 280.0}})
    p["altyazi"]["parcalar"] = [{"bas": i * 0.5, "bit": i * 0.5 + 0.4, "metin": f"kelime {i} bir iki"} for i in range(40)]
    p["zoomlar"] = [{"bas": 3.0, "bit": 6.0, "oran": 0.1, "rampa": 0.4}]
    p["yorumlar"]["ogeler"] = [{"id": f"y{i}", "metin": "", "png": None, "w": 600, "h": 100, "x": 540, "y": 1000 + i * 40, "gecikme": i * 0.3,
                                "giris": {"tur": "sarsintili", "sure": 0.6}, "cikis": {"tur": "yok"}} for i in range(8)]
    pl = M.onizleme_plani.hazirla(M.edit_proje.dogrula(p)[0])
    t0 = time.perf_counter()
    for i in range(1000):
        pl.kare(i * pl.sure / 1000)
    gecen = time.perf_counter() - t0
    assert gecen < 1.0, gecen


@pytest.mark.skipif(not FF, reason="ffmpeg yok")
def test_kamera_duzeni_gercek_render(M, tmp_path):
    k = tmp_path / "001_tst_00-01-00_puan5"
    k.mkdir()
    _mp4(k / "kesit.mp4", 3, "640x360")
    p = M.edit_proje.varsayilan_proje({"sure": 3.0, "genislik": 640, "yukseklik": 360, "fps": 10.0}, 3.0)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 400.0, "y": 200.0, "w": 200.0, "h": 140.0}, "ust_oran": 0.3})
    p = M.edit_proje.dogrula(p)[0]
    r = M.edit_render.render(k, p, k / "edit" / "o.mp4", onizleme=True)
    assert r["durum"] == "tamam", r
    assert (r["dogrulama"]["genislik"], r["dogrulama"]["yukseklik"]) == (540, 960)
    assert abs(M.onizleme_plani.hazirla(p).sure - r["sure_sn"]) < 0.8


def test_oyun_kutusu_sozlesmesi(M):
    W, H = 1920, 1080
    p = _proje(M)
    p["kirpma"].update(mod="ust_alt", ust_alt={"kamera": {"x": 1500.0, "y": 700.0, "w": 360.0, "h": 280.0}})
    t, _h, _u = M.edit_proje.dogrula(p)
    assert "oyun" not in t["kirpma"]["ust_alt"] and M.edit_proje.oyun_kutusu(t, W, H) is None      # yoksa otomatik
    # oran kilitli degil -> merkezden duzeltilir + uyari
    p["kirpma"]["ust_alt"]["oyun"] = {"x": 100.0, "y": 100.0, "w": 900.0, "h": 600.0}
    t, hata, uy = M.edit_proje.dogrula(p)
    o = t["kirpma"]["ust_alt"]["oyun"]
    assert not hata and any("oyun" in u for u in uy) and abs(o["w"] / o["h"] - 1080 / 1270) < 0.01
    assert abs((o["x"] + o["w"] / 2) - 550) < 1 and abs((o["y"] + o["h"] / 2) - 400) < 1
    # gecerli kutu (piksel) -> filtre + plan ayni; zoom oyun katmanina uygulanir
    p["kirpma"]["ust_alt"]["oyun"] = {"x": 400.0, "y": 10.0, "w": 900.0, "h": 1058.0}
    p["zoomlar"] = [{"bas": 3.0, "bit": 7.0, "oran": 0.3, "rampa": 0.5}]
    t = M.edit_proje.dogrula(p)[0]
    fc = _filtre(M, t)
    assert "crop=900:1058:400:10,scale=" in fc
    pl = M.onizleme_plani.hazirla(t)
    O = {k["ad"]: k for k in pl.kare(pl.cikti_sn(2.0))["katmanlar"]}["oyun"]
    assert tuple(round(v, 4) for v in O["kaynak_kutu"]) == (round(400 / W, 4), round(10 / H, 4), round(900 / W, 4), round(1058 / H, 4))
    O = {k["ad"]: k for k in pl.kare(pl.cikti_sn(5.0))["katmanlar"]}["oyun"]
    zx = O["yakinlastirma"]
    assert zx > 1.2 and abs(O["kaynak_kutu"][2] * W - 900 / zx) < 0.5 and abs(O["kaynak_kutu"][0] * W - (400 + 450 - 450 / zx)) < 0.5
    # oran (<=1) verilmis
    p["kirpma"]["ust_alt"]["oyun"] = {"x": 400 / W, "y": 10 / H, "w": 900 / W, "h": 1058 / H}
    t = M.edit_proje.dogrula(p)[0]
    assert "crop=900:1058:400:10," in _filtre(M, t)
