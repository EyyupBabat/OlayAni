"""İlk açılış rehberi (v5.5): 10 adım, kilit, doğrulama ikon+metin. Servis/ağ tamamen sahte; gerçek veriye dokunmaz."""
import os
import re
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from test_kick_baglanti_ui import ks  # noqa: F401  (sahte Kick servisi)

DENETIM = Path(__file__).resolve().parents[2] / "docs" / "denetim"


def _yazi(w):
    return " | ".join(l.text() for l in w.findChildren(QLabel) if l.isVisibleTo(w) and l.text())


@pytest.fixture
def sih(ks, monkeypatch):  # noqa: F811
    from olayani import kurulum_oto as K
    from olayani import servis
    ks.parca = [{"kod": "ffmpeg", "ad": "ffmpeg", "aciklama": "a", "tamam": False, "tur": "arac"}, {"kod": "whisper", "ad": "Model", "aciklama": "~1 GB", "tamam": False, "tur": "model"}]
    ks.kurulan, ks.kur_sonuc = [], {"ok": True, "neden": ""}
    monkeypatch.setattr(K, "durum", lambda: [dict(x) for x in ks.parca])
    monkeypatch.setattr(K, "kur", lambda kod, ilerleme=None, oturum=None: (ilerleme(50, "yarı"), ks.kurulan.append(kod), dict(ks.kur_sonuc))[-1])
    ks.durumlar = {"araclar": True, "modeller": True, "kick_anahtar": False, "webhook": True, "yayinci": False, "youtube": False}
    monkeypatch.setattr(servis, "kurulum_durumu", lambda: [{"kimlik": k, "baslik": k, "tamam": v, "ayrinti": "" if v else "eksik", "istege_bagli": k == "youtube"} for k, v in ks.durumlar.items()])
    ks.anahtar_sonuc = {"gecerli": False, "hata_metni": "Anahtarlar Kick tarafından reddedildi (ID/Secret yanlış)."}
    monkeypatch.setattr(servis, "kick_anahtar_dogrula_ve_kaydet", lambda i, g: (ks.c.append(("anahtar", i)), dict(ks.anahtar_sonuc))[1])
    ks.yayincilar = []
    class _Ay:  # noqa
        @property
        def yayincilar(self): return list(ks.yayincilar)
    monkeypatch.setattr(servis, "ayarlari_oku", lambda: _Ay())
    def ekle(ad):
        if ad == "yok": raise servis.AyarHatasi("Kick'te 'yok' adlı kanal bulunamadı.")
        if ad in ks.yayincilar: raise servis.AyarHatasi("'deneme' zaten listede.")
        ks.yayincilar.append(ad); return type("D", (), {"ad": ad})(), None
    monkeypatch.setattr(servis, "yayinci_ekle", ekle)
    monkeypatch.setattr(servis, "yayinci_cikar", lambda ad: ks.yayincilar.remove(ad))
    ks.tamamlandi = []
    monkeypatch.setattr(servis, "ilk_acilis_tamamla", lambda: ks.tamamlandi.append(1) or True)
    from arayuz import sihirbaz as S
    monkeypatch.setattr(S, "tarayici_ac", lambda u: ks.acilan.append(u))
    monkeypatch.setattr(S, "_ag_var_mi", lambda: True)       # ağ yok: gerçek çıkış denemesi yapılmaz
    monkeypatch.setattr(S, "_bayrak_yaz", lambda *a: None); monkeypatch.setattr(S, "_adim_yaz", lambda *a: None)
    ks.baslatildi = []
    monkeypatch.setattr(ks.p, "dinleme_degistir", lambda *a: ks.baslatildi.append(1))
    ks.sorulan, ks.kapat_cevap = [], True                                  # kapatma sorusu: gerçek pencere açılmaz
    monkeypatch.setattr(S.SihirbazDiyalogu, "_kapat_sor", lambda self: ks.sorulan.append(self.adim) or ks.kapat_cevap)
    d = S.SihirbazDiyalogu(ks.p, 0, taklit=False); d.oto_acik = False; d.show()      # kendiliğinden geçiş yalnız kendi testlerinde açılır
    yield d
    d.close()


