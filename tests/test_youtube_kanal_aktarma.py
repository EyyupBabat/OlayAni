"""YouTube kanal verisi (kanal.py), dışa aktarma (yayin_klasoru), yükleme taklidi, gövde, şablon (ağsız, sahte istemci)."""
import importlib
import json
import re
import shutil
import subprocess
import threading
import time

import pytest

FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


# ------------------------------------------------------------------ sahte API
class _Istek:
    def __init__(self, f):
        self.f = f

    def execute(self):
        return self.f()


class Sahte:
    """googleapiclient benzeri: playlistItems/videos/channels + analytics. cagri sayacı tutar."""
    taklit = False

    def __init__(self, videolar, analytics=None, hata=None, analytics_hata=None):
        self.v = {x["id"]: x for x in videolar}
        self.sayac = {"playlistItems": 0, "videos": 0, "reports": 0}
        self.hata, self.analytics, self.analytics_hata = hata, analytics or {}, analytics_hata
        self.yt = self
        self.sorgular = []

    def _kontrol(self, ad):
        self.sayac[ad] += 1
        if self.hata:
            raise self.hata

    def playlistItems(self):
        s = self

        class P:
            def list(self, **kw):
                return _Istek(lambda: (s._kontrol("playlistItems"), {"items": [{"contentDetails": {"videoId": i}} for i in s.v]})[1])
        return P()

    def videos(self):
        s = self

        class V:
            def list(self, part=None, id="", **kw):
                return _Istek(lambda: (s._kontrol("videos"), {"items": [s.v[i] for i in id.split(",") if i in s.v]})[1])
        return V()

    def analytics_servisi(self):
        s = self

        class R:
            def reports(self):
                return self

            def query(self, **kw):
                def f():
                    s.sayac["reports"] += 1
                    s.sorgular.append(kw)
                    if s.analytics_hata:
                        raise s.analytics_hata
                    return s.analytics["abone" if kw.get("dimensions") == "video" else "trafik" if kw.get("dimensions") == "insightTrafficSourceType"
                                       else "gunluk" if kw.get("dimensions") == "day" else "toplam"]
                return _Istek(f)
        return R()


def _vid(id_, sure, gizlilik="public", tarih="2026-12-01T10:00:00Z", fd=None, baslik=None):
    v = {"id": id_, "snippet": {"title": baslik or "Baslik " + id_, "publishedAt": tarih, "description": "açık", "tags": ["a"]},
         "statistics": {"viewCount": "10", "likeCount": "2", "commentCount": "1"}, "contentDetails": {"duration": sure},
         "status": {"privacyStatus": gizlilik, "uploadStatus": "processed"}}
    if fd:
        v["fileDetails"] = {"videoStreams": [fd]}
    return v


@pytest.fixture
def kn(kok, monkeypatch):
    monkeypatch.setenv("OLAYANI_YOUTUBE_LLM", "0")
    monkeypatch.setenv("OLAYANI_BILDIRIM_YOK", "1")
    monkeypatch.delenv("OLAYANI_YOUTUBE_TAKLIT", raising=False)
    from olayani.youtube import _ortak
    # kanal önbelleği: yükleme listesi hazır olsun (kanal.list ağı gerekmesin)
    k = importlib.import_module("olayani.youtube.kanal")
    _ortak.json_yaz(k._onbellek("kanal.json"), {"t": time.time(), "zaman": "x", "veri": {"yukleme_listesi": "UUx", "ad": "K"}})
    return k


# ------------------------------------------------------------------ 1) short_tespit / süre
def test_short_tespit(kn):
    s = kn.short_tespit
    assert s(45, 1080, 1920) == ("short", True)
    assert s(45) == ("short", True)                         # <=60 sn: kesin
    assert s(60) == ("short", True) and s(61) == ("short", False)
    assert s(120) == ("short", False)                       # fileDetails'siz 2 dk: belki
    assert s(120, 1920, 1080) == ("video", True)            # yatay -> video
    assert s(120, 1080, 1920) == ("short", True)
    assert s(180) == ("short", False) and s(181) == ("video", True)
    assert s(600) == ("video", True) and s(0) == ("video", True) and s(-5) == ("video", True)
    assert s(600, 1080, 1920) == ("video", True)            # 180 sn üstü hiç short olmaz


def test_sure_sn(kn):
    assert kn._sure_sn("PT1H2M3S") == 3723 and kn._sure_sn("PT45S") == 45 and kn._sure_sn("PT2M") == 120
    assert kn._sure_sn("P1DT1H") == 90000
    assert kn._sure_sn(None) == 0 and kn._sure_sn("") == 0 and kn._sure_sn("bozuk") == 0 and kn._sure_sn("PT") == 0


