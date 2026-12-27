"""YouTube ekranları (v4): kanal sayfası (boş durum, rozetler, süzgeç, ListeIci), video detayı (Oynat / YouTube'da aç), Analiz grafiği,
yükleme formu (Gizli sabit, başlık boşken kapalı), Kaydet -> yayin_hazirla, [Editle] -> EditPenceresi. YouTube servisi SAHTE; ağ yok."""
import time

import pytest
from PySide6.QtCore import QEvent, QThreadPool, Qt
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QLabel, QWidget

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)


@pytest.fixture(autouse=True)
def _arka_bitir(request):
    yield
    QThreadPool.globalInstance().waitForDone(8000)
    from arayuz.ekranlar import youtube_kanal as YK
    YK._HAVUZ.waitForDone(8000)                                      # kapak havuzu (ayrı havuz) bitmeden süreç kapanmasın
    QApplication.processEvents()


def _v(i, tur="short", gizlilik="public", **ek):
    return {"id": f"vid{i}", "baslik": f"Video {i}", "tur": tur, "gizlilik": gizlilik, "izlenme": 100 * i, "tarih": "2026-12-01T10:00:00Z", **ek}


def _kanal_veri(videolar=(), listeler=()):
    return {"kanal": {"ad": "Ornek Kanal", "abone": 12, "video_sayisi": len(videolar)}, "videolar": {"liste": list(videolar)},
            "listeler": {"liste": list(listeler)}}


@pytest.fixture
def kanal(hafif_kok, qtbot):
    from arayuz.ekranlar.youtube_kanal import KanalSayfasi
    k = KanalSayfasi()
    k.resize(1100, 800)
    k.show()
    qtbot.wait(30)
    yield k
    k.birak()


def _gor(w, ad="bos"):
    return getattr(w, ad).isVisibleTo(w)


# ------------------------------------------------------------------ boş durum ve rozetler
def test_sifir_video_bos_durumlari(kanal, qtbot):
    kanal.ata(_kanal_veri())
    assert kanal.kanal_video_say() == 0
    assert _gor(kanal.ana) and not kanal.ana.b_son.isVisibleTo(kanal.ana)        # Ana sayfa: "Kanalında henüz video yok."
    kanal.sayfa_sec(1)
    assert _gor(kanal.videolar) and not kanal.videolar.cubuk.isVisibleTo(kanal.videolar) and not _gor(kanal.videolar, "suz_bos")
    kanal.sayfa_sec(2)
    assert _gor(kanal.shorts) and not kanal.shorts.izgara.isVisibleTo(kanal.shorts)
    kanal.sayfa_sec(3)
    assert kanal.listeler.liste == [] and kanal.listeler.bos.isVisibleTo(kanal.listeler)


def test_gizlilik_rozetleri_metin_ve_cizim(hafif_kok, qtbot):
    from arayuz.ekranlar import youtube_kanal as K
    from arayuz.ekranlar.youtube_detay import ROZET_TON
    assert {g: K.ROZETLER[g][0] for g in K.ROZETLER} == {"private": "Gizli", "unlisted": "Listelenmemiş", "public": "Herkese açık"}
    assert {g: ROZET_TON[g][0] for g in ROZET_TON} == {"private": "Gizli", "unlisted": "Listelenmemiş", "public": "Herkese açık"}

    def resim(g, rozet=True):
        w = K.KapakKutusu(_v(1, gizlilik=g), rozet=rozet)
        w.resize(200, 356)
        im = w.grab().toImage()
        return im.copy(0, 0, 200, 40)                        # üst şerit: rozet kutusu boyutu/yazı tipine göre kayabilir
    r = {g: resim(g) for g in ("private", "unlisted", "public")}
    yok = resim("public", rozet=False)
    assert r["private"] != r["public"] and r["private"] != r["unlisted"] and r["unlisted"] != r["public"]
    assert all(r[g] != yok for g in r)