def test_on_adim_ve_sayac(ks, sih):  # noqa: F811
    from arayuz import sihirbaz as S
    assert len(S.ADIMLAR) == 10 and len(sih.sayfalar) == 10
    assert sih.sayac.text().startswith("Adım 1 / 10") and sih.ileri.text() == "Başla" and sih.ileri.isEnabled()
    assert [g for _a, g in S.ADIMLAR].count("KICK") == 4


def test_elle_adimda_ileri_pasif_yaptim_sonrasi_acik(ks, sih):  # noqa: F811
    sih.git(3); s = sih.sayfalar[3]
    assert not sih.ileri.isEnabled() and "Yaptım" in sih.ileri.toolTip()
    s.yaptim.dugme.click(); assert sih.ileri.isEnabled() and 3 in sih.biten
    sih.git(4); assert not sih.ileri.isEnabled()
    sih.sayfalar[4].yaptim.dugme.click(); sih._ileri(); assert sih.adim == 5


def test_gelecek_adima_atlanamaz_tamamlanana_donulur(ks, sih):  # noqa: F811
    sih.gosterge.secildi.emit(5); sih._liste_git(5); assert sih.adim == 0         # kilitli
    sih.git(3); sih.sayfalar[3].yaptim.dugme.click(); sih.git(4)
    sih._liste_git(3); assert sih.adim == 3


def test_uygulama_adimi_8_satir_hepsi_isaretlenmeden_yaptim_pasif(ks, sih):  # noqa: F811
    from arayuz.ortak import kick_dersi as KD
    sih.git(5); s = sih.sayfalar[5]
    assert len(s.kutular) == 8 and not s.yaptim.dugme.isEnabled()
    for k in s.kutular[:-1]: k.setChecked(True)
    assert not s.yaptim.dugme.isEnabled()
    s.kutular[-1].setChecked(True); assert s.yaptim.dugme.isEnabled()
    s.yaptim.dugme.click(); assert sih.ileri.isEnabled()
    t = _yazi(s)
    for m in ("Create new", "App name", "Redirect URL", "Enable webhooks", "Webhook URL", "events:subscribe", "user:read", "channel:read"): assert m in t, m
    s.kopya_alanlari["Redirect URL"].dugme.click(); assert QApplication.clipboard().text() == KD.REDIRECT == "http://localhost:8765/kick/geri"
    s.kopya_alanlari["App name"].dugme.click(); assert QApplication.clipboard().text() == "Olay Ani Otomasyon"
    assert "chat:write" in t and "kanal" not in KD.UYGULAMA_ADI.lower()


def test_webhook_adresi_hazirsa_kopyalanir(ks, sih):  # noqa: F811
    sih.durum["webhook"] = "https://m.ts.net/kick/webhook"; sih.git(5)
    a = sih.sayfalar[5].kopya_alanlari["webhook"]
    assert a.metin() == "https://m.ts.net/kick/webhook" and a.dugme.isEnabled()


def test_anahtar_yanlis_ve_dogru(ks, sih):  # noqa: F811
    sih.git(6); s = sih.sayfalar[6]; assert not sih.ileri.isEnabled()
    s.kaydet.click(); assert "yapıştır" in _yazi(s)
    s.cid.setText("id1"); s.gizli.setText("gizli1"); s.kaydet.click()
    ks.q.waitUntil(lambda: "yanlış" in _yazi(s), timeout=4000); assert not sih.ileri.isEnabled() and not sih.durum["kick"]
    ks.anahtar_sonuc = {"gecerli": True, "hata_metni": ""}; ks.durumlar["kick_anahtar"] = True
    s.cid.setText("id1"); s.gizli.setText("gizli1"); s.kaydet.click()
    ks.q.waitUntil(lambda: "Adres Kick'e ulaşıyor" in _yazi(s), timeout=4000)
    t = _yazi(s); assert "Anahtarlar doğru" in t and "Chat bağlantısı çalışıyor" in t and sih.ileri.isEnabled() and sih.durum["kick"]
    assert s.gizli.text() == "" and any(c[0] == "anahtar" for c in ks.c)