def test_boyut_fd_dondurme(kn):
    assert kn._boyut_fd({"fileDetails": {"videoStreams": [{"widthPixels": 1920, "heightPixels": 1080}]}}) == (1920, 1080)
    assert kn._boyut_fd({"fileDetails": {"videoStreams": [{"widthPixels": 1920, "heightPixels": 1080, "rotation": "clockwise"}]}}) == (1080, 1920)
    assert kn._boyut_fd({}) == (None, None) and kn._boyut_fd({"fileDetails": {"videoStreams": []}}) == (None, None)


# ------------------------------------------------------------------ 2) videolar süzgeçleri
def _liste():
    return [_vid("short_kesin1", "PT45S", "private", "2026-12-05T10:00:00Z", {"widthPixels": 1080, "heightPixels": 1920}),
            _vid("short_belki2", "PT2M", "public", "2026-12-04T10:00:00Z"),
            _vid("uzun_video3", "PT10M", "unlisted", "2026-12-06T10:00:00Z"),
            _vid("saatlik_vid4", "PT1H2M3S", "public", "2026-11-01T10:00:00Z")]


def test_videolar_suzgecler(kn):
    c = Sahte(_liste())
    r = kn.videolar("hepsi", istemci=c)
    assert r["toplam"] == 4 and r["bayat"] is False and r["hata"] is None
    assert [v["id"] for v in r["liste"]] == ["uzun_video3", "short_kesin1", "short_belki2", "saatlik_vid4"]        # yeniden eskiye
    assert {v["id"]: v["gizlilik"] for v in r["liste"]} == {"uzun_video3": "unlisted", "short_kesin1": "private", "short_belki2": "public", "saatlik_vid4": "public"}
    sh = kn.videolar("short", istemci=c)["liste"]
    assert [v["id"] for v in sh] == ["short_kesin1", "short_belki2"]
    assert {v["id"]: v["short_kesin"] for v in sh} == {"short_kesin1": True, "short_belki2": False}
    assert [v["id"] for v in kn.videolar("video", istemci=c)["liste"]] == ["uzun_video3", "saatlik_vid4"]
    assert next(v for v in r["liste"] if v["id"] == "saatlik_vid4")["sure_sn"] == 3723
    assert all(v["url"].startswith("https://www.youtube.com/watch?v=") for v in r["liste"])


# ------------------------------------------------------------------ 3) önbellek
def test_onbellek_ttl_ve_yenile(kn, monkeypatch):
    c = Sahte(_liste())
    kn.videolar(istemci=c)
    assert c.sayac["playlistItems"] == 1
    r = kn.videolar(istemci=c)
    assert c.sayac["playlistItems"] == 1 and r["toplam"] == 4                      # önbellekten
    kn.videolar(yenile=True, istemci=c)
    assert c.sayac["playlistItems"] == 2
    simdi = time.time()
    monkeypatch.setattr(kn.time, "time", lambda: simdi + kn.TTL["videolar"] + 5)
    kn.videolar(istemci=c)
    assert c.sayac["playlistItems"] == 3                                           # TTL doldu


def test_hata_onbellekle_bayat(kn):
    c = Sahte(_liste())
    kn.videolar(istemci=c)
    c.hata = ConnectionError("ağ yok")
    r = kn.videolar(yenile=True, istemci=c)
    assert r["bayat"] is True and r["hata"] == "ConnectionError" and r["toplam"] == 4 and r["son_guncelleme"]


def test_hata_onbellek_yoksa_bos(kn):
    c = Sahte(_liste(), hata=TimeoutError("x"))
    r = kn.videolar(istemci=c)
    assert r == {"liste": [], "toplam": 0, "son_guncelleme": None, "bayat": True, "hata": "TimeoutError"}
    assert kn.oynatma_listeleri.__name__                                              # arayüz çökmesin: hata sarmalayıcıda


# ------------------------------------------------------------------ 4) video_detay
def _an():
    return {"toplam": {"rows": [[100, 5, 2, 30, 12]]},
            "trafik": {"rows": [["SHORTS", 80, 20], ["YENI_BILINMEYEN", 10, 5]]},
            "gunluk": {"rows": [["2026-12-01", 40], ["2026-12-02", 60]]},
            "abone": {"rows": []}}