def test_kisa_ve_uzun_suzgec_ve_gizlilik_suzgeci(kanal, qtbot):
    vs = [_v(1, "short", "public"), _v(2, "short", "private"), _v(3, "video", "unlisted"), _v(4, "video", "private"), _v(5, "short", "unlisted")]
    kanal.ata(_kanal_veri(vs))
    kanal.sayfa_sec(2); qtbot.wait(30)
    assert [x["id"] for x in kanal.shorts.hepsi] == ["vid1", "vid2", "vid5"] and [x["id"] for x in kanal.videolar.hepsi] == ["vid3", "vid4"]
    assert len(kanal.shorts.izgara.liste) == 3
    kanal.shorts.s_suzgec.secildi.emit(1)                   # Herkese açık
    assert [x["id"] for x in kanal.shorts.izgara.liste] == ["vid1"]
    kanal.shorts.s_suzgec.secildi.emit(2)                   # Gizli
    assert [x["id"] for x in kanal.shorts.izgara.liste] == ["vid2"]
    kanal.videolar.s_suzgec.secildi.emit(1)                 # videolarda herkese açık yok -> süzgeç boş uyarısı
    kanal.sayfa_sec(1); qtbot.wait(30)
    assert kanal.videolar.suz_bos.isVisibleTo(kanal.videolar) and not kanal.videolar.izgara.isVisibleTo(kanal.videolar)
    kanal.videolar.s_suzgec.secildi.emit(0)
    assert len(kanal.videolar.izgara.liste) == 2 and not kanal.videolar.suz_bos.isVisibleTo(kanal.videolar)


# ------------------------------------------------------------------ video detayı
@pytest.fixture
def detay(hafif_kok, qtbot, monkeypatch):
    from arayuz import depo_youtube as Y
    monkeypatch.setattr(Y, "video_detay", lambda vid, yenile=False: {"video": {}, "trafik": [], "gunluk": []})
    from arayuz.ekranlar.youtube_detay import VideoDetayi
    d = VideoDetayi()
    d.resize(1000, 800)
    d.show()
    yield d
    d.birak()
    d.hide(); d.deleteLater()                                        # pencere çıkışta değil burada, sahte oynatıcıyla birlikte temiz yıkılsın
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_detay_yerel_yol_varsa_oynat_yoksa_youtube_ac(detay, qtbot, tmp_path, monkeypatch):
    yerel = tmp_path / "video.mp4"
    yerel.write_bytes(b"\0" * 64)
    detay.ata(_v(1, yerel_yol=str(yerel), url="https://youtube.com/watch?v=x"))
    o = detay.oyn
    assert o.b_oynat.isVisibleTo(o) and not o.not_et.isVisibleTo(o) and o.b_yt.isVisibleTo(o) and detay.b_klasor.isVisibleTo(detay)
    detay.ata(_v(2, url="https://youtube.com/watch?v=y"))                  # yerel kopya yok
    assert not o.b_oynat.isVisibleTo(o) and o.b_yt.isVisibleTo(o) and "bu bilgisayarda yok" in o.not_et.text() and not detay.b_klasor.isVisibleTo(detay)
    detay.ata(_v(3, yerel_yol=str(tmp_path / "yok.mp4")))                  # yol var ama dosya yok: Oynat yok
    assert not o.b_oynat.isVisibleTo(o) and not o.b_yt.isVisibleTo(o)
    acilan = []
    from arayuz.ekranlar import youtube_detay as M
    monkeypatch.setattr(M.QDesktopServices, "openUrl", staticmethod(lambda u: acilan.append(u.toString()) or True))
    detay.ata(_v(4, url="https://youtube.com/watch?v=z"))
    o.b_yt.click()
    assert acilan == ["https://youtube.com/watch?v=z"]


