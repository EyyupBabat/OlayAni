"""Otomatik yükleme (olayani.youtube.otomatik) + hashtag seçimi (etiket). Taklit YouTube, ağsız, LLM'siz; oto edit sahte (render yok)."""
import importlib
import json
import multiprocessing
import time
from datetime import datetime, timedelta

import pytest

from test_youtube import yt      # noqa: F401  (ortak düzenek)


@pytest.fixture
def oto(yt, monkeypatch):       # noqa: F811
    m = importlib.import_module("olayani.youtube.otomatik")
    from olayani import sistem
    from olayani.medya import kapak, oto_edit
    monkeypatch.setattr(sistem, "bellek_bekle", lambda *a, **k: True)
    m.uretilen = []

    def sahte_edit(k, *a, **kw):
        m.uretilen.append(k.name)
        (k / "oto_edit.mp4").write_bytes(b"\x00" * 50_000)
        return {"durum": "tamam", "hatalar": []}
    monkeypatch.setattr(oto_edit, "kuyruk_girisi", sahte_edit)
    m.asil_dikey = m._dikey_render
    monkeypatch.setattr(m, "_dikey_render", lambda k: None)
    monkeypatch.setattr(kapak, "kapak_uret", lambda k: {"kapak": None})
    m.ayar_d = {"oto_yukle": True, "oto_yukle_baslangic": (datetime.now().astimezone() - timedelta(hours=2)).isoformat(), "oto_yukle_gunluk": 5}
    monkeypatch.setattr(yt._ortak, "ayar", lambda: dict(m.ayar_d))
    m.kok = yt.root
    return m


def _olay(oto, no, once_dk, puan=70, yayinci="tstyay", konusma="[0:10] bu arabayla nereye gidiyoruz abi\n"):
    an = datetime.now().astimezone() - timedelta(minutes=once_dk)
    gun = datetime.now().strftime("%Y-%m-%d")
    g = oto.kok / "output" / gun
    k = g / ("%03d_%s_00-00-%02d_puan7" % (no, yayinci, no))
    k.mkdir(parents=True)
    sira = g / "sira.json"
    d = json.loads(sira.read_text()) if sira.exists() else {"olaylar": []}
    d["olaylar"].append({"no": no, "an": an.timestamp(), "yayinci": yayinci})
    sira.write_text(json.dumps(d))
    oid = "%s_%d" % (yayinci, no)
    (k / "meta.json").write_text(json.dumps({"sira_no": no, "olay_id": oid, "yayinci": yayinci, "kick_saati": an.isoformat(timespec="seconds"), "guc_puani": 7.0,
                                             "en_cok_yazilanlar": [{"mesaj": "[emote:1:KEKW] ahahaha", "adet": 9}]}), encoding="utf-8")
    (k / "neden_olay.json").write_text(json.dumps({"puan": puan, "kanca": "Uydurma bir şey yaptı!", "gerekce": "araba", "saniye": 10}), encoding="utf-8")
    (k / "transkript.txt").write_text(konusma, encoding="utf-8")
    (k / "kesit.mp4").write_bytes(b"\x00" * 1000)
    return oid, k


def test_uctan_uca_gizli_yuklenir_ve_tekrarlanmaz(oto, yt):      # noqa: F811
    oid, _ = _olay(oto, 1, 10)
    r = oto.calistir()
    assert [x["durum"] for x in r] == ["yuklendi"], r
    i = yt.kuyruk.liste()[0]
    assert i["durum"] == "tamam" and i["gizlilik"] == "private" and i["otomatik"] is True
    assert i["baslik"].startswith("Bu arabayla nereye gidiyoruz abi") and "Uydurma" not in i["baslik"] + i["aciklama"]      # AI kancası kullanılmaz
    h = [x for x in i["aciklama"].split() if x.startswith("#")]
    assert 10 <= len(h) <= 15 and h[:2] == ["#Tstyay", "#kick"] and "#araba" in h and "#gülmekrizi" in h
    assert "tstyay" in [e.lower() for e in i["etiketler"]]
    assert (oto.kok / "yayinlar" / "atilanlar" / r[0]["ad"] / "video.mp4").is_file()
    yt.kuyruk.temizle_biten()                                     # kuyruk temizlense de aynı olay yeniden gitmez
    assert oto.calistir() == [] and oto.uretilen == [_.name]