def test_video_detay_analytics_tamam(kn):
    c = Sahte(_liste(), analytics=_an())
    d = kn.video_detay("short_kesin1", istemci=c)
    assert d["video"]["id"] == "short_kesin1" and d["video"]["tur"] == "short" and d["video"]["aciklama"] == "açık" and d["video"]["etiketler"] == ["a"]
    assert d["analytics"] == {"izlenme": 100, "begeni": 5, "abone_kazanc": 2, "izlenen_dakika": 30, "ort_izlenme_sn": 12} and d["analytics_hata"] is None
    assert d["trafik"][0]["kaynak"] == "Shorts akışı" and d["trafik"][0]["kaynak_ham"] == "SHORTS"
    assert d["trafik"][1]["kaynak"] == "YENI_BILINMEYEN"                            # bilinmeyen değer ham
    assert [g["gun"] for g in d["gunluk"]] == ["2026-12-01", "2026-12-02"] and "gecikmeli" in d["analytics_not"]
    assert all(q["filters"] == "video==short_kesin1" for q in c.sorgular)


def test_video_detay_analytics_hatasi(kn):
    c = Sahte(_liste(), analytics_hata=PermissionError("yetki"))
    d = kn.video_detay("short_kesin1", istemci=c)
    assert d["analytics_hata"] == "PermissionError" and d["analytics"] is None and d["trafik"] == [] and d["gunluk"] == []
    assert d["video"] and d["video"]["baslik"] == "Baslik short_kesin1" and d["hata"] is None


def test_video_detay_gecersiz_ve_yok(kn):
    with pytest.raises(ValueError):
        kn.video_detay("../x")
    with pytest.raises(ValueError):
        kn.video_detay("")
    d = kn.video_detay("yok_boyle_video", istemci=Sahte(_liste()))
    assert d["video"] is None and d["hata"] == "LookupError" and d["bayat"] is True


# ------------------------------------------------------------------ 5) abone kaynakları
def test_abone_kaynaklari(kn):
    an = _an()
    an["abone"] = {"rows": [["short_kesin1", 12, 1, 500], ["uzun_video3", 0, 0, 900], ["yok_video_x1", 4, 0, 30], ["short_belki2", 0, 3, 10]]}
    c = Sahte(_liste(), analytics=an)
    r = kn.abone_kaynaklari(istemci=c)
    ids = [x["video_id"] for x in r["liste"]]
    assert ids == ["short_kesin1", "yok_video_x1", "short_belki2"]                  # sıra korunur; (0,0) elenir; kayıp-only kalır
    assert r["toplam_kazanc"] == 16
    assert r["liste"][0]["baslik"] == "Baslik short_kesin1" and r["liste"][1]["baslik"] == "yok_video_x1"      # bilinmeyen: kimlik
    assert r["liste"][0]["url"].endswith("short_kesin1") and "not" in r and r["hata"] is None
    assert kn.abone_kaynaklari(istemci=c)["liste"] == r["liste"] and c.sayac["reports"] == 1                      # önbellek
    c2 = Sahte(_liste(), analytics_hata=RuntimeError("x"))
    r2 = kn.abone_kaynaklari(gun=30, istemci=c2)
    assert r2["liste"] == [] and r2["toplam_kazanc"] == 0 and r2["bayat"] is True and r2["hata"] == "RuntimeError"


# ------------------------------------------------------------------ 6) yayin_klasoru
@pytest.fixture
def yk(kok):
    return importlib.import_module("olayani.yayin_klasoru")


def _dikey_mp4(yol, boyut="90x160"):
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"testsrc=size={boyut}:rate=10:duration=1", "-c:v", "libx264",
                        "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(yol)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_ad_uret(yk):
    assert yk.ad_uret("Tst Yay", "Çok Komik Şey: Ğüzel İş!", "2026-12-08") == "2026-12-08_tst-yay_cok-komik-sey-guzel-is"
    for ad in (yk.ad_uret("Ç/Ö*Ş", "a<>b|c?", "2026-01-01"), yk.ad_uret(None, None), yk.ad_uret("x" * 80, "y" * 300, "2026-12-08")):
        assert re.fullmatch(r"[A-Za-z0-9_-]+", ad) and len(ad) < 100
    assert yk.ad_uret("", "", "2026-12-08") == "2026-12-08_video_video"
    for r in ("CON", "nul", "com1", "LPT9", "aux", "prn"):
        assert yk.ad_uret("tstyay", r, "2026-12-08").endswith("-v"), r
    assert yk.ad_uret("tstyay", "console", "2026-12-08").endswith("_console")
    assert yk.ad_uret("tstyay", "x", "2026-12-08T10:00:00").startswith("2026-12-08_")