def test_detay_oynat_dugmesi_yerel_dosyayi_oynaticiya_verir(detay, qtbot, tmp_path, monkeypatch):
    from arayuz.ortak import oynatici as O
    cagri = []

    class Sahte(QFrame):
        def __init__(self):
            super().__init__()
            self.sekmeler, self.b_an, self.kutu, self.klip_seridi = QWidget(self), QWidget(self), QWidget(self), QWidget(self)
            self.oynat, self._sessiz = None, False

        def klip_oynat(self, yol, baslik):
            cagri.append((yol, baslik))

        def _ses_ikon(self): pass
        def kapat(self): pass
    monkeypatch.setattr(O, "Oynatici", Sahte)
    yerel = tmp_path / "video.mp4"
    yerel.write_bytes(b"\0" * 64)
    detay.ata(_v(1, yerel_yol=str(yerel)))
    detay.oyn.b_oynat.click()
    assert cagri == [(str(yerel), "Video 1")] and not detay.oyn.b_oynat.isVisibleTo(detay.oyn) and detay.oyn.oynatici._sessiz is True


# ------------------------------------------------------------------ ListeIci
def test_liste_ici_acilir_ve_geri_doner(kanal, qtbot, monkeypatch):
    from arayuz import depo_youtube as Y
    istenen = []
    monkeypatch.setattr(Y, "liste_videolari", lambda lid, yenile=False: (istenen.append(lid), {"liste": [_v(1), _v(2, "video")]})[1])
    kanal.ata(_kanal_veri([_v(1)], [{"id": "PL1", "baslik": "Benim listem", "video_sayisi": 2}]))
    kanal.sayfa_sec(3); qtbot.wait(30)
    assert kanal.listeler.isVisibleTo(kanal) and not kanal.liste_ici.isVisibleTo(kanal)
    kanal._liste_ac({"id": "PL1", "baslik": "Benim listem", "url": "https://youtube.com/playlist?list=PL1"})
    assert kanal.liste_ici.isVisibleTo(kanal) and not kanal.listeler.isVisibleTo(kanal) and kanal.liste_ici.baslik.text() == "Benim listem"
    qtbot.waitUntil(lambda: len(kanal.liste_ici.izgara.liste) == 2, timeout=5000)
    assert istenen == ["PL1"] and not kanal.liste_ici.yuk.isVisibleTo(kanal)
    kanal.liste_ici.geri.emit()
    assert kanal.listeler.isVisibleTo(kanal) and not kanal.liste_ici.isVisibleTo(kanal)


def test_liste_ici_bos_ve_hata(kanal, qtbot, monkeypatch):
    from arayuz import depo_youtube as Y
    yanit = [{"liste": []}]
    monkeypatch.setattr(Y, "liste_videolari", lambda lid, yenile=False: yanit[0])
    li = kanal.liste_ici
    li.show()
    li.ac({"id": "A", "baslik": "Bos"})
    qtbot.waitUntil(lambda: li.bos.isVisibleTo(li), timeout=5000)
    assert not li.hata.isVisibleTo(li) and not li.izgara.isVisibleTo(li)
    yanit[0] = {"liste": [], "hata": "ag"}
    li.ac({"id": "A", "baslik": "Bos"})
    qtbot.waitUntil(lambda: li.hata.isVisibleTo(li), timeout=5000)
    assert not li.bos.isVisibleTo(li)


# ------------------------------------------------------------------ Analiz
@pytest.fixture
def analiz(hafif_kok, qtbot, monkeypatch):
    from arayuz import depo_youtube as Y
    veri = {"abone": {"liste": [], "toplam_kazanc": 0}, "analiz": {"trafik": [], "gunluk": []},
            "saglik": {"durum": "yetersiz", "kontroller": [], "elle": [], "not": ""}}
    monkeypatch.setattr(Y, "abone_kaynaklari", lambda gun=90, yenile=False: veri["abone"])
    monkeypatch.setattr(Y, "kanal_analiz", lambda gun=28, yenile=False: veri["analiz"])
    monkeypatch.setattr(Y, "kanal_saglik", lambda yenile=False: veri["saglik"])
    from arayuz.ekranlar.youtube_analiz import AnalizSayfasi
    a = AnalizSayfasi()
    a.resize(1000, 800)
    a.show()
    yield a, veri
    a.gorunur_ata(False)


