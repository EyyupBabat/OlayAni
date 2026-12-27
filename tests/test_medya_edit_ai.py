"""edit_ai (altyazı/kanca/yorum/yazı), bolum_ekle/bolum_sil ve oto edit'in her öğeyi içermesi (ağsız, sahte veri)."""
import importlib
import json
import shutil
import subprocess

import pytest

from yardim import T0
from test_uretim import OLAY_ISO, YAYINCI, _icerikler, _mesaj

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.fixture
def M(kok):
    class _M: pass
    m = _M()
    m.ai = importlib.import_module("olayani.medya.edit_ai")
    m.ep = importlib.import_module("olayani.medya.edit_proje")
    m.root = kok.root
    return m


def _olay(M, chat=True, tr=True, hook=True, video=False):
    k = M.root / "output" / "2026-01-10" / "001_tst_00-01-00_puan5"
    k.mkdir(parents=True)
    (k / "meta.json").write_text(json.dumps({"sira_no": 1, "yayinci": YAYINCI, "kick_saati": OLAY_ISO, "guc_puani": 4.2, "vod_sn": 3600.0}), encoding="utf-8")
    if chat:
        d = M.root / "data" / "chat_logs" / YAYINCI
        d.mkdir(parents=True)
        s = [_mesaj(T0 - 20 + i * 0.3, nick, ic, f"m{i}") for i, (ic, nick) in enumerate(_icerikler())]
        (d / "2026-01-10.jsonl").write_text("\n".join(json.dumps(x) for x in s) + "\n", encoding="utf-8")
    if tr:
        (k / "transkript.txt").write_text("[0:02] ne oldu ya bu ne böyle şimdi\n[0:06] inanamıyorum gerçekten\n", encoding="utf-8")
    if hook:
        (k / "hook.txt").write_text("İnanamadı o an\n", encoding="utf-8")
        (k / "neden_olay.json").write_text(json.dumps({"saniye": 12.0, "gerekce": "Yayıncı şaşırdı. Chat patladı.", "kanca": "İnanamadı o an"}), encoding="utf-8")
    if video:
        r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=20", "-f", "lavfi",
                            "-i", "sine=duration=20", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                            str(k / "kesit.mp4")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    return k


def _p(M, sure=20.0):
    return M.ep.varsayilan_proje({"sure": sure, "genislik": 320, "yukseklik": 180, "fps": 10.0}, sure)


def test_altyazi_transkriptten(M):
    k = _olay(M)
    a = M.ai.altyazi_uret(k, _p(M))
    assert a and a[0]["bas"] == 2.0 and all(0 <= q["bas"] < q["bit"] <= 20 for q in a) and len(a[0]["metin"].split()) <= 4
    t, hata, uy = M.ep.dogrula({**_p(M), "altyazi": {"aktif": True, "parcalar": a, "stil": {}}})
    assert not hata and len(t["altyazi"]["parcalar"]) == len(a)
    with pytest.raises(M.ai.VeriYok):
        M.ai.altyazi_uret(_olay_bos(M), _p(M))


def _olay_bos(M):
    k = M.root / "output" / "bos"
    k.mkdir(parents=True)
    return k


def test_kanca_ve_yazi(M):
    k = _olay(M)
    r = M.ai.kanca_uret(k, _p(M))
    assert r["metin"] == "İnanamadı o an" and r["kaynak"] == "hook.txt" and r["bolum"]["bas"] == pytest.approx(11.6) and r["bolum"]["bit"] == pytest.approx(13.1)
    assert r["yazi"]["metin"] == "İnanamadı o an" and r["yazi"]["bas"] == r["bolum"]["bas"]
    y = M.ai.yazi_oner(k, _p(M))
    assert 1 <= len(y) <= 3 and len({q["metin"].lower() for q in y}) == len(y)
    p = _p(M)
    p["yazilar"] = y
    assert len(M.ep.dogrula(p)[0]["yazilar"]) == len(y)
    with pytest.raises(M.ai.VeriYok):
        M.ai.kanca_uret(_olay_bos(M), _p(M))


def test_kanca_transkriptten(M):
    k = _olay(M, hook=False)
    (k / "neden_olay.json").write_text(json.dumps({"saniye": 6.5}), encoding="utf-8")
    r = M.ai.kanca_uret(k, _p(M))
    assert r["kaynak"] == "transkript" and r["metin"]


def test_yorum_sec_kurallar_ve_cesitlilik(M):
    k = _olay(M)
    p = _p(M)
    a, b = M.ai.yorum_sec(k, p, 8), M.ai.yorum_sec(k, p, 8)
    assert len(a) == 8 and len(b) == 8
    tum = " ".join(o["metin"].lower() for o in a + b)
    assert "amk" not in tum and "0532" not in tum and "@" not in tum and "gizli.kisi" not in tum
    assert [o["metin"] for o in a] != [o["metin"] for o in b] or [o["nick"] for o in a] != [o["nick"] for o in b]        # her seferinde farklı
    assert all(o["w"] > 2 and o["h"] > 2 and o["gecikme"] >= 0.3 for o in a)
    assert all(a[i]["gecikme"] < a[i + 1]["gecikme"] for i in range(7))
    ys = [o["y"] for o in a]
    assert ys == sorted(ys) and ys[-1] <= 1700                                                  # dikey yığın, tuval içinde
    p["yorumlar"]["ogeler"] = a
    t, hata, _ = M.ep.dogrula(p)
    assert not hata and len(t["yorumlar"]["ogeler"]) == 8
    with pytest.raises(M.ai.VeriYok):
        M.ai.yorum_sec(_olay_bos(M), p)                  # meta yok -> anlaşılır hata