def _hazirla(yk, tmp_path, baslik="Çok komik an", yayinci="Tst Yay", **ek):
    v = tmp_path / "kaynak_video.mp4"
    if not v.exists():
        v.write_bytes(b"\x00" * 5000)
    kp = tmp_path / "kapak_kaynak.jpg"
    kp.write_bytes(b"\xff\xd8" + b"\x00" * 100)
    return yk.hazirla(tmp_path / "olay", v, kp, {"yayinci": yayinci, "baslik": baslik, "aciklama": "Açıklama metni", "hashtagler": ["#shorts", "#kick"],
                                               "etiketler": ["kick", "komik"], "tarih": "2026-12-08", **ek})


def test_hazirla_dosyalar_ve_cakisma(yk, tmp_path):
    a = _hazirla(yk, tmp_path)
    assert a["ad"] == "2026-12-08_tst-yay_cok-komik-an" and a["durum"] == "hazir"
    from pathlib import Path
    k = Path(a["yol"])
    assert {p.name for p in k.iterdir()} == {"video.mp4", "kapak.jpg", "aciklama.md", "meta.json"}
    m = json.loads((k / "meta.json").read_text(encoding="utf-8"))
    assert m["ad"] == a["ad"] and m["kategori"] == "20" and m["dil"] == "tr" and m["video_id"] is None and m["olay_klasoru"].endswith("olay")
    md = (k / "aciklama.md").read_text(encoding="utf-8")
    assert md.startswith("# Çok komik an") and "Açıklama metni" in md and "#shorts #kick" in md and "kick, komik" in md
    assert (tmp_path / "kaynak_video.mp4").is_file()                              # kaynak kopyalanır, taşınmaz
    b, c = _hazirla(yk, tmp_path), _hazirla(yk, tmp_path)
    assert (b["ad"], c["ad"]) == (a["ad"] + "-2", a["ad"] + "-3")
    assert not [p for p in k.parent.iterdir() if p.name.startswith(".")]           # geçici klasör kalmaz
    with pytest.raises(FileNotFoundError):
        yk.hazirla(tmp_path, tmp_path / "yok.mp4", None, {})
    assert _hazirla(yk, tmp_path, baslik="x")["kapak"].endswith("kapak.jpg")


@pytest.mark.skipif(not FF, reason="ffmpeg yok")
def test_hazirla_dikey_algilar(yk, tmp_path):
    _dikey_mp4(tmp_path / "kaynak_video.mp4")
    a = _hazirla(yk, tmp_path)
    m = json.loads(open(a["meta_json"], encoding="utf-8").read())
    assert (m["genislik"], m["yukseklik"], m["dikey"]) == (90, 160, True) and a["dikey"] is True


def test_listele_isaretle_yerel_yol(yk, tmp_path):
    a = _hazirla(yk, tmp_path, baslik="bir")
    time.sleep(1.1)
    b = _hazirla(yk, tmp_path, baslik="iki")
    assert [x["ad"] for x in yk.listele("hazir")] == [b["ad"], a["ad"]]              # yeniden eskiye
    assert yk.listele("atilan") == [] and len(yk.listele()) == 2 and yk.getir("yok_ad") is None
    assert yk.yerel_yol("VIDEO123ab") is None
    r = yk.yuklendi_isaretle(a["ad"], "VIDEO123ab")
    assert r["durum"] == "atilan" and r["video_id"] == "VIDEO123ab" and r["video_url"].endswith("VIDEO123ab")
    from pathlib import Path
    assert not Path(a["yol"]).exists() and Path(r["yol"]).parent.name == "atilanlar"
    md = (Path(r["yol"]) / "aciklama.md").read_text(encoding="utf-8")
    assert "## YouTube" in md and "https://www.youtube.com/watch?v=VIDEO123ab" in md and "gizli" in md
    m = json.loads((Path(r["yol"]) / "meta.json").read_text(encoding="utf-8"))
    assert m["video_id"] == "VIDEO123ab" and m["yukleme_zamani"]
    assert [x["ad"] for x in yk.listele("hazir")] == [b["ad"]] and [x["ad"] for x in yk.listele("atilan")] == [a["ad"]]
    assert yk.yerel_yol("VIDEO123ab") == str(Path(r["yol"]) / "video.mp4")
    assert yk.yuklendi_isaretle(a["ad"], "VIDEO123ab")["video_id"] == "VIDEO123ab"     # ikinci kez: yalnız günceller
    assert yk.yuklendi_isaretle("olmayan_klasor", "x") is None
    with pytest.raises(ValueError):
        yk.yuklendi_isaretle("../kacis", "x")
    (Path(r["yol"]) / "video.mp4").unlink()
    assert yk.yerel_yol("VIDEO123ab") is None                                       # dosya yoksa eşleşme yok
    assert yk.yukleme_kaydi(b["ad"])["baslik"] == "iki"
    with pytest.raises(FileNotFoundError):
        yk.yukleme_kaydi(a["ad"])                                                   # atilan: kuyruğa alınamaz