def test_anahtar_dogru_ama_adres_ulasmiyor(ks, sih):  # noqa: F811
    ks.anahtar_sonuc = {"gecerli": True, "hata_metni": ""}; ks.durumlar["webhook"] = False
    sih.git(6); s = sih.sayfalar[6]; s.cid.setText("a"); s.gizli.setText("b"); s.kaydet.click()
    ks.q.waitUntil(lambda: "Adres Kick'e ulaşmıyor" in _yazi(s), timeout=4000); assert not sih.ileri.isEnabled()


def test_internet_yok_mesaji(ks, sih):  # noqa: F811
    ks.anahtar_sonuc = {"gecerli": False, "hata_metni": "Kick'e ulaşılamadı (ConnectionError)."}
    sih.git(6); s = sih.sayfalar[6]; s.cid.setText("a"); s.gizli.setText("b"); s.kaydet.click()
    ks.q.waitUntil(lambda: "İnternet yok" in _yazi(s), timeout=4000)


def test_yayinci_ekle_cikar_ve_bulunamadi(ks, sih):  # noqa: F811
    sih.git(7); s = sih.sayfalar[7]; assert not sih.ileri.isEnabled() and s.ad.placeholderText() == "ör. kullanici_adi"
    s.ad.setText("yok"); s.ekle_d.click(); ks.q.waitUntil(lambda: "bulunamadı" in _yazi(s), timeout=10000); assert not sih.ileri.isEnabled()
    s.ad.setText("deneme"); s.ekle_d.click(); ks.q.waitUntil(lambda: ks.yayincilar == ["deneme"] and sih.ileri.isEnabled(), timeout=10000)
    assert "Dinleme hazır" in _yazi(s)
    s.ad.setText("deneme"); s.ekle_d.click()
    from PySide6.QtWidgets import QPushButton
    assert not [b for b in s.findChildren(QPushButton) if b.text() == "Çıkar"][0].isEnabled()      # ekleme sürerken Çıkar kapalı
    ks.q.waitUntil(lambda: not s._mesgul, timeout=10000)
    [b for b in s.findChildren(QPushButton) if b.text() == "Çıkar"][0].click(); ks.q.waitUntil(lambda: ks.yayincilar == [] and not sih.ileri.isEnabled(), timeout=10000)


def test_youtube_atlanabilir_ve_guvenli_uyari(ks, sih):  # noqa: F811
    sih.git(8); s = sih.sayfalar[8]; assert sih.atla.isVisible() and not sih.ileri.isEnabled()
    t = _yazi(s)
    for m in ("YouTube Data API v3", "YouTube Analytics API", "External", "Desktop app", "7 günde"): assert m in t, m
    sih.atla.click(); assert sih.adim == 9


def test_hazir_hepsi_tamam_olunca_acilir(ks, sih):  # noqa: F811
    sih.git(9); s = sih.sayfalar[9]
    ks.q.waitUntil(lambda: s._mesgul is False and "eksik" in _yazi(s).lower(), timeout=4000); assert not s.ac.isEnabled()
    ks.durumlar.update(kick_anahtar=True, yayinci=True); s._tik()
    ks.q.waitUntil(lambda: s.ac.isEnabled(), timeout=4000); assert "Her şey hazır" in _yazi(s)
    s.ac.click(); assert ks.tamamlandi == [1] and ks.baslatildi == [1] and sih._bitti


def test_ilk_acilis_gerekli_servis_bayragina_bakar(ks, monkeypatch):  # noqa: F811
    from arayuz import sihirbaz as S
    from olayani import servis
    monkeypatch.setattr(S, "_bayrak_yolu", lambda ad: Path("/yok/yok/yok") / ad)
    from olayani import ilk_acilis
    monkeypatch.setattr(ilk_acilis, "eski_kullanici_kurulu", lambda: False)
    monkeypatch.setattr(servis, "ilk_acilis_bitti", lambda: False); assert S.ilk_acilis_gerekli() is True
    monkeypatch.setattr(servis, "ilk_acilis_bitti", lambda: True); assert S.ilk_acilis_gerekli() is False


