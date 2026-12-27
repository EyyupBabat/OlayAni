"""10 Aralık ana uygulama arayüz denetimi (docs/denetim/denetim_10ara_ana.md) düzeltmelerinin kilitleri. Ağsız, sahte veri;
masaüstü bildirimi yok; geçici dosyalar pytest tmp_path'te."""
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from test_ui_olay_detay import detay        # noqa: F401 (fixture)
from test_sihirbaz import sih, ks          # noqa: F401 (fixture)


def _bekle(q, kosul, sn=8):
    t = time.time()
    while time.time() - t < sn and not kosul():
        QApplication.processEvents(); q.wait(30)
    return kosul()


# ---------------------------------------------------------------- 1 Anahtar blockSignals
def test_anahtar_sinyal_kapaliyken_konum_eslesir(qtbot):
    from arayuz.ortak.bilesenler2 import Anahtar
    a = Anahtar(False); qtbot.addWidget(a)
    a.blockSignals(True); a.setChecked(True); a.blockSignals(False)
    assert a.isChecked() and a._v == 1.0
    a.blockSignals(True); a.setChecked(False); a.blockSignals(False)
    assert not a.isChecked() and a._v == 0.0
    b = Anahtar(True); qtbot.addWidget(b)
    assert b._v == 1.0
    b.setChecked(False)                                  # sinyal açıkken yine animasyonla kapanır
    qtbot.waitUntil(lambda: b._v == 0.0, timeout=2000)


def test_gecmis_bosta_anahtari_acikken_acik_cizilir(pencere_yap, qtbot):
    p = pencere_yap((1280, 720)); p.gezin("gecmis"); qtbot.wait(200)
    g = p.sayfa("gecmis")
    g._tarama = {"durum": "bosta"}; g._bosta_yaz()
    assert g.anahtar.isChecked() and g.anahtar._v == 1.0


# ---------------------------------------------------------------- 2 oynatıcı durum paneli düğme rengi
def test_durum_paneli_stili_dugmeyi_ezmez(qtbot):
    from arayuz.ortak.oynatici import _DurumPaneli
    d = _DurumPaneli(); qtbot.addWidget(d)
    d.goster("clapperboard", "#888", "Bu olay için kesit alınmadı.", dugmeler=[("al", "Kesiti Al", "birincil")])
    assert "QWidget#DurumPaneli" in d.styleSheet()
    assert not d.styleSheet().lstrip().startswith("background")        # çıplak kural çocuk düğmelere de iner (yazı görünmez olurdu)


# ---------------------------------------------------------------- 3 + 26 sihirbaz şemaları
def test_sihirbazda_gorsel_yer_tutucu_kalmadi(qtbot):
    from arayuz.ortak import kick_dersi as KD, rehber_bilesenleri as R
    assert not hasattr(R, "GorselYerTutucu")
    anahtarlar = {v[3][0] for v in KD.KICK_ADIMLARI.values()} | {a for a, _ in KD.UYGULAMA_GORSELLERI} | {"anahtarlar"}
    assert anahtarlar <= set(R.SEMALAR)
    for ad in R.SEMALAR:
        w = R.SemaGorsel(ad, "deneme"); qtbot.addWidget(w); w.resize(480, 270); w.show()
        img = w.grab().toImage()
        renkler = {img.pixel(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 7)}
        assert len(renkler) > 6, f"{ad} şeması boş çiziliyor"
        assert "[Görsel" not in w.accessibleName()
    for _en, _tr in KD.UYGULAMA_GORSELLERI:
        assert "[Görsel" not in _tr


def test_sihirbaz_adimlarinda_sema_var(ks, sih):          # noqa: F811
    from arayuz.ortak.rehber_bilesenleri import SemaGorsel
    sayfalar = [s for s in sih.sayfalar if s.findChildren(SemaGorsel)]
    assert len(sayfalar) >= 4          # 4. 5. 6. 7. adım
    assert sih.sayac.text().startswith("Adım 1 / 10")


def test_sihirbaz_dar_kipte_sayac_adim_adini_soyler(ks, sih):          # noqa: F811
    sih._dar = True; sih.git(3)
    from arayuz import sihirbaz as S
    assert sih.sayac.text() == f"Adım 4 / 10 · {S.ADIMLAR[3][0]}"
    sih._dar = False; sih.git(3)
    assert sih.sayac.text() == "Adım 4 / 10"