# ------------------------------------------------------------------ 7) kuyruk / gövde
@pytest.fixture
def yt(kok, monkeypatch):
    monkeypatch.setenv("OLAYANI_YOUTUBE_TAKLIT", "1")
    monkeypatch.setenv("OLAYANI_YOUTUBE_LLM", "0")
    monkeypatch.setenv("OLAYANI_BILDIRIM_YOK", "1")
    monkeypatch.delenv("OLAYANI_YOUTUBE_TAKLIT_BEKLE", raising=False)
    from olayani import sistem
    depo = {}
    monkeypatch.setattr(sistem, "gizli_yaz", lambda a, d: depo.__setitem__(a, d) or "test")
    monkeypatch.setattr(sistem, "gizli_oku", lambda a: depo.get(a))
    monkeypatch.setattr(sistem, "gizli_sil", lambda a: depo.pop(a, None))
    monkeypatch.setattr(sistem, "bildir", lambda *a, **k: True)
    return type("Y", (), {a: importlib.import_module("olayani.youtube." + a) for a in ("kuyruk", "yukleme", "istemci", "sablon", "_ortak")} | {"root": kok.root})()


@pytest.fixture
def video(tmp_path):
    p = tmp_path / "v.mp4"
    p.write_bytes(b"\x00" * 100_000)
    return p


def test_is_ekle_public_private_olur(yt, video):
    for g in ("public", "unlisted", "PUBLIC", None, "x"):
        i = yt.kuyruk.is_ekle(video, "B", gizlilik=g, gizlilik_onay=True)
        assert i["gizlilik"] == "private" and i["gizlilik_onay"] is False
    assert yt.kuyruk.getir(i["id"])["gizlilik"] == "private"
    assert i["bildirim_gonder"] is False


def test_govde_private_ve_sentetik(yt):
    g = yt.istemci.govde_olustur
    s = {"baslik": "T" * 150, "gizlilik": "public", "gizlilik_etkin": "public", "sentetik_icerik": True, "cocuklara_ozel": False}
    b = g(s)
    assert b["status"]["privacyStatus"] == "private" and b["status"]["containsSyntheticMedia"] is True
    assert b["status"]["selfDeclaredMadeForKids"] is False and len(b["snippet"]["title"]) == 100
    assert g({"baslik": "x", "gizlilik": "unlisted"})["status"]["privacyStatus"] == "private"
    assert g({"baslik": "x"})["status"]["containsSyntheticMedia"] is False
    assert g({"baslik": "x", "cocuklara_ozel": True})["status"]["selfDeclaredMadeForKids"] is True
    assert g({"baslik": "x"})["snippet"]["categoryId"] == "20"


def test_notify_subscribers_false(yt, video):
    ist = yt.istemci
    cagri = {}

    class Ekle:
        resumable_uri = None

        def next_chunk(self):
            return None, {"id": "VID_X123456"}

    class V:
        def insert(self, **kw):
            cagri.update(kw)
            return Ekle()

    class YT:
        def videos(self):
            return V()
    c = ist.GercekIstemci.__new__(ist.GercekIstemci)
    c.yt = YT()
    vid = c.yukle({"video": str(video), "baslik": "T", "gizlilik": "public", "gizlilik_etkin": "public"}, lambda b, t: None, threading.Event())
    assert vid == "VID_X123456"
    assert cagri["notifySubscribers"] is False and cagri["part"] == "snippet,status" and cagri["body"]["status"]["privacyStatus"] == "private"