def _ks_kur(ks, monkeypatch, kodlar, bekle=None):
    """Sahte kurulum: kodlar sırayla; bekle={kod: Event} verilirse o kod olay gelene dek 'iniyor' kalır. ks.sira = başlama/bitme kayıtları, ks.es_zamanli = en çok aynı anda çalışan."""
    import threading
    from olayani import kurulum_oto as K
    ks.parca = [{"kod": k, "ad": "Parça " + k, "aciklama": "~1 GB" if k in ("gemma", "whisper", "llama_cpp") else "araç", "tamam": False, "tur": "model" if k in ("gemma", "whisper", "llama_cpp") else "arac"} for k in kodlar]
    ks.sira, ks.es_zamanli, ks._ic, ks.sonuclar = [], 0, [0], {}
    kilit = threading.Lock()
    def kur(kod, ilerleme=None, oturum=None):
        with kilit: ks._ic[0] += 1; ks.es_zamanli = max(ks.es_zamanli, ks._ic[0]); ks.sira.append(("basla", kod))
        ilerleme(40, "412 MB / 1,0 GB · yaklaşık 3 dk kaldı")
        if bekle and kod in bekle: bekle[kod].wait(10)
        ilerleme(100, "Doğrulanıyor…")
        r = (ks.sonuclar.get(kod) or [{"ok": True, "neden": ""}]).pop(0) if isinstance(ks.sonuclar.get(kod), list) and ks.sonuclar.get(kod) else {"ok": True, "neden": ""}
        with kilit: ks._ic[0] -= 1; ks.sira.append(("bitti", kod, r["ok"]))
        return r
    monkeypatch.setattr(K, "kur", kur)


def test_kurulum_siralidir_tek_tek_ve_satirlar_dogru(ks, sih, monkeypatch):  # noqa: F811
    import threading
    ev = threading.Event(); _ks_kur(ks, monkeypatch, ["gemma", "whisper", "llama_cpp", "ffmpeg"], {"gemma": ev})
    sih.git(1); s = sih.sayfalar[1]
    ks.q.waitUntil(lambda: ("basla", "gemma") in ks.sira, timeout=5000)
    ks.q.waitUntil(lambda: "%40" in _yazi(s) and "412 MB" in _yazi(s), timeout=5000)
    t = _yazi(s); assert "Sırada" in t and ("basla", "whisper") not in ks.sira                      # ilk bitmeden ikincisi başlamaz
    ev.set(); ks.q.waitUntil(lambda: _hepsi_tamam(s), timeout=10000)
    assert [k[1] for k in ks.sira if k[0] == "basla"] == ["gemma", "whisper", "llama_cpp", "ffmpeg"] and ks.es_zamanli == 1
    assert ks.sira.index(("bitti", "gemma", True)) < ks.sira.index(("basla", "whisper"))             # önce doğrulanıp ✓, sonra sıradaki
    assert "Her şey kurulu" in _yazi(s) and _yazi(s).count("Hazır ✓") == 4 and sih.durum["kurulum"]


def _hepsi_tamam(s): return bool(s.liste_) and all(x["tamam"] for x in s.liste_)


def test_kurulum_ag_hatasinda_kendiliginden_yeniden_dener(ks, sih, monkeypatch):  # noqa: F811
    _ks_kur(ks, monkeypatch, ["gemma", "whisper"]); s = sih.sayfalar[1]; s.BEKLEME_SN = (0.05, 0.05)
    ks.sonuclar["gemma"] = [{"ok": False, "neden": "İnternet koptu. Bağlantını kontrol et.", "yeniden": True}, {"ok": True, "neden": ""}]
    sih.git(1); ks.q.waitUntil(lambda: _hepsi_tamam(s), timeout=10000)
    assert [k[1] for k in ks.sira if k[0] == "basla"] == ["gemma", "gemma", "whisper"]                  # sessizce iptal yok: aynı parça yeniden denendi


