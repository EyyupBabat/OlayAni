"""10 Aralık denetim düzeltmeleri (servis tarafı): kaçan olay yeniden alma, tepe çapası, takılı durum, gecmis çift kayıt,
chat boşluğu kırpma, hayalet klasör, eski yol/geçici temizliği, log döndürme, önizleme dinleyici/engel. Ağsız, geçici kökte."""
import importlib
import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest

from test_kesit_motoru import ks, mt   # noqa: F401  (fixture'lar)


# ---- 2) kuyruğa girmemiş (geç üretilmiş) olay: 30 dk kuralı yerine 24 saat; eski olay alınmaz
def test_gec_uretilen_olay_kuyruga_girer_eski_girmez(mt):
    mo = mt.Motor()
    gec = mt.olay(saniye_once=3 * 3600)           # olay 3 saat önce, klasörü şimdi üretilmiş
    eski = mt.olay(saniye_once=40 * 3600)
    mo.son_tarama = 0
    mo.akis_konum = 0
    mo.tara()
    assert mo.is_bul(gec["klasor"]) is not None
    assert mo.is_bul(eski["klasor"]) is None


def test_durumu_olan_klasor_yeniden_alinmaz(mt):
    mo = mt.Motor()
    b = mt.olay(saniye_once=3 * 3600)
    (Path(b["klasor"]) / "kesit_durumu.json").write_text(json.dumps({"durum": "basarisiz"}))
    mo.son_tarama = 0
    mo.tara()
    assert mo.is_bul(b["klasor"]) is None          # sonsuz deneme yok


# ---- 2) olay yayından önce başlamış ama tepe yayın içinde: tek kez tepeye çapalanır
def test_olay_oncesi_tepeye_capalanir_bir_kez(mt, monkeypatch):
    kn = mt.ks.kaynak
    n = []
    monkeypatch.setattr(mt.Motor, "kaynaktan_al", lambda self, *a: (n.append(1), (_ for _ in ()).throw(kn.OlayOncesi("x")))[1])
    mo = mt.Motor()
    b = mt.olay(saniye_once=600)
    b["tepe"] = b["an"] + 290
    j = mo.ekle(b)
    an0 = j["an"]
    mo.calistir(j)
    assert j in mo.isler and j["an"] == an0 + 290 and j["an_kaydirildi"] and j["an_ilk"] == an0
    mo.calistir(j)                                  # çapadan sonra yine yayın öncesiyse kesin başarısız
    assert len(n) == 2 and j not in mo.isler


# ---- 11) gecmis.jsonl: klip kaydı sonrası iş kaydı ayrı yazılır, çift kayıt olmaz
def test_gecmis_klipli_is_cift_kayit_yazmaz(mt, monkeypatch):
    mo = mt.Motor()
    j = mo.ekle(mt.olay(), tur="klip")

    def klip_isi(self, j, sonuc):
        ek = {"zaman": time.time(), "olay": f"{j['id']}/izleyici_01.mp4", "tur": "klip", "ok": True, "bayt": 123}
        self.gecmis.append(ek)
        mt.ks.ortak.jsonl_ekle(mt.ks.ortak.GECMIS, ek)
        sonuc["bayt"] = 123
        sonuc["ok"] = True
    monkeypatch.setattr(mt.Motor, "klip_isi", klip_isi)
    mo.calistir(j)
    satirlar = [json.loads(s) for s in mt.ks.ortak.GECMIS.read_text().splitlines()]
    assert len(satirlar) == 2 and sorted(s["olay"] == j["id"] for s in satirlar) == [False, True]
    ek = next(s for s in satirlar if s["olay"].endswith("izleyici_01.mp4"))
    assert ek["bayt"] == 123