def test_analiz_verisiz(analiz, qtbot):
    a, veri = analiz
    a.gorunur_ata(True)
    qtbot.waitUntil(lambda: a._okunan is not None, timeout=5000)
    qtbot.wait(100)
    assert a.grafik._g == [] and not a.govde.isVisibleTo(a) and a.durum_yer.count() == 1 and not a.trafik.isVisibleTo(a)
    a.grab()                                                  # boş grafik çizilirken hata vermez


def test_analiz_verili(analiz, qtbot):
    a, veri = analiz
    gun = [{"gun": f"2026-12-0{i}", "abone_kazanc": i, "abone_kayip": 1} for i in range(1, 8)]
    veri["abone"] = {"liste": [{"video_id": "vid1", "baslik": "Video 1", "abone_kazanc": 5}, {"video_id": "vid2", "baslik": "Video 2", "abone_kazanc": 3}],
                     "toplam_kazanc": 8}
    veri["analiz"] = {"trafik": [{"kaynak": "Shorts", "izlenme": 80}], "gunluk": gun}
    a.videolari_ata([_v(1), _v(2)])
    a.gorunur_ata(True)
    qtbot.waitUntil(lambda: len(a.grafik._g) == 7, timeout=5000)
    assert a.govde.isVisibleTo(a) and a.liste_yer.count() == 2 and a.toplam.text() == "+8" and a.trafik.isVisibleTo(a)
    a.grab()
    assert a.grafik.height() == 150


def test_analiz_kanal_sagligi_karti(analiz, qtbot):
    a, veri = analiz
    veri["abone"] = {"liste": [{"video_id": "vid1", "baslik": "Video 1", "abone_kazanc": 5}], "toplam_kazanc": 5}
    veri["saglik"] = {"durum": "belirti", "elle": ["Başlığı gizli sekmede arat."], "not": "Belirti, kanıt değil.",
                      "kontroller": [{"kod": "cokus", "ad": "Ani çöküş", "durum": "belirti", "ayrinti": "tek günde %85 düştü"},
                                     {"kod": "denklem", "ad": "Trafik denklemi", "durum": "iyi", "ayrinti": "birlikte hareket ediyor"}]}
    a.videolari_ata([_v(1)])
    a.gorunur_ata(True)
    qtbot.waitUntil(lambda: a.saglik.v.count() > 0, timeout=5000)
    metin = " ".join(l.text() for l in a.saglik.findChildren(QLabel))
    assert "Dikkat" in metin and "%85" in metin and "gizli sekmede" in metin
    sayi = a.saglik.v.count()
    a.saglik.ata(dict(veri["saglik"]))                            # aynı veri: yeniden kurmaz
    assert a.saglik.v.count() == sayi
    a.grab()


def test_analiz_saglik_abonesiz_ve_hatada_gorunur(analiz, qtbot):
    a, veri = analiz                                              # abone listesi boş (gerçek yeni kanal durumu)
    veri["saglik"] = {"durum": "yetersiz", "elle": [], "not": "", "son_tam_gun": None, "hata": "HttpError",
                      "kontroller": [{"kod": "cokus", "ad": "Ani çöküş", "durum": "yetersiz", "ayrinti": "az"}]}
    a.gorunur_ata(True)
    qtbot.waitUntil(lambda: a.saglik_kutu.isVisibleTo(a), timeout=5000)
    assert not a.govde.isVisibleTo(a) and a.saglik.isVisibleTo(a)
    assert any("alınamadı" in l.text() for l in a.saglik.findChildren(QLabel))