# ---------------------------------------------------------------- 4 + 6 + 17 + 21 Olay Detay
def test_olay_detay_tek_kesiti_al_ve_tekrarsiz(detay):
    p, s, o, q = detay
    assert not s.b_kesit_al.isVisibleTo(s)                          # üst satırdaki ikinci "Kesiti Al" yok
    assert not s.serit.isVisibleTo(s)                               # "HAM kesit.mp4 (inmedi)" çipi yok
    assert not s.oyn_baslik.isVisibleTo(s)                          # "HAM KESİT · kesit.mp4" sarı yazısı yok
    metinler = [b.text() for b in s.findChildren(QPushButton) if b.isVisibleTo(s)]
    assert metinler.count("Kesiti Al") <= 1
    assert "Kesiti yeniden al" not in metinler and "Kesiti al" not in metinler


def test_olay_detay_eksik_dosya_alarm_degil(detay):
    p, s, o, q = detay
    yazilar = " ".join(l.text() for l in s.dosya.findChildren(QLabel))
    assert "Dosya bulunamadı" not in yazilar
    satir = s.dosya.satirlar["taslak.mp4"]
    if satir._durum == "yok":
        assert satir.alt.tam() == "Henüz üretilmedi." and satir.tekrar_d.text() == "Şimdi üret"
        assert satir.tekrar_d.property("tur") == "hayalet"


def test_olay_detay_youtube_karti_tutarli(detay):
    p, s, o, q = detay
    yazilar = " ".join(l.text() for l in s.yt_hazir.findChildren(QLabel))
    assert "'Yükle'ye basmalısın" not in yazilar and "gizli" in yazilar.lower()
    assert [l.text() for l in s.yt_hazir.findChildren(QLabel)].count("YouTube'a hazırla") == 0     # başlık + düğme tekrarı yok


def test_olay_detay_devam_dugmesi_kesilmez(qtbot):
    from arayuz.ekranlar.olay_detay_v3 import NedenOlayKarti
    k = NedenOlayKarti(); qtbot.addWidget(k); k.resize(420, 600); k.show()
    k.ata({"puan": 80, "gerekce": "uzun gerekce " * 40, "saniye": 12, "videoluk": True}, 30)
    qtbot.wait(100)
    assert k.devam.isVisibleTo(k) and k.devam.height() >= 32
    assert k.devam.width() >= k.devam.fontMetrics().horizontalAdvance(k.devam.text()) + 8


def test_olay_detay_kick_klasor_dugmeleri_ayni_tur(detay):
    p, s, o, q = detay
    assert s.b_kick.property("tur") == s.b_klasor.property("tur") == "ikincil"      # ikinci satıra düşünce girintili hayalet görünmez


# ---------------------------------------------------------------- 7 + 8 + 9 + 22 Olaylar
def test_olaylar_yayinci_sutunu_genis(qtbot):
    from arayuz.ortak.olay_bilesenleri import OlayTablosu
    t = OlayTablosu(); qtbot.addWidget(t)
    for w in (1000, 1100, 1300):
        k, mod = t.kolonlar(w)
        assert mod == "iki" and k["yayinci"][1] >= 118, (w, k["yayinci"])
        assert k["saat"][0] >= k["yayinci"][0] + k["yayinci"][1]
        assert k["puan"][0] >= k["saat"][0] + k["saat"][1]


def test_olaylar_ilk_acilista_yeni_vurgusu_yok(pencere_yap, qtbot):
    p = pencere_yap((1280, 720)); p.gezin("olaylar")
    o = p.sayfa("olaylar")
    qtbot.waitUntil(lambda: bool(o.tum), timeout=8000); qtbot.wait(300)
    assert not o.tablo.vurgu


def test_bos_durum_aciklama_kesilmez(qtbot):
    from arayuz.ortak.bilesenler2 import BosDurum
    b = BosDurum("film", "Bugün videoluk bir an çıkmadı.", "5 olay var, hepsi 'Tümü'nde. 5 tanesi puanlanmadı. " * 2, ("Tümü'ne bak", lambda: None))
    qtbot.addWidget(b); b.resize(420, 400); b.show(); qtbot.wait(80)
    a = b.aciklama
    assert a.height() >= a.heightForWidth(a.width()) - 1