def test_gecmis_yuklerken_cift_kayit_ayiklanir(mt):
    z = time.time() - 5
    for b in (33, 99):
        mt.ks.ortak.jsonl_ekle(mt.ks.ortak.GECMIS, {"zaman": z, "olay": "g/1/klip/izleyici_02.mp4", "tur": "klip", "ok": True, "bayt": b})
    mo = mt.Motor()
    assert len(mo.gecmis) == 1 and mo.gecmis[0]["bayt"] == 33


# ---- 10) takılı durumlar açılışta toparlanır
def test_takili_durum_toparlanir(mt):
    mo = mt.Motor()
    yeni = mt.olay(saniye_once=3600)
    eski = mt.olay(saniye_once=5 * 86400)
    hazir = mt.olay(saniye_once=5 * 86400)
    for b, d in ((yeni, "iniyor"), (eski, "iniyor"), (hazir, "kuyrukta")):
        (Path(b["klasor"]) / "kesit_durumu.json").write_text(json.dumps({"durum": d}))
    (Path(hazir["klasor"]) / "kesit.mp4").write_bytes(b"x")
    mo.takili_durumlari_toparla()
    assert mo.is_bul(yeni["klasor"]) is not None                                    # yakın: yeniden kuyruğa
    assert json.loads((Path(eski["klasor"]) / "kesit_durumu.json").read_text())["durum"] == "basarisiz"
    assert json.loads((Path(hazir["klasor"]) / "kesit_durumu.json").read_text())["durum"] == "hazir"


# ---- 4) chat boşluğu: yalnız kopmayla kesişen kısım
def test_bosluk_kopma_disi_sessizlik_kayit_olmaz(kok):
    b = importlib.import_module("olayani.bosluk")
    iz = b.Izleyici(esik_sn=30, kopmalar_fn=lambda: [{"bas": 1000.0, "bit": 1100.0, "neden": "tunel_kopma"}])
    r = iz.mesaj("yayinci_a", 500.0, 5000.0)          # 4500 sn sessizlik, kopma yalnız 100 sn
    assert r and r["baslangic"] == 1000.0 and r["bitis"] == 1100.0 and r["sure_sn"] == 100.0
    assert iz.mesaj("yayinci_b", 1050.0, 1070.0) is None  # eşik altı
    assert iz.mesaj("x", 1090.0, 1125.0) is None     # kopmayla kesişen kısım 10 sn < eşik


# ---- 10/12) hayalet klasör, eski yollar, geçici klasör, puan adı
def test_atomik_yaz_silinmis_olay_klasorunu_dirilmez(kok):
    dr = importlib.import_module("olayani.durum")
    gun = kok.root / "output" / "2026-12-09"
    yeni = gun / "001_yayinci_a_19-29-05_puan36"
    yeni.mkdir(parents=True)
    (yeni / "meta.json").write_text("{}")
    dr.atomik_yaz(gun / "001_yayinci_a_19-29-05_puan4" / "kesit_durumu.json", {"a": 1})     # eski ad -> yeni klasöre
    assert json.loads((yeni / "kesit_durumu.json").read_text()) == {"a": 1}
    assert not (gun / "001_yayinci_a_19-29-05_puan4").exists()
    with pytest.raises(FileNotFoundError):
        dr.atomik_yaz(gun / "002_yayinci_a_19-30-00_puan3" / "x.json", {})
    assert not (gun / "002_yayinci_a_19-30-00_puan3").exists()