def test_elenenler(oto):
    _olay(oto, 1, 10, puan=30)                                    # Videoluk değil
    _olay(oto, 2, 180)                                            # özellik açılmadan önceki olay
    yuksek, _ = _olay(oto, 3, 20, puan=80)
    ayni, _ = _olay(oto, 4, 20.5, puan=60)                        # aynı anın ikinci kesiti
    elle, k = _olay(oto, 5, 40)
    (k / "edit").mkdir()
    (k / "edit" / "proje.json").write_text("{}")
    assert [d["olay"].olay_id for d in oto.adaylar()] == [yuksek]
    kay = oto.kayitlar()
    assert set(kay) == {ayni, elle} and all(x["durum"] == "atlandi" and x["neden"] for x in kay.values())


def test_alinti_uygunsuz_cumleyi_atlar(oto):
    _, k = _olay(oto, 1, 10, konusma="[0:09] oğlum bu kadar mal olma lan\n[0:10] 5 6 5 5 attı\n[0:20] helikopterin kapısı niye açık abi?\n")
    assert oto.alinti_sec(k, 10) == "Helikopterin kapısı niye açık abi?"
    (k / "transkript.txt").write_text("[0:01] evet\n", encoding="utf-8")
    assert oto.alinti_sec(k, 10) == "" and oto.metin_hazirla(k)["kaynak"] == "sablon"


def test_dikey_videoda_ai_kancasi_ve_kufur_yok(oto, monkeypatch):
    from olayani.medya import edit_proje, edit_render, oyun_kadraj
    _, k = _olay(oto, 1, 10)
    gelen = {}
    p = {"yazilar": [{"metin": "Uydurma bir şey yaptı!"}], "altyazi": {"parcalar": [{"bas": 0, "bit": 1, "metin": "siktir git"}]}}
    monkeypatch.setattr(edit_proje, "oto_plandan_proje", lambda _k: p)
    monkeypatch.setattr(oyun_kadraj, "oyun_kadrajla", lambda *a: {})
    monkeypatch.setattr(oyun_kadraj, "kadraj_uygula", lambda pr, _kutu: pr)

    def render(_k, pr, cikti, **kw):
        gelen.update(pr)
        cikti.write_bytes(b"x")
        return {"durum": "tamam", "hatalar": []}
    monkeypatch.setattr(edit_render, "render", render)
    assert oto.asil_dikey(k).name == "oto_yukleme.mp4"
    assert gelen["yazilar"] == [] and gelen["altyazi"]["parcalar"][0]["metin"] == "s*** git"
    assert not (k / "edit" / "proje.json").exists()
    monkeypatch.setattr(edit_render, "render", lambda *a, **kw: {"durum": "hata", "hatalar": ["x"]})
    assert oto.asil_dikey(k) is None                              # olmazsa oto_edit.mp4 yüklenir


def test_kategori_yalniz_canli_olayda_yazilir(kok, monkeypatch):
    from olayani import olaylar, yayin_bilgisi
    monkeypatch.setattr(yayin_bilgisi, "oku", lambda: ({"tstyay": {"canli": True, "kategori": "GTA V"}}, 1))
    c = {"yayinci": "tstyay", "tur": "hiz", "an": time.time()}
    assert olaylar._canli_kategori(c) == "GTA V"
    assert olaylar._canli_kategori(dict(c, tur="gecmis_ses")) == "" == olaylar._canli_kategori(dict(c, an=time.time() - 9999))