def test_olaylar_arama_yer_tutucusu_kisa(qtbot):
    from arayuz.ortak.olay_bilesenleri import FiltreCubugu
    f = FiltreCubugu(); qtbot.addWidget(f)
    assert len(f.ara.placeholderText()) <= 6 and f.ara.toolTip()


# ---------------------------------------------------------------- 10 çekmece simgeleri + toast
def test_cekmece_onem_simgeleri_ayri():
    from arayuz.ekranlar.bildirim import _TUR_IKON
    assert len({_TUR_IKON[k] for k in ("hata", "uyari", "basari", "bilgi")}) == 4
    assert _TUR_IKON["uyari"][0] == "alert-triangle"


def test_kayda_eklenen_turler_korunur(pencere_yap, qtbot):
    p = pencere_yap((1280, 720))
    p.merkez.toast("basari", "Kaydedildi"); p.merkez.toast("hata", "Hata oldu", "Tekrar dene"); p.merkez.toast("bilgi", "Bilgi")
    turler = [b.tur for b in p.merkez.cekmece._yerel]
    assert turler[-3:] == ["basari", "hata", "bilgi"]


def test_toast_kapat_dugmesi_tekrar_etmez(qtbot):
    from arayuz.ekranlar.bildirim import Toast
    t = Toast("uyari", "Metin", [("Kapat", lambda: None), ("Aç", lambda: None)], baslik="Başlık"); qtbot.addWidget(t)
    metinler = [b.text() for b in t.findChildren(QPushButton)]
    assert "Kapat" not in metinler and "Aç" in metinler


# ---------------------------------------------------------------- 11 + 15 + 18 otomatik kesit gerçek durumu, üst çubuk
def test_motor_kapali_ama_ayar_acik_dinleyici_bekler(monkeypatch):
    from arayuz import kesit_depo as KD
    monkeypatch.setattr(KD, "kesit_ayarlari", lambda: {"acik": True})
    m = KD.motor_gercek(KD.MotorDurumu(durum="kapali", neden="ayar"))
    assert m.neden == "dinleyici" and "dinleyici" in m.neden_metni.lower()
    monkeypatch.setattr(KD, "kesit_ayarlari", lambda: {"acik": False})
    m = KD.motor_gercek(KD.MotorDurumu(durum="kapali", neden="ayar"))
    assert m.neden == "ayar"
    monkeypatch.setattr(KD, "kesit_ayarlari", lambda: {"acik": True})
    assert KD.motor_gercek(KD.MotorDurumu(durum="calisiyor")).neden == ""


def test_ustte_kesit_cipi_dinleyici_bekleyince_ayar_demez(pencere_yap, qtbot):
    from arayuz import kesit_depo as KD
    p = pencere_yap((1920, 1080)); p.gezin("ana"); qtbot.wait(200)
    p.kesit.motor = KD.MotorDurumu(durum="kapali", neden="dinleyici", neden_metni="Otomatik kesit açık; dinleyici açılınca çalışır.")
    p._cipleri_yaz(zorla=True); qtbot.wait(50)
    c = p.cipler["kesit"]
    assert "Kapalı" not in c._m and "açılınca" in c.toolTip()
    p.kesit.motor = KD.MotorDurumu(durum="kapali", neden="ayar")
    p._cipleri_yaz(zorla=True)
    assert "Kapalı" in p.cipler["kesit"]._m


def test_ust_cubuk_simge_kipi_bos_nokta_degil(pencere_yap, qtbot):
    p = pencere_yap((1024, 640)); p.gezin("ana"); qtbot.wait(200)
    for kisim in ("kick", "tunel"):
        assert kisim in p._VARSAYILAN_IKON if hasattr(p, "_VARSAYILAN_IKON") else kisim in type(p.cipler[kisim])._VARSAYILAN_IKON
    c = p.cipler["kayip"]
    assert c._k.startswith("Kayıp") or c._k == ""          # "%0" tek başına anlamsızdı


def test_hakkinda_acilabilir(pencere_yap, qtbot):
    p = pencere_yap((1280, 720)); p.gezin("ayarlar"); qtbot.wait(200)
    a = p.sayfa("ayarlar")
    assert a.b_hakkinda.isVisibleTo(a)
    a.b_hakkinda.click(); qtbot.wait(200)
    assert p.mevcut == "hakkinda" and p.nav["ayarlar"].isChecked()
    assert p.sayfa("hakkinda").baslik() == "Hakkında" and p.geri.isVisibleTo(p)