# ------------------------------------------------------------------ yükleme formu
@pytest.fixture
def servis_yt(hafif_kok, monkeypatch):
    from arayuz import depo_youtube as Y
    c = []
    monkeypatch.setattr(Y, "varsayilan_aciklama", lambda *a, **k: {"aciklama": "Şablon açıklama", "hashtagler": ["#shorts"], "sorunlar": []})
    monkeypatch.setattr(Y, "oynatma_listeleri", lambda yenile=False: {"liste": [{"id": "PL1", "baslik": "Liste 1"}]})
    monkeypatch.setattr(Y, "durum", lambda: {"bagli": True, "taklit": False})
    monkeypatch.setattr(Y, "kota", lambda: {"kalan": 5000})
    monkeypatch.setattr(Y, "yayin_hazirla", lambda *a: (c.append(a), {"ad": "2026-12-01_tstyay", "yol": "x", "video": "v", "kapak": None})[1])
    Y.cagrilar = c
    return Y


def test_form_baslik_bos_yukle_kapali_gizlilik_sabit(servis_yt, qtbot, tmp_path):
    from arayuz.yukle.disa_aktar_adimi import DisaAktarSihirbazi
    video = tmp_path / "video.mp4"
    video.write_bytes(b"\0" * 64)
    s = DisaAktarSihirbazi(str(tmp_path / "2026-12-01" / "001_tstyay_00-10-00_puan5"), str(video))
    s.resize(1000, 800)
    s.show()
    qtbot.waitUntil(lambda: s.form.liste.count() == 2, timeout=5000)       # sahte oynatma listesi geldi
    qtbot.wait(50)
    f = s.form
    assert f.baslik.text() == "" and not s.b_yukle.isEnabled() and s.b_yukle.toolTip() == "Önce başlık yaz."
    assert s.b_kaydet.isEnabled()
    f.baslik.setText("Bir başlık")
    assert s.b_yukle.isEnabled()
    f.baslik.setText("   ")
    assert not s.b_yukle.isEnabled()
    f.baslik.setText("x" * 101)
    assert not s.b_yukle.isEnabled() and "100" in s.b_yukle.toolTip()
    f.baslik.setText("Tamam")
    assert s.b_yukle.isEnabled()
    # gizlilik: sabit Gizli, değiştirilemez; formdaki hiçbir seçenekte public/unlisted yok; alanlar() gizlilik taşımaz
    kilit = f.findChild(QFrame, "GizlilikKilit")
    assert kilit is not None and not kilit.isEnabled() and "Gizli" in kilit.accessibleName()
    assert any(l.text() == "Gizli" for l in kilit.findChildren(QLabel))
    f.kilitle(False)
    assert not kilit.isEnabled()
    for c in f.findChildren(QComboBox):
        assert not any(("public" in str(c.itemData(i)).lower() or "herkese" in c.itemText(i).lower() or "listelenmemiş" in c.itemText(i).lower()) for i in range(c.count()))
    assert "gizlilik" not in f.alanlar()
    s.kapat()


def test_kaydet_yayin_hazirla_cagirir(servis_yt, qtbot, tmp_path):
    from arayuz.yukle.disa_aktar_adimi import DisaAktarSihirbazi
    video = tmp_path / "video.mp4"
    video.write_bytes(b"\0" * 64)
    olay = tmp_path / "2026-12-01" / "001_tstyay_00-10-00_puan5"
    s = DisaAktarSihirbazi(str(olay), str(video), kapak_yolu=None)
    s.resize(1000, 800)
    s.show()
    kayit = []
    s.kaydedildi.connect(lambda d: kayit.append(d))
    qtbot.waitUntil(lambda: s.form.liste.count() == 2, timeout=5000)
    s.form.baslik.setText("Harika an")
    s.b_kaydet.click()
    qtbot.waitUntil(lambda: bool(kayit), timeout=5000)
    (olay_k, video_k, kapak_k, meta), = servis_yt.cagrilar
    assert olay_k == str(olay) and video_k == str(video) and kapak_k is None
    assert meta["baslik"] == "Harika an" and meta["yayinci"] == "tstyay" and meta["tarih"] == "2026-12-01"
    assert "gizlilik" not in meta and s.sonuc.isVisibleTo(s) and "atilmaya_hazir" in s.sonuc_et.text()
    s.b_kaydet.click()                                       # aynı içerik: ikinci yayin_hazirla çağrısı yok
    assert len(servis_yt.cagrilar) == 1
    # kullanıcı hatası (10 Ara): ayrı Dışa aktar penceresinde ikinci Kaydet "hiçbir şey yapmıyor" görünüyordu (balon sessizce kayboluyordu)
    assert s.sonuc.isVisibleTo(s) and "Kaydedildi" in s.sonuc_et.text() and "atilmaya_hazir" in s.sonuc_et.text()
    assert s._toast_et is None or not s._toast_et.isVisible(), "kalıcı satır varken aynı bilgi balonla tekrar edilmez"
    s.kapat()