# ------------------------------------------------------------------ 8) yükleme taklidi + dışa aktarma taşıma
def test_yukleme_atilanlara_tasir_ve_liste_durumu(yt, video, tmp_path):
    yk = importlib.import_module("olayani.yayin_klasoru")
    h = _hazirla(yk, tmp_path)
    i = yt.kuyruk.is_ekle(video, "Başlık", yayin_klasoru=h["ad"], oynatma_listesi="PLtaklit123", gizlilik="public")
    assert yt.yukleme.yukle_baslat(i["id"])["ok"]
    yt.yukleme.bekle(i["id"], 30)
    g = yt.kuyruk.getir(i["id"])
    assert g["durum"] == "tamam" and g["taklit"] is True and g["gizlilik"] == "private" and g["oynatma_listesi_durumu"] == "tamam"
    assert g["video_id"] == "taklit_" + i["id"]
    from pathlib import Path
    assert not Path(h["yol"]).exists()
    atilan = yk.getir(h["ad"])
    assert atilan["durum"] == "atilan" and atilan["video_id"] == g["video_id"]
    assert yk.yerel_yol(g["video_id"]).endswith("video.mp4")
    son = json.loads((yt.root / "data" / "youtube" / "gecmis.jsonl").read_text().splitlines()[-1])
    assert son["olay"] == "yuklendi" and son["gizlilik"] == "private"


def test_yukleme_listesiz_ve_klasorsuz(yt, video):
    i = yt.kuyruk.is_ekle(video, "B")
    yt.yukleme.yukle_baslat(i["id"])
    yt.yukleme.bekle(i["id"], 30)
    g = yt.kuyruk.getir(i["id"])
    assert g["durum"] == "tamam" and g.get("oynatma_listesi_durumu") is None


def test_servis_yayin_kuyruga_ekle(yt, tmp_path):
    sy = importlib.import_module("olayani.servis_youtube")
    yk = importlib.import_module("olayani.yayin_klasoru")
    h = _hazirla(yk, tmp_path)
    i = sy.yayin_kuyruga_ekle(h["ad"], gizlilik="public", kategori="24")
    assert i["gizlilik"] == "private" and i["yayin_klasoru"] == h["ad"] and i["kategori"] == "24" and i["durum"] == "taslak"
    assert i["video"].endswith("video.mp4") and i["baslik"] == "Çok komik an" and i["etiketler"] == ["kick", "komik"]
    assert [x["ad"] for x in sy.yayin_listele("hazir")] == [h["ad"]]


# ------------------------------------------------------------------ 9) şablon
def test_varsayilan_aciklama(yt):
    r = yt.sablon.varsayilan_aciklama("tstyay", kanca="Yok artık, buna inanamadım!", yayin_tarihi="2026-12-08")
    a = r["aciklama"]
    assert "Yok artık, buna inanamadım!" in a and "https://kick.com/tstyay" in a and "2026-12-08" in a
    assert "{" not in a and "}" not in a and "\n\n\n" not in a and a == a.strip()
    assert r["sorunlar"] == []
    h = r["hashtagler"]
    assert h[0] == "#Tstyay" and "#kick" in h and "#shorts" in h and 10 <= len(h) <= 15 and len({x.lower() for x in h}) == len(h) and all(x.startswith("#") for x in h)
    assert " ".join(h) in a


def test_hashtag_sinir_ve_tekrar(yt, monkeypatch):
    monkeypatch.setattr(yt._ortak, "ayar", lambda: {"hashtag_ekstra": ["#Shorts", "#a", "#b", "#c", "#d"]})
    h = yt.sablon.hashtagler("tstyay", ["#KICK", "#z"])
    assert 10 <= len(h) <= 15 and h[0] == "#Tstyay" and sum(x.lower() == "#shorts" for x in h) == 1 and sum(x.lower() == "#kick" for x in h) == 1


def test_sablon_ozel_ve_bozuk(yt, monkeypatch):
    monkeypatch.setattr(yt._ortak, "ayar", lambda: {"aciklama_sablonu": "{kanca} / {bilinmeyen} / {yayinci}", "kanal_tanitim": "Tanıtım"})
    r = yt.sablon.varsayilan_aciklama("tstyay", kanca="Merhaba")
    assert r["aciklama"].startswith("Merhaba /  / ")                              # bilinmeyen yer tutucu boş
    monkeypatch.setattr(yt._ortak, "ayar", lambda: {"aciklama_sablonu": "bozuk { sablon"})
    r = yt.sablon.varsayilan_aciklama("tstyay", kanca="Merhaba")
    assert "https://kick.com/tstyay" in r["aciklama"] and "{" not in r["aciklama"]       # bozuk şablon -> varsayılan
    r = yt.sablon.varsayilan_aciklama("", kanca="")
    assert isinstance(r["aciklama"], str) and r["aciklama"]