def test_kapaliyken_ve_baslangicsiz_hicbir_sey_yapmaz(oto):
    _olay(oto, 1, 10)
    oto.ayar_d["oto_yukle"] = False
    assert oto.adaylar() == [] and oto.calistir() == [] and oto.tetikle() is None
    oto.ayar_d.update(oto_yukle=True, oto_yukle_baslangic=None)   # başlangıç yoksa eski kesitler yüklenmesin
    assert oto.adaylar() == [] and oto.tetikle() is None


def test_gunluk_sinir(oto):
    for n in (1, 2, 3):
        _olay(oto, n, 10 * n)
    oto.ayar_d["oto_yukle_gunluk"] = 2
    assert len(oto.calistir()) == 2 and oto.durum()["bugun"] == 2 and oto.calistir() == []


def test_baglanti_yoksa_bekler_sonra_surer(oto, yt, monkeypatch):      # noqa: F811
    _olay(oto, 1, 10)
    monkeypatch.delenv("OLAYANI_YOUTUBE_TAKLIT")
    bildirim = []
    monkeypatch.setattr(oto.sistem, "bildir", lambda *a, **k: bildirim.append(a))
    assert oto.calistir() == [] and oto.calistir() == [] and oto.uretilen == []
    assert len(bildirim) == 1                                     # aynı engel günde bir kez bildirilir
    monkeypatch.setenv("OLAYANI_YOUTUBE_TAKLIT", "1")
    assert [x["durum"] for x in oto.calistir()] == ["yuklendi"]


def test_yarim_kalan_ayni_isten_surer(oto, yt, monkeypatch):      # noqa: F811
    oid, _ = _olay(oto, 1, 10)
    asil = oto.yukleme.yukle_baslat
    monkeypatch.setattr(oto.yukleme, "yukle_baslat", lambda *a, **k: {"ok": False, "neden": "Başka bir yükleme sürüyor; bitmesini bekle."})
    assert oto.calistir()[0]["durum"] == "bekliyor"
    monkeypatch.setattr(oto.yukleme, "yukle_baslat", asil)
    assert oto.calistir()[0]["durum"] == "yuklendi"
    assert len(oto.uretilen) == 1 and len(yt.kuyruk.liste()) == 1      # yeniden üretilmedi, ikinci iş açılmadı


def test_edit_hatasi_uc_denemede_birakilir(oto, monkeypatch):
    from olayani.medya import oto_edit
    oid, _ = _olay(oto, 1, 10)
    monkeypatch.setattr(oto_edit, "kuyruk_girisi", lambda k: {"durum": "hata", "hatalar": ["bozuk video"]})
    assert [oto.calistir()[0]["durum"] for _ in range(3)] == ["bekliyor", "bekliyor", "hata"]
    assert oto.calistir() == [] and "bozuk video" in oto.kayitlar()[oid]["neden"]


def _tut(yol, hazir, birak):
    from olayani.kilit import Kilit
    k = Kilit(yol)
    assert k.al()
    hazir.set()
    birak.wait(20)
    k.birak()


def test_baska_surec_yuklerken_kesildi_sayilmaz_ve_ikincisi_baslamaz(yt, tmp_path):      # noqa: F811
    v = tmp_path / "v.mp4"
    v.write_bytes(b"\x00" * 100)
    a, b = yt.kuyruk.is_ekle(v, "a"), yt.kuyruk.is_ekle(v, "b")
    c = multiprocessing.get_context("spawn")
    hazir, birak = c.Event(), c.Event()
    p = c.Process(target=_tut, args=(str(yt.yukleme._kilit_yolu()), hazir, birak))
    p.start()
    try:
        assert hazir.wait(20)
        yt.yukleme._isi_guncelle(a["id"], durum="yukleniyor", pid=p.pid)
        assert yt.kuyruk.getir(a["id"])["durum"] == "yukleniyor"
        assert yt.yukleme.yukle_baslat(b["id"])["ok"] is False
        assert yt.yukleme.yukle_durdur(a["id"]) is True and yt.kuyruk.getir(a["id"])["istek"] == "durdur"
    finally:
        birak.set()
        p.join(20)
    assert yt.kuyruk.getir(a["id"])["durum"] == "kesildi"         # süreç ölünce/bırakınca devam edilebilir
    assert yt.yukleme.yukle_baslat(b["id"])["ok"] is True
    yt.yukleme.bekle(b["id"])