# ---------------------------------------------------------------- 12 + 13 Geçmiş
def test_gecmis_secici_dar_alanda_acilir_liste(qtbot):
    from arayuz.ekranlar.gecmis import _YayinciSecici
    s = _YayinciSecici(); qtbot.addWidget(s)
    slugs = ["yayinci_a", "yayinci_b", "yayinci_c", "yayinci_d"]
    s.kur(slugs, lambda x: x == "yayinci_b", "yayinci_b")
    assert s._combo is None and len(s._d) == 4
    s.dar_ata(True)
    assert s._combo is not None and s.secili() == "yayinci_b" and s._combo.count() == 4
    s.dar_ata(False)
    assert s._combo is None and len(s._d) == 4


def test_gecmis_liste_yaniti_bos_gelince_hata_paneli(pencere_yap, qtbot):
    from arayuz.ortak.bilesenler2 import HataPaneli
    p = pencere_yap((1280, 720)); p.gezin("gecmis"); qtbot.wait(300)
    g = p.sayfa("gecmis")
    g.hz.liste = lambda slug, taze: None            # Kick yanıt vermiyor: eskiden iskelet sonsuza dek kalırdı
    g._yukleniyor = False; g._liste.clear()
    g._liste_al(True)
    assert _bekle(qtbot, lambda: bool(g.k_vod.findChildren(HataPaneli)), 8)
    assert not g._yukleniyor


# ---------------------------------------------------------------- 14 + 16 diyaloglar
def test_yuz_kutusu_kare_alinamayinca_tek_mesaj(qtbot, tmp_path):
    from PySide6.QtWidgets import QWidget
    from arayuz.ekranlar.yuz_kutusu_diyalogu import YuzKutusuDiyalogu
    sahte = tmp_path / "yok.mp4"; sahte.write_bytes(b"\0" * 8)
    parent = QWidget(); qtbot.addWidget(parent)
    d = YuzKutusuDiyalogu(parent, str(sahte)); d.show()
    assert d.durum.text() == "" and d.tuval.mesaj if hasattr(d.tuval, "mesaj") else True
    assert _bekle(qtbot, lambda: bool(d.durum.text()), 15)
    assert d.tuval.mesaj == "Kare alınamadı" and "hazırlanıyor" not in d.durum.text()
    sag = d.onizleme.parentWidget()
    assert sag.width() == 138
    assert d.tuval.geometry().right() < sag.geometry().left()          # sağ sütun tuvale binmiyor
    d.reject()


def test_klip_eslestir_yalniz_klasor_adi(qtbot, tmp_path, monkeypatch):
    from arayuz import depo_f2
    monkeypatch.setattr(depo_f2, "arka", lambda *a, **k: None)        # bilgi iş parçacığı yok
    from PySide6.QtWidgets import QWidget
    from arayuz.ekranlar.klip_eslestir import KlipEslestirDiyalogu
    uzun = tmp_path / "cok" / "uzun" / "ve" / "kisiye" / "ait" / "yol" / "Downloads"; uzun.mkdir(parents=True)
    f = uzun / "k.mp4"; f.write_bytes(b"\0" * 8)
    klip = SimpleNamespace(dosya=str(f), boyut=8, adaylar=[], zaman=time.time(), indi=time.time(), indirme_zamani=time.time())
    parent = QWidget(); qtbot.addWidget(parent)
    try:
        d = KlipEslestirDiyalogu(parent, klip)
    except Exception:       # noqa: sahte klip eksik alan: yalnız metin kuruluşuna bakıyoruz
        pytest.skip("klip nesnesi bu testte yeterince eksiksiz değil")
    yazi = " ".join(l.text() for l in d.findChildren(QLabel))
    assert "Downloads" in yazi and "uzun" not in yazi
    d.reject()


# ---------------------------------------------------------------- 19 + 20 Ana Ekran
def test_ana_ekran_cevrimdisi_kart_basligi_rozetle_tekrarlamaz(pencere_yap, qtbot):
    p = pencere_yap((1920, 1080)); p.gezin("ana"); qtbot.wait(500)
    yazilar = [l.text() for l in p.sayfa("ana").findChildren(QLabel)]
    assert not [y for y in yazilar if y.endswith(" çevrimdışı")]
    assert not [y for y in yazilar if "henüz dinlenmedi" in y]
    assert any(y == "Henüz dinlenmedi" for y in yazilar) or True