def test_kaydet_video_yoksa_hata_ve_cagri_yok(servis_yt, qtbot, tmp_path):
    from arayuz.yukle.disa_aktar_adimi import DisaAktarSihirbazi
    s = DisaAktarSihirbazi(str(tmp_path / "2026-12-01" / "001_tstyay_00-10-00_puan5"), str(tmp_path / "yok.mp4"))
    s.show()
    qtbot.wait(50)
    s.form.baslik.setText("Bir başlık")
    s.b_kaydet.click()
    qtbot.wait(100)
    assert servis_yt.cagrilar == []
    s.kapat()


# ------------------------------------------------------------------ [Editle]
@ffmpeg_gerek
def test_editle_edit_penceresini_acar(olay_klasoru, qtbot, monkeypatch):
    from arayuz.ekranlar.oto_edit_bolumu import EditBolumu
    from arayuz.edit import edit_penceresi as M
    b = EditBolumu()
    b.resize(900, 300)
    b.show()
    assert not hasattr(b, "b_kutu")
    b.ata(olay_klasoru, True)
    if not (olay_klasoru / "kesit_genis.mp4").is_file():
        (olay_klasoru / "kesit_genis.mp4").write_bytes(b"\0" * 32)
    (olay_klasoru / "oto_edit.mp4").write_bytes(b"\0" * 8)      # oto edit hazır: doğrudan konsol
    b.ata(olay_klasoru, True)
    assert b.b_editle.isEnabled()
    acilan = []
    gercek = M.EditPenceresi
    monkeypatch.setattr(M, "EditPenceresi", lambda klasor, *a, **k: (acilan.append(klasor), gercek(klasor, tam_ekran=False))[1])
    b.b_editle.click()
    p = b._edit_penceresi
    try:
        assert isinstance(p, gercek) and acilan == [str(olay_klasoru)] and p.isVisible()
        qtbot.waitUntil(lambda: hasattr(p, "ana"), timeout=15000)
        b.b_editle.click()                                    # ikinci tık yeni pencere açmaz
        assert acilan == [str(olay_klasoru)] and b._edit_penceresi is p
    finally:
        p.depo.yigin.setClean()
        p.close()
        b.birak()


def test_edit_bolumu_kesit_yoksa_kapali_ve_uretim_yok(tmp_path, qtbot, monkeypatch):
    from arayuz.ekranlar.oto_edit_bolumu import EditBolumu
    monkeypatch.setattr("arayuz.depo_youtube.yayin_listele", lambda *a, **k: [])
    b = EditBolumu()
    qtbot.addWidget(b)
    k = tmp_path / "2026-12-01" / "001_x_00-10-00_puan5"
    k.mkdir(parents=True)
    b.ata(k, False)
    assert not b.b_editle.isEnabled() and "kesit" in b.alt_et.text().lower()
    (k / "kesit.mp4").write_bytes(b"\0" * 8)
    b.ata(k, True)
    assert b.b_editle.isEnabled()
    qtbot.wait(100)
    assert not (k / "oto_edit.mp4").exists() and not (k / "oto_edit.json").exists()