def test_kuyruktan_cikarinca_suren_yukleme_durur(yt, tmp_path, monkeypatch):      # noqa: F811
    """Başka süreçten çıkarma: iş dosyadan kalkar, yükleyen süreç bunu ilerleme yazarken görüp durur."""
    monkeypatch.setenv("OLAYANI_YOUTUBE_TAKLIT_BEKLE", "0.3")
    v = tmp_path / "v.mp4"
    v.write_bytes(b"\x00" * 100_000)
    i = yt.kuyruk.is_ekle(v, "a")
    assert yt.yukleme.yukle_baslat(i["id"])["ok"]
    with yt._ortak.KIL:
        yt.kuyruk._yaz({"surum": 1, "isler": []})
    t = time.time()
    yt.yukleme.bekle(i["id"], 10)
    assert not yt.yukleme.calisiyor_mu(i["id"]) and time.time() - t < 2.5
    assert not (yt.root / "data" / "youtube" / "gecmis.jsonl").exists()


# ------------------------------------------------------------------ hashtag
def test_hashtag_kurallari(yt):      # noqa: F811
    e = importlib.import_module("olayani.youtube.etiket")
    h = e.hashtag_sec("Örnek Yayıncı", ["#KICK", "resmi kanal"], ["siktir", "#uzayaracı"], "Grand Theft Auto V", "gta oynuyoruz polis geldi")
    assert h[:3] == ["#ÖrnekYayıncı", "#kick", "#shorts"] and 10 <= len(h) <= 15
    assert "#polis" in h and "#gta5" in h and "#uzayaracı" in h and not {"#KICK", "#resmikanal", "#siktir"} & set(h)
    assert 10 <= len(e.hashtag_sec("", (), (), "", "")) <= 15                                      # veri yokken bile en az 10
    cok = e.hashtag_sec("Ad", ["#e%dk" % n for n in range(30)], (), "", "")
    assert len(cok) == 15 and cok[-2:] == e.HAVUZ[:2]


def test_ai_hashtagi_dayanaksizsa_alinmaz(yt):      # noqa: F811
    e = importlib.import_module("olayani.youtube.etiket")
    assert e.dayanakli(["#helikopter", "#evlilik", "#mizah", "kare24", "chat", "tavuksenaryosu", "tstyayxd", "KEKW"], "tavuk kekw tstyayxd helikopteri bekleyecek herkes", ad="tstyay") == ["#helikopter", "#mizah", "#tavuk"]


def test_chat_emote_kodu_metne_girmez(yt, tmp_path):      # noqa: F811
    k = tmp_path / "2026-01-01" / "001_tstyay_00-00-00_puan5"
    k.mkdir(parents=True)
    (k / "meta.json").write_text(json.dumps({"yayinci": "tstyay", "en_cok_yazilanlar": [{"mesaj": "[emote:37226:KEKW]", "adet": 3}, {"mesaj": "oha", "adet": 2}]}))
    assert yt.oneri.olay_bilgisi(k)["chat"] == "KEKW, oha"


def test_altyazida_kufur_maskelenir():
    from olayani.medya.altyazi import kufurleri_maskele
    r = kufurleri_maskele([{"b": 0, "e": 1, "k": "siktir!"}, {"b": 1, "e": 2, "k": "kaptan"}])
    assert [w["k"] for w in r] == ["s***!", "kaptan"]