def test_eski_yollar_ve_gecici_temizligi(kok):
    ol = importlib.import_module("olayani.olaylar")
    gun = ol.CIKTI / ol.kick_saati(time.time()).date().isoformat()
    k = gun / "001_yayinci_a_19-29-05_puan36"
    k.mkdir(parents=True)
    (k / "uretim_durumu.json").write_text(json.dumps({"yol": str(gun / "001_yayinci_a_19-29-05_puan4" / "chat_tam.pdf")}))
    assert ol.eski_yollari_duzelt(2) == 1
    assert json.loads((k / "uretim_durumu.json").read_text())["yol"] == str(k / "chat_tam.pdf")
    assert ol.eski_yollari_duzelt(2) == 0
    eski, taze = k / ".kesit_gecici", k / ".kapak_kaynak"
    for p in (eski, taze):
        p.mkdir()
        (p / "a").write_bytes(b"x")
    eski_t = time.time() - 7 * 3600
    os.utime(eski / "a", (eski_t, eski_t))
    os.utime(eski, (eski_t, eski_t))
    (k / ".baska").mkdir()
    assert ol.gecicileri_temizle(atla=[k]) == 0
    assert ol.gecicileri_temizle() == 1
    assert not eski.exists() and taze.exists() and (k / ".baska").exists()


@pytest.mark.parametrize("ascii_mi", [True, False])
@pytest.mark.parametrize("a,g", [("\\", "C:\\Kullanıcı\\çıktı\\2026-12-28"), ("/", "/ev/çıktı/2026-12-28")])
def test_yol_cevir_windows_ve_linux(kok, ascii_mi, a, g):
    ol = importlib.import_module("olayani.olaylar")
    yeni = g + a + "001_x_19-29-05_puan36"
    baska = g + a + "002_x_19-29-05_puan4"
    m = json.dumps({"yol": g + a + "001_x_19-29-05_puan4" + a + "c.pdf", "b": baska}, ensure_ascii=ascii_mi)
    assert json.loads(ol._yol_cevir(m, g, "001_x", yeni, a)) == {"yol": yeni + a + "c.pdf", "b": baska}


def test_klasor_adi_meta_ile_ayni_yuvarlar(kok):
    ol = importlib.import_module("olayani.olaylar")
    c = {"yayinci": "yayinci_b", "an": 1796000000.0, "guc": 5.496}
    assert ol.klasor_adi(1, c).endswith("_puan6") and round(c["guc"], 2) == 5.5


def test_log_dondur(tmp_path):
    from olayani import saglam
    p = tmp_path / "a.log"
    p.write_bytes(b"x" * 100)
    assert not saglam.log_dondur(p, 1000)
    assert saglam.log_dondur(p, 50, 2) and (tmp_path / "a.log.1").exists() and not p.exists()


# ---- 8) önizleme: silinmiş arayüz dinleyicisi kendini düşürür; 5) engel
def test_olu_dinleyici_dusurulur(kok):
    oz = importlib.import_module("olayani.onizleme")
    gelen = []

    def olu(o):
        raise RuntimeError("Signal source has been deleted")

    oz.dinle(olu)
    oz.dinle(gelen.append)
    oz.olay("deneme")
    oz.olay("deneme2")
    assert len(gelen) == 2 and olu not in oz._dinleyiciler
    oz.dinle_birak(gelen.append)
    oz.dinle_birak(olu)          # kayıtlı değil: sessiz


def test_engel_tum_kanallari_bekletir_sayim_ayri(kok):
    oz = importlib.import_module("olayani.onizleme")
    y = oz.Yonetici(sahte=True, kare_klasoru=kok.root / "kare", kullanim_yolu=kok.root / "data" / "onizleme_kullanim.json")
    a, b = y.kanal("yayinci_a"), y.kanal("yayinci_b")
    y._hata_yaz(a, oz._Engel("403"), True)
    y._hata_yaz(b, oz._Engel("403"), True)             # aynı anda ikinci kanal: tek engel sayılır
    assert y.engel_say == 1 and y.kibar_carpan == 2 and a.ardisik_hata == 0 and b.ardisik_hata == 0
    assert a.engel_bitis > time.time() + 1700 and b.engel_bitis > time.time() + 1700
    y.engel_son -= 10
    y._hata_yaz(a, oz._Engel("429"), True)
    assert y.engel_say == 2 and y.kibar_carpan == 4
    y._hata_yaz(a, RuntimeError("ağ"))
    assert a.ardisik_hata == 1 and y.engel_say == 2