def test_yorum_sec_chat_yok(M):
    k = _olay(M, chat=False)
    with pytest.raises(M.ai.VeriYok, match="chat"):
        M.ai.yorum_sec(k, _p(M))


def test_bolum_ekle_sil(M):
    p = _p(M)
    M.ep.bolum_sil(p, "kanca")
    assert not M.ep.bolum_var_mi(p, "kanca")
    M.ep.bolum_ekle(p, "kanca", bas=5.0)
    assert p["bolumler"]["kanca"] == {"bas": 5.0, "bit": 6.5}
    M.ep.bolum_sil(p, "son")
    M.ep.bolum_sil(p, "ana")
    assert M.ep.toplam_sure(p) == pytest.approx(1.5)
    with pytest.raises(ValueError):
        M.ep.bolum_sil(p, "kanca")                      # hiç süre kalmaz
    assert p["bolumler"]["kanca"]["bit"] - p["bolumler"]["kanca"]["bas"] == pytest.approx(1.5)      # değişmedi
    M.ep.bolum_ekle(p, "ana")
    assert (p["bolumler"]["ana"]["bas"], p["bolumler"]["ana"]["bit"]) == (0.0, 20.0)
    M.ep.bolum_ekle(p, "son")                           # ana akış sonu kaynak sonunda: ana kısaltılır
    assert p["bolumler"]["son"]["bit"] - p["bolumler"]["son"]["bas"] == pytest.approx(6.0) and p["bolumler"]["ana"]["bit"] == pytest.approx(14.0)
    assert M.ep.dogrula(p)[1] == []
    with pytest.raises(ValueError):
        M.ep.bolum_ekle(p, "kanca", bas=19.99)          # çok kısa


@pytest.mark.skipif(not FF, reason="ffmpeg yok")
def test_oto_plan_her_seyi_icerir(M):
    k = _olay(M, video=True)
    p = M.ep.oto_plandan_proje(k)
    assert p["altyazi"]["aktif"] and p["altyazi"]["parcalar"]
    assert M.ep.bolum_var_mi(p, "kanca") and M.ep.bolum_var_mi(p, "son") and p["bolumler"]["son"]["ses_modu"] == "azalarak"
    assert p["yazilar"] and p["yazilar"][0]["metin"] == "İnanamadı o an"
    assert len(p["yorumlar"]["ogeler"]) >= 7 and p["yorumlar"]["aktif"]
    assert M.ep.dogrula(p)[1] == []
    # her öğe ayrı kapatılıp geri açılabilir
    p["altyazi"]["aktif"] = False
    p["yorumlar"]["aktif"] = False
    t = M.ep.dogrula(p)[0]
    assert t["altyazi"]["parcalar"] and t["yorumlar"]["ogeler"] and not t["altyazi"]["aktif"]


def test_kanca_ve_yazi_kufur_kisisel_elenir(M):
    k = _olay(M)
    (k / "hook.txt").write_text("amk bu ne ya\n", encoding="utf-8")
    (k / "neden_olay.json").write_text(json.dumps({"saniye": 12.0, "kanca": "beni ara 0532 123 45 67", "gerekce": "Yayıncı şaşırdı."}), encoding="utf-8")
    r = M.ai.kanca_uret(k, _p(M))
    assert r["kaynak"] == "transkript" and "amk" not in r["metin"].lower() and "0532" not in r["metin"] and r["bolum"]       # temiz kaynağa düştü
    (k / "transkript.txt").write_text("[0:05] amk ne oluyor\n", encoding="utf-8")
    r = M.ai.kanca_uret(k, _p(M))
    assert r["yazi"] is None and r["bolum"]                      # temiz kaynak yok: yazı yok, bölüm döner
    assert all("amk" not in q["metin"].lower() for q in M.ai.yazi_oner(k, _p(M)))


def test_yazi_oner_chat_etiketi_temiz_gruptan(M):
    k = _olay(M, hook=False, tr=False)
    d = M.root / "data" / "chat_logs" / YAYINCI / "2026-01-10.jsonl"
    # en kalabalık grup küfürlü, ikincisi @etiketli: etikete girmemeli
    s = [_mesaj(T0 - 10 + i * 0.1, f"k{i}aa", "amk bu ne", f"x{i}") for i in range(40)] + \
        [_mesaj(T0 - 5 + i * 0.1, f"e{i}bb", "@yayinci selam", f"y{i}") for i in range(30)]
    d.write_text("\n".join(json.dumps(x) for x in s) + "\n", encoding="utf-8")
    try:
        y = M.ai.yazi_oner(k, _p(M))
    except M.ai.VeriYok:
        y = []
    assert all("amk" not in q["metin"].lower() and "@" not in q["metin"] for q in y)


def test_yerlesim_ata_oyun_kutusu_dilim_oranina_uyar(M):
    p = M.ep.varsayilan_proje({"sure": 20.0, "genislik": 1920, "yukseklik": 1080, "fps": 30.0}, 20.0)
    M.ep.yerlesim_ata(p, True, True, False, kamera_kutusu={"x": 1500.0, "y": 50.0, "w": 360.0, "h": 200.0})
    p["kirpma"]["ust_alt"]["oyun"] = {"x": 300.0, "y": 0.0, "w": 918.0, "h": 1080.0}
    M.ep.yerlesim_ata(p, True, True, True)
    o = p["kirpma"]["ust_alt"]["oyun"]
    oyun = [x for x in M.ep.dilim_pikselleri(p) if x[0] == "oyun"][0]
    assert abs(o["w"] / o["h"] - 1080 / (oyun[2] - oyun[1])) < 0.01
    assert M.ep.dogrula(p)[0]["kirpma"]["ust_alt"]["oyun"] == pytest.approx(o, rel=0.02, abs=2)      # dogrula zaten aynı sonucu verir: önizleme = render