def test_kurulum_hep_basarisizsa_acik_mesaj_ve_tekrar_dene(ks, sih, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QPushButton
    _ks_kur(ks, monkeypatch, ["gemma", "whisper"]); s = sih.sayfalar[1]; s.BEKLEME_SN = ()
    ks.sonuclar["gemma"] = [{"ok": False, "neden": "İnternet koptu ya da çok yavaş. Bağlantını kontrol et.", "yeniden": True}]
    sih.git(1); ks.q.waitUntil(lambda: len(s.liste_) == 2 and s.liste_[0]["durum"] == "hata" and s.liste_[1]["tamam"], timeout=10000)   # sıradaki parça yine de sürdü
    tekrar = lambda: [b for b in s.findChildren(QPushButton) if b.text() == "Tekrar dene"]
    assert "İnternet koptu" in _yazi(s) and tekrar()
    tekrar()[0].click(); ks.q.waitUntil(lambda: _hepsi_tamam(s), timeout=10000)


def test_otomatik_gecis_yaptim_ve_son_satir(ks, sih):  # noqa: F811
    sih.oto_acik = True; sih.OTO_MS = 40
    sih.git(3); sih.sayfalar[3].yaptim.dugme.click()
    ks.q.waitUntil(lambda: sih.adim == 4, timeout=3000)                       # 'Yaptım' -> İleri'ye basmadan geçti
    sih.git(5); s = sih.sayfalar[5]
    for k in s.kutular[:-1]: k.setChecked(True)
    ks.q.wait(200); assert sih.adim == 5                                      # son satır işaretlenmeden geçmez
    s.kutular[-1].setChecked(True); ks.q.waitUntil(lambda: sih.adim == 6, timeout=3000)
    sih._liste_git(3); assert sih.adim == 3
    sih.sayfalar[3]._yaptim(); ks.q.wait(250); assert sih.adim == 3          # geri dönülen (tamamlanmış) adımda otomatik geçiş yok
    sih.sayfalar[3].yaptim.tamam_ata(True); sih._ileri(); assert sih.adim == 4  # elle İleri her zaman çalışır


def test_otomatik_gecis_dogrulamayla_anahtar_ve_yayinci(ks, sih):  # noqa: F811
    sih.oto_acik = True; sih.OTO_MS = 40
    ks.anahtar_sonuc = {"gecerli": True, "hata_metni": ""}; ks.durumlar["kick_anahtar"] = True
    sih.git(6); s = sih.sayfalar[6]; s.cid.setText("a"); s.gizli.setText("b"); s.kaydet.click()
    ks.q.waitUntil(lambda: sih.adim == 7, timeout=5000)
    y = sih.sayfalar[7]; y.ad.setText("deneme"); y.ekle_d.click(); ks.q.waitUntil(lambda: sih.adim == 8, timeout=5000)


def test_kurulum_bitince_otomatik_gecer(ks, sih, monkeypatch):  # noqa: F811
    sih.oto_acik = True; sih.OTO_MS = 40; _ks_kur(ks, monkeypatch, ["gemma", "ffmpeg"])
    sih.git(1); ks.q.waitUntil(lambda: sih.adim == 2, timeout=10000)


def test_kapatmada_sorulur_vazgecince_acik_kalir_kapatinca_adim_kaydedilir(ks, sih, monkeypatch):  # noqa: F811
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from arayuz import sihirbaz as S
    kayit = []; monkeypatch.setattr(S, "_adim_yaz", lambda i: kayit.append(i))
    sih.git(4); ks.kapat_cevap = False
    QTest.keyClick(sih, Qt.Key_Escape); assert ks.sorulan == [4] and sih.isVisible()           # Esc kendiliğinden kapatmaz
    sih.close(); assert len(ks.sorulan) == 2 and sih.isVisible()
    ks.kapat_cevap = True; sih.close(); assert not sih.isVisible() and kayit[-1] == 4
    assert not sih._bitti


def test_kapatilirsa_indirme_durdurulur(ks, sih, monkeypatch):  # noqa: F811
    import threading
    from olayani.analiz import modeller as M
    ev = threading.Event(); _ks_kur(ks, monkeypatch, ["gemma"], {"gemma": ev}); sih.git(1)
    ks.q.waitUntil(lambda: ("basla", "gemma") in ks.sira, timeout=5000)
    sih.close(); assert M._iptal.is_set() and sih.sayfalar[1]._durduruldu
    ev.set(); M.iptal_sifirla()


def test_kaldigi_adimdan_acilir_ve_indirme_orada_da_surer(ks, monkeypatch, tmp_path):  # noqa: F811
    from arayuz import sihirbaz as S
    (tmp_path / S.ADIM_DOSYASI).write_text("5")
    monkeypatch.setattr(S, "_bayrak_yolu", lambda ad: tmp_path / ad); monkeypatch.setattr(S, "_ag_var_mi", lambda: True)
    monkeypatch.setattr(S.SihirbazDiyalogu, "_kapat_sor", lambda self: True)
    _ks_kur(ks, monkeypatch, ["gemma"]); S._acik.clear()
    d = S.sihirbazi_ac(ks.p, ilk=True)
    try:
        assert d.adim == 5 and d.sayfalar[1]._basladi                                  # 6. adımdan başladı; indirmeler arka planda başladı
        ks.q.waitUntil(lambda: ("basla", "gemma") in ks.sira, timeout=5000)
        d.close(); assert (tmp_path / S.ADIM_DOSYASI).read_text() == "5"
    finally:
        S._acik.clear()


def test_ing_tr_ingilizce_kalin_turkce_parantezde(ks, sih):  # noqa: F811
    from arayuz.ortak import kick_dersi as KD
    h = KD.ing_tr("Redirect URL", "URL Yönlendirme")
    assert "Redirect URL" in h and "(URL Yönlendirme)" in h and "font-weight:600" in h
    assert "<b>" not in KD.ing_metin("a <b> {Edit|Düzenle}") and "&lt;b&gt;" in KD.ing_metin("a <b> {Edit|Düzenle}")
    assert KD.duz_metin("{Edit|Düzenle} bas") == "Edit (Düzenle) bas"
    sih.git(5); t = _yazi(sih.sayfalar[5])
    for m in ("Create new", "(Yeni oluştur)", "(URL Yönlendirme)", "· Web kancalarını etkinleştirin (webhooks)", "(Webhook adresi)", "· Talep Edilen Kod Blokları (Scope)", "(Uygulama Oluştur)", "(Düzenle)"): assert m in t, m
    sih.git(6); t = _yazi(sih.sayfalar[6]); assert "İstemci Kimliği" in t and "İstemci Parolası" in t and "Yeniden oluştur / Regenerate" in t
    sih.git(2); t = _yazi(sih.sayfalar[2]); assert "(Bağlan)" in t and "(Etkinleştir)" in t
    sih.git(8); t = _yazi(sih.sayfalar[8]); assert "(Masaüstü uygulaması)" in t and "(Harici)" in t


def test_izin_adimi_uc_izin_iki_dilde_events_vurgulu(ks, sih):  # noqa: F811
    sih.git(5); t = _yazi(sih.sayfalar[5])
    for m in ("Kullanıcı bilgilerini okuyun (e-posta adresi dahil)", "Kanal bilgilerini okuyun", "Etkinlik akışına abone olun (sohbet akışını okuma, takip etme, aboneler, hediyeler)",
              "Read channel information", "Subscribe to events", "user:read", "channel:read", "events:subscribe", "EN ÖNEMLİSİ", "Sohbet akışına yaz"): assert m in t, m
    assert "İngilizcedir" not in t and "dil ayarına göre" in t
    assert sih.sayfalar[5].findChild(object, "IzinVurgu") is not None


def test_yedek_adres_notu_ve_ic_ice_parantez_yok(ks, sih):  # noqa: F811
    for i in (2, 5, 6):
        sih.git(i); t = _yazi(sih.sayfalar[i]); assert "((" not in t and "))" not in t, (i, t)
    sih.git(2); ks.ts.update(giris="tamam", kurulu=True, adres="https://m.ts.net", etkin_yol="posta", yedek_notu="Posta yolu çalışıyor; bu yedek henüz denenmedi.")
    sih.sayfalar[2].kart.yenile()      # yenileme arka planda: yavaş CI makinesinde sabit bekleme yetmez → yazı gelene kadar bekle
    ks.q.waitUntil(lambda: "yedek, henüz kanıtlanmadı" in _yazi(sih.sayfalar[2]), timeout=10000)
    t = _yazi(sih.sayfalar[2]); assert "Posta yolu çalışıyor" in t, t[-900:]
    ks.ts.update(etkin_yol=None, yedek_notu=""); sih.sayfalar[2].kart.yenile()
    ks.q.waitUntil(lambda: "Adresin: https://m.ts.net" in _yazi(sih.sayfalar[2]), timeout=10000)
    assert "henüz kanıtlanmadı" not in _yazi(sih.sayfalar[2])


def test_kick_metinleri_kisisel_bilgi_icermez():
    from arayuz.ortak import kick_dersi as KD
    metin = repr(KD.KICK_ADIMLARI) + repr(KD.UYGULAMA_SATIRLARI) + KD.UYGULAMA_ADI
    assert ("olayani" + "kesit") not in metin.lower() and "kesit" not in KD.UYGULAMA_ADI.lower()
    assert KD.KICK_PANEL == "https://kick.com/settings/developer"


@pytest.mark.skipif(not os.environ.get("OLAYANI_EKRAN"), reason="ekran görüntüsü yalnız istenince")
@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_goruntu_sihirbaz(ks, sih, mod):  # noqa: F811
    from arayuz.ortak import tema as T
    T.mod_ata(mod, kaydet=False, yumusak=False); ks.q.wait(150)
    DENETIM.mkdir(parents=True, exist_ok=True)
    sih.durum["webhook"] = "https://m.ts.net/kick/webhook"
    for i in (0, 3, 5, 6, 7, 8, 9):
        sih.biten = set(range(i)); sih.git(i); ks.q.wait(250); sih.grab().save(str(DENETIM / f"v5_sihirbaz_{i + 1:02d}_{mod}.png"))
    T.mod_ata("sistem", kaydet=False, yumusak=False)


def test_internet_yok_seridi(ks, sih):  # noqa: F811
    sih._ag_sonuc(False)
    assert sih.ag_seridi.isVisibleTo(sih) and "İnternet yok" in sih.ag_yazi.text()
    sih.git(6); assert not sih.sayfalar[6].kaydet.isEnabled()
    sih.git(7); assert not sih.sayfalar[7].ekle_d.isEnabled()
    sih._ag_sonuc(True)
    assert not sih.ag_seridi.isVisibleTo(sih) and sih.sayfalar[7].ekle_d.isEnabled()


def _eski_kullanici(monkeypatch, tmp_path, anahtar, yayinci, gecmis):
    from arayuz import sihirbaz as S
    from olayani import ilk_acilis as IA
    from olayani import servis, sistem
    monkeypatch.setattr(S, "_bayrak_yolu", lambda ad: tmp_path / "veri" / ad)
    monkeypatch.setattr(IA, "KOK", tmp_path / "kok")
    monkeypatch.setattr(sistem, "kick_kimligi", lambda: ("id", "sir") if anahtar else ("", ""))
    monkeypatch.setattr(servis, "ilk_acilis_bitti", lambda: False)
    monkeypatch.setattr(servis, "ayarlari_oku", lambda: type("A", (), {"yayincilar": ["a"] if yayinci else []})())
    yazildi = []
    monkeypatch.setattr(servis, "ilk_acilis_tamamla", lambda: yazildi.append(1) or True)
    monkeypatch.setattr(S, "_bayrak_yaz", lambda *a: yazildi.append("bayrak"))
    if gecmis:
        d = tmp_path / "kok" / "data" / "chat_logs" / "a"; d.mkdir(parents=True); (d / "2026-12-01.jsonl").write_text("{}")
    return S, yazildi


def test_eski_kurulu_kullanici_sihirbaz_acmaz_bayragi_yazar(monkeypatch, tmp_path):
    S, yazildi = _eski_kullanici(monkeypatch, tmp_path, True, True, True)
    assert S.ilk_acilis_gerekli() is False and yazildi == ["bayrak", 1]


@pytest.mark.parametrize("anahtar,yayinci,gecmis", [(False, True, True), (True, False, True), (True, True, False)])
def test_eksik_kurulumda_sihirbaz_acilir(monkeypatch, tmp_path, anahtar, yayinci, gecmis):
    S, yazildi = _eski_kullanici(monkeypatch, tmp_path, anahtar, yayinci, gecmis)
    assert S.ilk_acilis_gerekli() is True and yazildi == []