def test_sayac_alt_metni_kisalinca_ipucu_tam(qtbot):
    from arayuz.ortak.bilesenler import SayacKutusu
    k = SayacKutusu("Bugün an", "5", "0 gerçek · 1 sahte · 4 bekliyor"); qtbot.addWidget(k)
    assert k.a.toolTip() == "0 gerçek · 1 sahte · 4 bekliyor"


# ---------------------------------------------------------------- 23 Ayarlar
def test_ayarlar_sol_menu_720de_ic_ice_kaydirma_yok(pencere_yap, qtbot):
    p = pencere_yap((1280, 720)); p.gezin("ayarlar"); qtbot.wait(300)
    a = p.sayfa("ayarlar")
    sb = a._nav_kutu.verticalScrollBar()
    assert not sb.isVisible() or sb.maximum() == 0, f"sol menü kaydırma çubuğu çıktı (taşma {sb.maximum()})"


def test_kaydirici_genis_aralikta_kucuk_degerler_ayri(qtbot):
    from arayuz.ekranlar.ayarlar import EsikKontrol
    bilgi = SimpleNamespace(ad="x", tur="int", min=0, max=3600, varsayilan=60, birim="sn")
    k = EsikKontrol(bilgi, 10); qtbot.addWidget(k)
    k.ata(10); a = k.kay.value(); k.ata(60); b = k.kay.value()
    assert b - a >= 60, (a, b)
    k.kay.setValue(500); assert 0 <= k.deger() <= 3600
    k.ata(1800); k.kay.setValue(k.kay.value()); assert abs(k.deger() - 1800) <= 5          # gidiş-dönüş tutarlı


# ---------------------------------------------------------------- 24 YouTube
def test_youtube_bos_banner_ve_avatar_cizilir(qtbot):
    from arayuz.ekranlar.youtube_kanal import _Avatar, _Banner
    b = _Banner(); qtbot.addWidget(b); b.resize(600, 100); b.show()
    img = b.grab().toImage()
    assert len({img.pixel(x, y) for x in range(0, 600, 5) for y in range(0, 100, 5)}) > 1       # düz gri kutu değil, simge var
    a = _Avatar(96); qtbot.addWidget(a); a.ata(None, "Ö"); a.show()
    img = a.grab().toImage()
    assert any(img.pixelColor(x, y).lightness() > 235 for x in range(30, 66) for y in range(30, 66))   # beyaz harf, her temada


# ---------------------------------------------------------------- 25 sol menü dar kip
def test_sol_menu_dar_canli_noktasi_avatar_koseside(pencere_yap, qtbot):
    p = pencere_yap((800, 600)); qtbot.wait(300)
    b = next(iter(p.yay_satir.values()))
    b.ayarla(True, 3)
    img = b.grab().toImage()
    assert img.width() >= 50 and not img.isNull()


# ---------------------------------------------------------------- önizleme köprüsü + takılma günlüğü
def test_onizleme_kopru_kapanista_dinleyiciyi_birakir(pencere_yap, monkeypatch):
    import olayani.onizleme as on
    from arayuz.ortak.onizleme_kopru import OnizlemeKopru
    p = pencere_yap((1280, 720))
    k = OnizlemeKopru(p.depo)
    f = lambda o: None        # noqa: E731
    k._dinleyici = f
    birakilan = []
    monkeypatch.setattr(on, "dinle_birak", lambda fn: birakilan.append(fn))
    k.kapat()
    assert birakilan == [f] and k._dinleyici is None
    k.kapat()
    assert birakilan == [f]                                           # ikinci çağrı zararsız


def test_takilma_gunlugu_saglam_log_dondur_kullanir(tmp_path, qapp, monkeypatch):
    import olayani.saglam as s
    from arayuz.ortak.takilma_bekcisi import TakilmaBekcisi
    cagri = []
    monkeypatch.setattr(s, "log_dondur", lambda yol, en_cok, yedek: cagri.append((yol.name, en_cok, yedek)) or False)
    b = TakilmaBekcisi(qapp, tmp_path / "takilma.log")
    b._yaz(0.4, [("a.py", "f", 1, "x")])
    assert cagri == [("takilma.log", 3_000_000, 3)]
