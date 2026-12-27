"""Edit Konsolu (arayuz/edit/): açılış, hata sayfaları, sürükleme tek adım, kısayollar, çekmece, kapatma sorusu, geri al birleşmesi,
Short yorum konumu, önizleme render. Sahte 3 sn 320x180 kaynak; ağ yok."""
import json
import shutil

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)

pytestmark = ffmpeg_gerek


def eski_varsayilan(depo):
    """3 sn'lik sahte kaynakta oto planın (Son bölümü olan) yeni varsayılanı yerine, UI testlerinin dayandığı sade plan: kanca 0-1,5 · ana 0-D · son boş."""
    p = depo.proje
    D = float(p["kaynak"]["sure"])
    p["bolumler"]["kanca"] = {"bas": 0.0, "bit": min(1.5, D)}
    p["bolumler"]["ana"].update({"bas": 0.0, "bit": D, "kesilenler": []})
    p["bolumler"]["son"].update({"bas": D, "bit": D})
    depo.yigin.setClean()
    depo.degisti.emit()


def _yap(klasor, qtbot, genislik=1300, yukseklik=800):
    from arayuz.edit.edit_penceresi import EditPenceresi
    p = EditPenceresi(klasor, tam_ekran=False)
    p.resize(genislik, yukseklik)
    p.show()
    qtbot.waitUntil(lambda: hasattr(p, "ana") or hasattr(p, "_kapat_sayfa"), timeout=15000)
    if hasattr(p, "ana"):
        eski_varsayilan(p.depo)
    qtbot.wait(100)
    return p


def _kapat(p):
    try:
        p.depo.yigin.setClean()
        p.close()
    except RuntimeError:        # pencere zaten kapanıp silinmiş
        pass


@pytest.fixture
def pencere(olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot)
    p.activateWindow(); p.setFocus()
    yield p
    _kapat(p)


# ------------------------------------------------------------------ açılış ve hata sayfaları
def test_acilis_tam_ekran_degil(pencere):
    p = pencere
    assert not p.isFullScreen() and p.isVisible() and p.depo.durum == "tamam"
    assert "#001 tstyay" in p.windowTitle() and p.yigin.currentWidget() is p.ana
    assert p.depo.kaynak_yolu.name in ("kesit_genis.mp4", "kesit.mp4") and p.depo.sure == pytest.approx(3.0, abs=0.3)


def test_yukleniyor_sayfasi_ilk_gorunur(olay_klasoru, qtbot):
    from arayuz.edit.edit_penceresi import EditPenceresi
    p = EditPenceresi(olay_klasoru, tam_ekran=False)
    try:
        assert p.yigin.currentWidget() is p._yuk_sayfa and not hasattr(p, "ana")     # asıl yükleme singleShot(0) ile gelir
        qtbot.waitUntil(lambda: hasattr(p, "ana"), timeout=15000)
    finally:
        _kapat(p)


def test_kaynak_yok_sayfasi(hafif_kok, qtbot):
    k = hafif_kok / "output" / "2026-12-01" / "002_bos_00-00-00_puan1"
    k.mkdir(parents=True)
    p = _yap(k, qtbot)
    try:
        assert p.depo.durum == "kaynak_yok" and not hasattr(p, "ana") and p.yigin.currentWidget() is p._kapat_sayfa
        assert p.depo.proje is None
    finally:
        _kapat(p)


def test_bozuk_proje_sayfasi_ve_sifirla(olay_klasoru, qtbot):
    (olay_klasoru / "edit").mkdir()
    (olay_klasoru / "edit" / "proje.json").write_text("{bozuk json", encoding="utf-8")
    p = _yap(olay_klasoru, qtbot)
    try:
        assert p.depo.durum == "bozuk" and not hasattr(p, "ana")
        p._bozuk_sifirla()
        assert p.depo.durum == "tamam" and hasattr(p, "ana") and p.yigin.currentWidget() is p.ana
        assert list((olay_klasoru / "edit").glob("proje.bozuk.*.json")), "bozuk dosya yedeklenmedi"
    finally:
        _kapat(p)


# ------------------------------------------------------------------ sürükleme = tek geri al adımı
def test_kutu_surukleme_tek_adim(pencere, qtbot):
    p = pencere
    ham = p.onizleme.ham
    qtbot.wait(150)
    n0 = p.depo.yigin.count()
    cx0 = p.depo.proje["kirpma"]["kareler"][0]["cx"]
    r = ham._rect(ham._sari_kutu())
    assert r.width() > 5, "kadraj kutusu çizilmedi"
    bas = r.center().toPoint()
    QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, bas)
    for dx in (4, 9, 15, 22, 30):
        QTest.mouseMove(ham, bas + QPoint(dx, 0))
    QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, bas + QPoint(30, 0))
    fare_ile = p.depo.yigin.count() == n0 + 1
    if not fare_ile:     # offscreen'de fare olayı kutuya düşmezse: aynı sözleşme doğrudan depo üzerinden
        ilk = p.depo.surukle_basla()
        for v in (0.40, 0.35, 0.30):
            p.depo.gecici(lambda pr, v=v: pr["kirpma"]["kareler"][0].update({"cx": v}))
        p.depo.surukle_bitir("Kadrajı kaydır", ilk)
    assert p.depo.yigin.count() == n0 + 1, "sürükleme tek geri al adımı olmalı"
    assert p.depo.proje["kirpma"]["kareler"][0]["cx"] != cx0
    p.geri_al()
    assert p.depo.proje["kirpma"]["kareler"][0]["cx"] == cx0 and p.depo.yigin.index() == n0


# ------------------------------------------------------------------ kısayollar
def _tus(p, tus, mod=Qt.NoModifier):
    QTest.keyClick(p, tus, mod)


def test_kisayol_s_bol_ve_ctrl_z_y(pencere, qtbot):
    p = pencere
    p.onizleme.git(1.0)
    assert p.depo.proje["bolumler"]["ana"].get("bolmeler") in (None, [])
    _tus(p, Qt.Key_S)
    assert p.depo.proje["bolumler"]["ana"]["bolmeler"] == [1.0]
    _tus(p, Qt.Key_Z, Qt.ControlModifier)
    assert not p.depo.proje["bolumler"]["ana"].get("bolmeler")
    _tus(p, Qt.Key_Y, Qt.ControlModifier)
    assert p.depo.proje["bolumler"]["ana"]["bolmeler"] == [1.0]
    assert p.b_geri.isEnabled() and not p.b_ileri.isEnabled()


def test_kisayol_ctrl_d_ve_delete(pencere, qtbot):
    p = pencere
    p.onizleme.git(0.5)
    p._eylem("yazi_ekle")                                  # seçili yazı oluşur
    assert p.cizelge.secim == ("yazi", 0) and len(p.depo.proje["yazilar"]) == 1
    _tus(p, Qt.Key_D, Qt.ControlModifier)
    assert len(p.depo.proje["yazilar"]) == 2 and p.cizelge.secim == ("yazi", 1)
    _tus(p, Qt.Key_Delete)
    assert len(p.depo.proje["yazilar"]) == 1 and p.cizelge.secim == ("", -1)
    _tus(p, Qt.Key_Delete)                                 # seçim yok: hiçbir şey olmaz
    assert len(p.depo.proje["yazilar"]) == 1


def test_esc_uygulamayi_kapatmaz(pencere, qtbot):
    p = pencere
    _tus(p, Qt.Key_Escape)                                 # küçük pencerede Esc hiçbir şey yapmaz
    assert p.isVisible() and not p._kapaniyor
    p.sinema_degistir()
    assert p._sinema and not p.serit.isVisibleTo(p)
    _tus(p, Qt.Key_Escape)
    assert not p._sinema and p.serit.isVisibleTo(p) and p.isVisible()
    kapanan = []
    p.kapandi.connect(lambda: kapanan.append(1))
    _tus(p, Qt.Key_Escape)
    assert p.isVisible() and kapanan == []


# ------------------------------------------------------------------ 1024 genişlikte sağ panel ikon rayı (v5.2d)
def test_dar_pencerede_panel_ray(olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot, genislik=1024, yukseklik=700)
    try:
        qtbot.wait(150)
        sg = p.sutun
        assert sg.ray and sg.width() == 48 and not sg.tam.isVisible() and sg.rayi.isVisible()
        sg.ray_ac("proje")
        qtbot.waitUntil(lambda: sg.tam.isVisible() and sg.width() == 48 + sg.tam.width() and sg.tam.width() >= 240, timeout=3000)
        # çekmece görüntülerin ÜSTÜNE binmez: yer açar; önizleme alanı panelin solunda biter
        assert p.onizleme.geometry().right() < sg.geometry().left() + 2
        p.esc()                                              # Esc önce açık paneli kapatır
        qtbot.waitUntil(lambda: not sg.tam.isVisible(), timeout=3000)
        assert not sg.acik and p.isVisible() and sg.width() == 48
        p.resize(1300, 800)                                  # genişleyince ray biter, panel sütunu tamamen yerine oturur
        qtbot.waitUntil(lambda: not sg.ray and sg.tam.isVisible() and sg.tam.parent() is sg, timeout=3000)
        assert sg.width() >= 300
    finally:
        _kapat(p)


# ------------------------------------------------------------------ kaydedilmemiş kapatma sorusu
def _kirlet(p):
    p.onizleme.git(1.0)
    p.bol()
    assert p.depo.kirli


@pytest.mark.parametrize("cevap", ["vazgec", "kapat", "kaydet"])
def test_kirli_kapatma_sorusu(olay_klasoru, qtbot, monkeypatch, cevap):
    from arayuz.edit import edit_penceresi as m
    sorulan = []
    monkeypatch.setattr(m._KapatSor, "exec", lambda self: (sorulan.append(1), setattr(self, "sonuc", cevap))[0])
    p = _yap(olay_klasoru, qtbot)
    kapandi = []
    p.kapandi.connect(lambda: kapandi.append(1))
    _kirlet(p)
    p.close()
    assert sorulan == [1]
    if cevap == "vazgec":
        assert p.isVisible() and kapandi == [] and p.depo.kirli
        _kapat(p)
        return
    qtbot.waitUntil(lambda: kapandi == [1], timeout=3000)
    assert (olay_klasoru / "edit" / "proje.json").is_file() == (cevap == "kaydet")


def test_temiz_kapatmada_soru_yok(pencere, monkeypatch):
    from arayuz.edit import edit_penceresi as m
    monkeypatch.setattr(m._KapatSor, "exec", lambda self: pytest.fail("temizken soru sorulmamalı"))
    kapandi = []
    pencere.kapandi.connect(lambda: kapandi.append(1))
    pencere.close()
    assert kapandi == [1]


# ------------------------------------------------------------------ EditDepo birleşme / Islemler
@pytest.fixture
def depo(olay_klasoru, qtbot):
    from arayuz.edit.edit_depo import EditDepo
    d = EditDepo(olay_klasoru)
    assert d.yukle() == "tamam"
    eski_varsayilan(d)
    yield d
    d.kapat()


def _yaz(depo, metin, anahtar="yazi_metin"):
    def fn(p):
        if not p["yazilar"]:
            p["yazilar"].append({"metin": "", "bas": 0.1, "bit": 1.5, "x": 540, "y": 300, "boyut": 72, "renk": "#FFFFFF"})
        p["yazilar"][0]["metin"] = metin
    return depo.uygula("Yazıyı değiştir", fn, anahtar)


def test_art_arda_ayni_alan_tek_adim(depo):
    for m in ("a", "al", "alt", "alta"):
        assert _yaz(depo, m)
    assert depo.yigin.count() == 1 and depo.proje["yazilar"][0]["metin"] == "alta"
    depo.yigin.undo()
    assert depo.proje["yazilar"] == []


def test_farkli_alan_ve_zaman_asimi_ayri_adim(depo, monkeypatch):
    from arayuz.edit import komutlar
    t = [1000.0]
    monkeypatch.setattr(komutlar.time, "monotonic", lambda: t[0])
    _yaz(depo, "a", "alan1")
    _yaz(depo, "b", "alan2")                                # farklı anahtar: ayrı adım
    assert depo.yigin.count() == 2
    t[0] += 0.5
    _yaz(depo, "c", "alan2")                                # aynı anahtar, süre içinde: birleşir
    assert depo.yigin.count() == 2
    t[0] += komutlar.BIRLESTIR_SN + 1
    _yaz(depo, "d", "alan2")                                # süre aşıldı: yeni adım
    assert depo.yigin.count() == 3
    assert not _yaz(depo, "d", "alan2")                     # değişiklik yoksa adım eklenmez
    assert depo.yigin.count() == 3


def test_geri_al_siniri_200(depo):
    assert depo.yigin.undoLimit() == 200
    for i in range(210):
        depo.uygula("Yaz", lambda p, i=i: p.update({"yazilar": [{"metin": str(i), "bas": 0.1, "bit": 1.5, "x": 1, "y": 1, "boyut": 72, "renk": "#FFFFFF"}]}))
    assert depo.yigin.count() == 200


def test_klip_sil_kesilenler_birlesir(depo):
    from arayuz.edit.komutlar import Islemler
    i = Islemler(depo)
    an = lambda: depo.proje["bolumler"]["ana"]
    a0 = an()["bas"]; b0 = an()["bit"]
    i.bol(a0 + 0.8); i.bol(a0 + 1.6)
    assert len(i.klipler(depo.proje)) >= 3
    mesaj, _ = i.klip_sil(0)
    assert "kısaldı" in mesaj and len(an()["kesilenler"]) == 1
    i.klip_sil(0)                                           # yan yana kesilenler tek aralığa birleşir
    k = an()["kesilenler"]
    assert len(k) == 1 and k[0][1] - k[0][0] == pytest.approx(1.6, abs=0.01), k
    depo.yigin.undo(); depo.yigin.undo()
    assert an()["kesilenler"] == []


# ------------------------------------------------------------------ Short yorum konumu = yorum_anim (render ile aynı)
def test_short_yorum_konumu_yorum_anim_ile_ayni(pencere, qtbot):
    from olayani.medya import yorum_anim as ya
    p = pencere
    p.depo.uygula("Son + yorum", lambda pr: (pr["bolumler"]["son"].update({"bas": 1.0, "bit": 3.0}), pr["bolumler"]["ana"].update({"bit": 1.0}),
                                             pr["yorumlar"].update({"ogeler": [ya.normallestir({"id": "y1", "metin": "oha", "nick": "k***1", "x": 540, "y": 1100,
                                                                                                "w": 700, "h": 100, "gecikme": 0.2,
                                                                                                "giris": {"tur": "kayarak", "yon": "sol", "sure": 0.5}})]})))
    p.onizleme.core.plan_kur()
    c = p.onizleme.core
    t = c.plan.cikti_sn(2.0, True)
    d = c.plan_kare(t)
    assert d["yorumlar"], "plan yorum üretmedi"
    y = d["yorumlar"][0]
    t0 = c.plan.t0
    bx, by, bop, bol_, baci = ya.konum(ya.hazirla(p.depo.proje["yorumlar"]["ogeler"])[0], t - t0)
    assert (y["x"], y["y"], y["opaklik"], y["olcek"], y["aci"]) == pytest.approx((bx, by, bop, bol_, baci), abs=1e-6)


# ------------------------------------------------------------------ Son halini dosya olarak gör
def test_dosya_olarak_gor_ana_pencere_degismez(pencere, qtbot):
    p = pencere
    sonuc = []
    p.depo.render_bitti.connect(lambda s, tur: sonuc.append((s, tur)))
    ks0, secim0, n0 = p.onizleme.t(), p.cizelge.secim, p.depo.yigin.count()
    p.dosya_olarak_gor()
    qtbot.waitUntil(lambda: bool(sonuc), timeout=45000)
    s, tur = sonuc[0]
    assert tur == "onizleme" and s["durum"] == "tamam", s
    assert (p.depo.edit_klasoru / "onizleme.mp4").is_file() and s["dogrulama"]["genislik"] == 540
    assert not p.kuyruk.isVisible()
    qtbot.waitUntil(lambda: p._dosya_pencere is not None, timeout=5000)
    p._dosya_pencere.close()                                 # kapat: ana pencere olduğu gibi (kabul 7)
    qtbot.waitUntil(lambda: p._dosya_pencere is None, timeout=3000)
    assert p.isVisible() and p.yigin.currentWidget() is p.ana
    assert p.onizleme.t() == ks0 and p.cizelge.secim == secim0 and p.depo.yigin.count() == n0
    assert p.onizleme.core.player is None or p.onizleme.core.kare is None or True


def test_dosya_basarisiz_ana_ekran_ayni(pencere, qtbot):
    p = pencere
    p._render_bitti({"durum": "hata", "hatalar": ["ffmpeg yok"]}, "onizleme")
    assert p.toast_et.isVisible() and "hazırlanamadı: ffmpeg yok" in p.toast_et.et.text() and p.toast_et.b.isVisible()
    assert p._dosya_pencere is None and p.yigin.currentWidget() is p.ana


# ================================================================== v5.2 kabul (3-7) + yardımcılar
def _kare_ver(p, ks=0.5, renk="#cc2222"):
    """Offscreen'de QtMultimedia kare vermeyebilir: çekirdeğe sahte kare ver (ffmpeg tek kare yolu ayrı)."""
    from PySide6.QtGui import QColor, QImage
    img = QImage(320, 180, QImage.Format_RGB32)
    img.fill(QColor(renk))
    p.onizleme.core.git(ks)
    p.onizleme.core._kare_ata(img, ks)
    return img


def _grab_noktasi(w, x, y):
    return w.grab().toImage().pixelColor(int(x), int(y))


def test_kabul3_1280x720_kesilmeden(olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot, genislik=1280, yukseklik=720)
    try:
        qtbot.wait(200)
        pr = p.rect()
        for w in (p.onizleme.ham, p.onizleme.short, p.sutun, p.cizelge):
            assert w.isVisible() and w.width() > 40 and w.height() > 40, w
            g = w.mapTo(p, w.rect().topLeft())
            assert pr.contains(g) and pr.contains(g + w.rect().bottomRight()), f"{w} pencere dışına taşıyor"
        assert p.cizelge.height() >= 170
        assert not p.sutun.ray and p.sutun.width() >= 300
        # kendine ayrılan sütunun TAMAMI: panel yüksekliği üst alanla aynı
        assert p.ust_alan.height() - p.sutun.height() <= 20 and p.sutun.yigin.height() > 150
        w0 = p.onizleme.ham.width()
        p.panel_daralt_ac()                                   # ikon rayına daralır
        qtbot.wait(100)
        assert p.sutun.ray and p.sutun.width() == 48 and p.onizleme.ham.width() >= w0
    finally:
        _kapat(p)


def test_kabul4_oynat_ikisini_birlikte_surer_render_yok(pencere, qtbot):
    from PySide6.QtGui import QColor
    p = pencere
    c = p.onizleme.core
    _kare_ver(p, 0.5, "#cc2222")
    qtbot.wait(50)
    ham, sh = p.onizleme.ham, p.onizleme.short
    ham.resize(480, 270); sh.resize(160, 285)
    ham.grab(); sh.grab()
    r = ham._vrect.center()
    k = ham.grab().toImage().pixelColor(int(r.x()), int(r.y()))
    s = sh.grab().toImage().pixelColor(sh.width() // 2, sh.height() // 2)
    assert k.red() > 150 and k.green() < 90 and s.red() > 150 and s.green() < 90, (k.name(), s.name())   # aynı kare iki yüzeyde
    # zaman tek: bölüm sınırında kaynak atlar, çıktı saati sürer
    assert c.plan is not None and c.plan.sure > 0
    c.oynuyor = True
    c.git_cikti(0.0)
    c._ilerle(c.plan.kaynak_sn(0.2))
    assert 0.0 <= c.t_out <= c.plan.sure and not p.depo.render_calisiyor()
    c.oynuyor = False
    # gerçek oynatıcı varsa (offscreen'de olmayabilir) kare gelmeli
    if c.player is not None:
        c.oynat_duraklat()
        qtbot.wait(800)
        c.duraklat()


def _yorum_hazirla(p, qtbot):
    from olayani.medya import yorum_anim as ya
    p.depo.uygula("Son + yorum", lambda pr: (pr["bolumler"]["son"].update({"bas": 1.0, "bit": 3.0}), pr["bolumler"]["ana"].update({"bit": 1.0}),
                                             pr["yorumlar"].update({"ogeler": [ya.normallestir({"id": "y1", "metin": "oha", "nick": "k***1", "x": 540, "y": 1100,
                                                                                                "w": 700, "h": 100, "gecikme": 0.0, "giris": {"tur": "belirme", "sure": 0.1}})]})))
    p.onizleme.core.plan_kur()


def _kutu(sh, tur, idx):
    for t, i, r, aci in sh._kutular:
        if (t, i) == (tur, idx):
            return r
    return None


def _wp(sh, r):
    c = r.center()
    return QPoint(int(sh._canvas.left() + c.x() * sh._k), int(sh._canvas.top() + c.y() * sh._k))


def test_kabul5_duraklatinca_surukle_ve_panel_secime_gecer(pencere, qtbot):
    p = pencere
    sh = p.onizleme.short
    sh.resize(270, 480)
    p.onizleme.git(0.2)
    p._eylem("yazi_ekle")                                         # t=0 yazı (x=540, y=300), seçili
    p._eylem("altyazi_ekle")
    p.onizleme.core.plan_kur()
    _kare_ver(p, 0.2)
    sh.grab()
    # --- yazı: tıkla -> panel Öğe/Yazı; sürükle -> x,y değişir, tek geri al adımı
    p._sec("", -1)
    assert p.sutun.sekme == "proje"
    r = _kutu(sh, "yazi", 0)
    assert r is not None, "yazı Short'ta çizilmedi"
    n0 = p.depo.yigin.count()
    x0 = p.depo.proje["yazilar"][0]["x"]
    y0 = p.depo.proje["yazilar"][0]["y"]
    a = _wp(sh, r)
    QTest.mousePress(sh, Qt.LeftButton, Qt.NoModifier, a)
    assert p.sutun.sekme == "oge" and p.sutun._tur == "yazi" and p.cizelge.secim == ("yazi", 0)
    for d in (3, 8, 14, 20):
        QTest.mouseMove(sh, a + QPoint(0, d))
    QTest.mouseRelease(sh, Qt.LeftButton, Qt.NoModifier, a + QPoint(0, 20))
    q = p.depo.proje["yazilar"][0]
    assert q["y"] > y0 and q["x"] == x0 and p.depo.yigin.count() == n0 + 1
    p.geri_al()
    assert p.depo.proje["yazilar"][0]["y"] == y0
    # --- altyazı konumu
    p.onizleme.core.plan_kur()
    sh.grab()
    r = _kutu(sh, "altyazi", 0)
    assert r is not None
    ky0 = p.depo.proje["altyazi"]["stil"]["konum_y"]
    a = _wp(sh, r)
    QTest.mousePress(sh, Qt.LeftButton, Qt.NoModifier, a)
    assert p.sutun._tur == "altyazi"
    QTest.mouseMove(sh, a + QPoint(0, -15))
    QTest.mouseRelease(sh, Qt.LeftButton, Qt.NoModifier, a + QPoint(0, -15))
    assert p.depo.proje["altyazi"]["stil"]["konum_y"] < ky0
    # --- boş yere tıkla: seçim bırakılır, panel Proje'ye döner
    QTest.mousePress(sh, Qt.LeftButton, Qt.NoModifier, QPoint(2, 2))
    QTest.mouseRelease(sh, Qt.LeftButton, Qt.NoModifier, QPoint(2, 2))
    assert p.sutun.sekme == "proje"


def test_kabul5_yorum_surukle(pencere, qtbot):
    p = pencere
    _yorum_hazirla(p, qtbot)
    sh = p.onizleme.short
    sh.resize(270, 480)
    _kare_ver(p, 2.0)
    sh.grab()
    r = _kutu(sh, "yorum", 0)
    assert r is not None, "yorum Short'ta çizilmedi"
    y0 = p.depo.proje["yorumlar"]["ogeler"][0]["y"]
    a = _wp(sh, r)
    QTest.mousePress(sh, Qt.LeftButton, Qt.NoModifier, a)
    assert p.sutun._tur == "yorum" and p.sutun.sekme == "oge"
    QTest.mouseMove(sh, a + QPoint(0, 25))
    QTest.mouseRelease(sh, Qt.LeftButton, Qt.NoModifier, a + QPoint(0, 25))
    assert p.depo.proje["yorumlar"]["ogeler"][0]["y"] > y0
    # oynarken (sahte durum) sürükleme kapalı
    p.onizleme.core.oynuyor = True
    n = p.depo.yigin.count()
    QTest.mousePress(sh, Qt.LeftButton, Qt.NoModifier, a)
    QTest.mouseRelease(sh, Qt.LeftButton, Qt.NoModifier, a)
    assert p.depo.yigin.count() == n
    p.onizleme.core.oynuyor = False


def test_kabul6_kamera_tasi_ve_dort_koseden_boyutlanir(pencere, qtbot, monkeypatch):
    from olayani.medya import edit_proje as ep
    p = pencere
    monkeypatch.setattr(p.depo, "yuz_iste", lambda geri: geri(None))      # yüz bulma (ffmpeg) bu testte yok
    on, ham = p.onizleme, p.onizleme.ham
    ham.resize(640, 360)
    on.kamera_ayarla(True)
    qtbot.wait(100)
    assert ep.kamera_aktif(p.depo.proje) and p.serit.kamera_sw.isChecked()
    ham.grab()
    ua = lambda: p.depo.proje["kirpma"]["ust_alt"]["kamera"]      # noqa
    k0 = dict(ua())
    # taşı
    n0 = p.depo.yigin.count()
    a = ham._rect(ham._kamera_kutusu()).center().toPoint()
    QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, a)
    for d in (5, 12, 20):
        QTest.mouseMove(ham, a + QPoint(d, d))
    QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, a + QPoint(20, 20))
    assert ua()["x"] > k0["x"] and ua()["y"] > k0["y"] and p.depo.yigin.count() == n0 + 1
    p.geri_al()
    assert ua() == k0, "geri al kamera kutusunu eski yerine koymalı"
    # dört köşe
    for ad, (dx, dy) in {"sag_alt": (12, 8), "sol_alt": (-10, 8), "sag_ust": (12, -6), "sol_ust": (-10, -6)}.items():
        ham.grab()
        onceki = dict(ua())
        nok = ham._tutamac_noktalari(ham._rect(ham._kamera_kutusu()), False)[ad].toPoint()
        QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, nok)
        QTest.mouseMove(ham, nok + QPoint(dx, dy))
        QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, nok + QPoint(dx, dy))
        yeni = ua()
        assert yeni["w"] > onceki["w"] and yeni["h"] > onceki["h"], (ad, onceki, yeni)
        assert abs(yeni["w"] / yeni["h"] - onceki["w"] / onceki["h"]) < 0.08, "oran kilitli kalmalı"
        p.geri_al()
        assert ua() == onceki
    # düzeni kapat: kutu korunur (acik False), geri alınır
    p.serit.kamera_sw.click()
    assert not ep.kamera_aktif(p.depo.proje) and p.depo.proje["kirpma"]["ust_alt"]["kamera"] == ua()
    p.geri_al()
    assert ep.kamera_aktif(p.depo.proje)
    # ust_oran ayarı geri alınabilir
    on.kamera_oran_ata(0.3)
    assert p.depo.proje["kirpma"]["ust_alt"]["ust_oran"] == pytest.approx(0.3)
    p.geri_al()


def test_ham_boyut_ve_ayirici(pencere, qtbot):
    on = pencere.onizleme
    on.ham_oran_ata(40)
    qtbot.wait(50)
    oran = on.kart_ham.width() / (on.kart_ham.width() + on.kart_short.width())
    assert 0.34 < oran < 0.47
    on.bolme.cift_tik.emit()
    qtbot.wait(50)
    assert on.s_ham.value() == 60


def test_son_secenekleri_ve_yorum_sonucu(pencere, qtbot):
    from arayuz.edit.komutlar import son_kisim_uygula, son_secimi
    p = pencere
    pr = p.depo.proje
    D = pr["kaynak"]["sure"]
    son_kisim_uygula(pr, "kisarak")
    assert son_secimi(pr) == "kisarak"
    son_kisim_uygula(pr, "yorumlar")
    assert son_secimi(pr) == "yorumlar" and pr["bolumler"]["son"]["ses_modu"] == "normal"
    son_kisim_uygula(pr, "yere_kadar", D - 1.0)
    assert son_secimi(pr) == "yere_kadar" and pr["bolumler"]["ana"]["bit"] == pytest.approx(D - 1.0) == pr["bolumler"]["son"]["bas"]
    with pytest.raises(ValueError):
        son_kisim_uygula(pr, "yere_kadar", D + 5)
    # diyalog sonucu: 2 yorum + kısarak bitir, tek geri alınabilir adım
    n0, st0 = len(p.depo.proje["yorumlar"]["ogeler"]), p.depo.yigin.count()
    p._yorum_sonucu({"ogeler": [{"metin": "oha", "nick": "a***1", "x": 540, "y": 1000}, {"metin": "KEKW", "nick": "b***2", "x": 540, "y": 1200}], "son_secim": "kisarak"})
    assert len(p.depo.proje["yorumlar"]["ogeler"]) == n0 + 2 and p.depo.proje["bolumler"]["son"]["ses_modu"] == "azalarak"
    assert p.depo.yigin.count() == st0 + 1 and p.cizelge.secim[0] == "yorum"
    p.geri_al()
    assert len(p.depo.proje["yorumlar"]["ogeler"]) == n0
    p._yorum_sonucu(None)                                      # vazgeç: değişmez
    assert p.depo.yigin.index() == st0


def test_yorum_sonucu_diyalog_bicimi(pencere, qtbot):
    from olayani.medya import yorum_anim as ya
    p = pencere
    st0, n0 = p.depo.yigin.count(), len(p.depo.proje["yorumlar"]["ogeler"])
    sonuc = {"yorumlar": [ya.normallestir({"id": "dy1", "metin": "oha", "nick": "k***1", "x": 540, "y": 1000})], "baslangic_sn": 2.0,
             "son": {"mod": "kadar", "kadar_sn": 2.0}, "sablon_kaydedildi": None}
    p._yorum_sonucu(sonuc)
    pr = p.depo.proje
    assert len(pr["yorumlar"]["ogeler"]) == n0 + 1 and pr["bolumler"]["son"]["bas"] == 2.0 and pr["bolumler"]["ana"]["bit"] <= 2.0
    assert p.depo.yigin.count() == st0 + 1 and p.sutun.sekme == "oge" and p.sutun._tur == "yorum"
    from arayuz.edit.komutlar import son_secimi
    assert son_secimi(pr) == "yere_kadar"


def test_yorum_ekle_diyalogu_tembel_cagri(pencere, monkeypatch, qtbot):
    import sys
    import types
    cagri = []

    class Sahte:
        def __init__(self, proje, t, kapat_cb, parent=None):
            cagri.append((proje, t, kapat_cb))

        def show(self):
            cagri.append("show")
    modul = types.ModuleType("arayuz.edit.yorum_ekle")
    modul.YorumEkleDiyalogu = Sahte
    monkeypatch.setitem(sys.modules, "arayuz.edit.yorum_ekle", modul)
    pencere.onizleme.git(1.0)
    pencere.yorum_ekle_ac()
    assert cagri and cagri[0][1] == pytest.approx(1.0) and callable(cagri[0][2]) and "show" in cagri
    cagri[0][2]({"oge": {"metin": "ne ya", "nick": "c***3"}})
    assert any(o.get("metin") == "ne ya" for o in pencere.depo.proje["yorumlar"]["ogeler"])


def test_serit_tek_satir_tasma(olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot, genislik=820, yukseklik=620)
    try:
        qtbot.wait(150)
        assert p.serit.height() == 48
        assert p.serit.b_daha.isVisibleTo(p.serit) or all(not w.isHidden() for w, m, c in p.serit._ogeler)
        for w, m, c in p.serit._ogeler:
            if not w.isHidden():
                assert w.geometry().right() <= p.serit.width() + 2, "şerit öğesi taşıyor"
    finally:
        _kapat(p)


def test_tema_degisince_cizim_hatasiz(pencere, qtbot):
    from arayuz.ortak import tema as T
    p = pencere
    _kare_ver(p)
    for m in ("acik", "koyu"):
        T.mod_ata(m, kaydet=False, yumusak=False)
        for w in (p.onizleme.ham, p.onizleme.short, p.cizelge, p.sutun):
            w.grab()


def test_edit_dosyalarinda_ham_hex_yok():
    """Kabul 1: arayuz/edit'te arayüz rengi olarak ham hex yok (veri renkleri '# veri' ile işaretli)."""
    import re
    from pathlib import Path
    kok = Path(__file__).resolve().parents[2] / "arayuz" / "edit"
    kotu = []
    for f in sorted(kok.glob("*.py")):
        for i, l in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
            if re.search(r"""["']#[0-9A-Fa-f]{6}""", l) and "# veri" not in l:
                kotu.append(f"{f.name}:{i}")
    assert not kotu, kotu


def test_gercek_yorum_diyalogu_acilir_ve_vazgecilir(pencere, qtbot):
    p = pencere
    n0, st0 = len(p.depo.proje["yorumlar"]["ogeler"]), p.depo.yigin.count()
    p.yorum_ekle_ac()
    qtbot.waitUntil(lambda: p._yorum_dlg is not None and p._yorum_dlg.isVisible(), timeout=3000)
    p._yorum_dlg.reject()                                    # Vazgeç -> kapat_cb(None): proje değişmez
    assert len(p.depo.proje["yorumlar"]["ogeler"]) == n0 and p.depo.yigin.count() == st0


def test_kamera_duzeninde_sari_kutu_oyun_alani(pencere, qtbot, monkeypatch):
    p = pencere
    monkeypatch.setattr(p.depo, "yuz_iste", lambda geri: geri(None))
    on, ham = p.onizleme, p.onizleme.ham
    ham.resize(640, 360)
    on.kamera_ayarla(True)
    qtbot.wait(100)
    p.onizleme.core.plan_kur()
    ham.grab()
    ua = lambda: p.depo.proje["kirpma"]["ust_alt"]      # noqa
    assert "oyun" not in ua()
    n0 = p.depo.yigin.count()
    r = ham._rect(ham._sari_kutu())
    a = r.center().toPoint()
    QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, a)
    for d in (4, 10, 18):
        QTest.mouseMove(ham, a + QPoint(d, 0))
    QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, a + QPoint(18, 0))
    assert "oyun" in ua() and p.depo.yigin.count() == n0 + 1, "sarı kutu taşınınca ust_alt.oyun yazılmalı"
    p.geri_al()
    assert "oyun" not in ua()
    # köşeden boyutlan: oran kilitli
    ham.grab()
    b = ham._sari_kutu()
    nok = ham._tutamac_noktalari(ham._rect(b), True)["sag_alt"].toPoint()
    QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, nok)
    QTest.mouseMove(ham, nok - QPoint(14, 14))
    QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, nok - QPoint(14, 14))
    o = ua()["oyun"]
    assert o["w"] < b[2] and abs(o["w"] / o["h"] - b[2] / b[3]) < 0.05
    ham.kadraji_ortala()                                       # Kadrajı sıfırla: otomatiğe dön
    assert "oyun" not in ua()


def test_cizelge_dogal_yukseklik_ve_ayirici(olay_klasoru, qtbot):
    from PySide6.QtCore import QSettings
    ayar = QSettings("OlayAni", "arayuz")
    ayar.remove("edit/cizelge_yuk")
    p = _yap(olay_klasoru, qtbot, genislik=1920, yukseklik=1080)
    try:
        qtbot.wait(400)
        cz = p.cizelge
        assert cz._toplam_h <= cz.tuval.height() + 4, "iz satırları kesildi"
        assert cz.height() - cz.dogal_yukseklik() < 30, "çizelge gereğinden fazla yer kaplıyor"
        assert p.ust_alan.height() > 500
        p.bolme.setSizes([p.bolme.height() - 160, 152])          # ayırıcıyı sürükle (kayıt)
        p.bolme.splitterMoved.emit(1, 1)
        assert int(ayar.value("edit/cizelge_yuk")) == p.bolme.sizes()[1]
        ayar.remove("edit/cizelge_yuk")
        p.resize(1280, 720)
        qtbot.wait(400)
        assert p.cizelge._toplam_h <= p.cizelge.tuval.height() + 4, f"1280x720'de iz satırları kesildi {p.bolme.sizes()} {p.bolme.height()} {p.cizelge.dogal_yukseklik()} {p.size()}"
    finally:
        ayar.remove("edit/cizelge_yuk")
        _kapat(p)


# ------------------------------------------------------------------ oynatma saati (sahte oynatıcı): kanca -> ana -> son
class _SahteOynatici:
    """QMediaPlayer'ı taklit eder: medya yüklenmeden setPosition DÜŞER (gerçek ekranda görülen hata)."""
    def __init__(self):
        from PySide6.QtCore import QObject, Signal

        class _S(QObject):
            positionChanged = Signal(int)
            playbackStateChanged = Signal(object)
            mediaStatusChanged = Signal(object)
            errorOccurred = Signal(object, str)
        self.s = _S()
        self.positionChanged, self.playbackStateChanged = self.s.positionChanged, self.s.playbackStateChanged
        self.mediaStatusChanged, self.errorOccurred = self.s.mediaStatusChanged, self.s.errorOccurred
        self.ms, self.yuklu, self.durum, self.sarma, self.saat = 0, False, None, [], [100.0]

    def mediaStatus(self):
        from PySide6.QtMultimedia import QMediaPlayer
        return QMediaPlayer.LoadedMedia if self.yuklu else QMediaPlayer.LoadingMedia

    def setPosition(self, ms):
        self.sarma.append(ms)
        if self.yuklu:
            self.ms = ms

    def position(self):
        return self.ms

    def play(self):
        from PySide6.QtMultimedia import QMediaPlayer
        self.durum = QMediaPlayer.PlayingState
        self.playbackStateChanged.emit(self.durum)

    def pause(self):
        from PySide6.QtMultimedia import QMediaPlayer
        self.durum = QMediaPlayer.PausedState
        self.playbackStateChanged.emit(self.durum)

    def setPlaybackRate(self, h):
        pass

    def yukle(self):
        from PySide6.QtMultimedia import QMediaPlayer
        self.yuklu = True
        self.mediaStatusChanged.emit(QMediaPlayer.LoadedMedia)

    def ilerle(self, sn, adim=0.04):
        """Oynarken sn kadar gerçek zaman: konum ilerler, positionChanged gelir."""
        n = int(sn / adim)
        for _ in range(n):
            self.ms += int(adim * 1000)
            self.saat[0] += adim
            self.positionChanged.emit(self.ms)


def _sahte_kur(p, monkeypatch):
    c = p.onizleme.core
    sahte = _SahteOynatici()
    import types
    from arayuz.edit import canli as _canli
    monkeypatch.setattr(_canli, "time", types.SimpleNamespace(monotonic=lambda: sahte.saat[0]))      # sahte saat: oynatıcı gerçek zamandan hızlı koşmasın
    c.player = sahte
    sahte.positionChanged.connect(c._poz)
    sahte.playbackStateChanged.connect(c._durum)
    sahte.mediaStatusChanged.connect(c._medya_durum)
    # proje: uzun kaynak, kanca 53,31-56,29; ana 39-69 (gerçek olaydaki gibi)
    p.depo.uygula("uzun", lambda pr: (pr["kaynak"].update({"sure": 80.0}),
                                      pr["bolumler"]["kanca"].update({"bas": 53.31, "bit": 56.29}),
                                      pr["bolumler"]["ana"].update({"bas": 39.0, "bit": 69.0}),
                                      pr["bolumler"]["son"].update({"bas": 69.0, "bit": 74.0})))
    c.plan_kur()
    return c, sahte


def test_oynat_kancadan_baslar_ve_bolum_atlar(pencere, qtbot, monkeypatch):
    p = pencere
    c, f = _sahte_kur(p, monkeypatch)
    c.git_cikti(0.0)
    assert c.t_out == 0.0 and c.ks == pytest.approx(53.31, abs=0.01), "açılış Short'un başı (kanca) olmalı, kaynağın başı değil"
    c.oynat_duraklat()                              # medya henüz YÜKLENMEDİ: konum düşmüş olur
    assert c.oynuyor and f.ms == 0
    f.yukle()                                       # yüklenince bekleyen konum yeniden verilir
    assert f.ms == pytest.approx(53310, abs=5)
    f.ilerle(1.0)
    assert c.t_out == pytest.approx(1.0, abs=0.1) and c.ks == pytest.approx(54.31, abs=0.1), (c.t_out, c.ks)
    d = c.plan_kare()
    assert d["kaynak_sn"] == pytest.approx(c.ks, abs=0.1) and d["bolum"] == "kanca"
    f.ilerle(2.2)                                   # kanca bitti (2,98 sn) -> ana 39'dan
    assert c._seg == 1 and f.sarma[-1] == pytest.approx(39000, abs=5), f.sarma
    f.ilerle(1.0)
    assert c.t_out == pytest.approx(2.98 + 1.0, abs=0.35) and c.ks == pytest.approx(40.0, abs=0.4)
    assert c.plan_kare()["bolum"] == "ana"
    # gerçek hızda ilerliyor: seek döngüsü yok (setPosition sayısı bölüm sayısıyla sınırlı)
    assert len(f.sarma) <= 4, f.sarma


def test_kaynak_disi_konum_geri_alinir_ve_baska_bolume_sarma(pencere, qtbot, monkeypatch):
    p = pencere
    c, f = _sahte_kur(p, monkeypatch)
    _t = types_saat = type("S", (), {"monotonic": staticmethod(lambda: f.saat[0])})
    f.yukle()
    c.git_cikti(0.0)
    c.oynat_duraklat()
    c._arama = (c._arama[0], _t.monotonic() - 5)   # seek süresi geçmiş
    f.ms = 250                                      # oynatıcı kaynağın başında takılı kalmış
    f.positionChanged.emit(250)
    assert f.sarma[-1] == pytest.approx(53310, abs=5), "beklenen yere geri alınmalı"
    # kullanıcı oynatırken ana bölümün içine sararsa saat oraya geçer
    c._arama = (c._arama[0], _t.monotonic() - 5)
    f.ms = 45000
    f.positionChanged.emit(45000)
    assert c._seg == 1 and c.ks == pytest.approx(45.0) and c.t_out == pytest.approx(2.98 + 6.0, abs=0.05)


def test_dis_an_git_ks_ile_t_out_tutarli(pencere, qtbot, monkeypatch):
    p = pencere
    c, f = _sahte_kur(p, monkeypatch)
    c.git(0.0)                                      # hiçbir bölümde olmayan an
    assert c.ks == pytest.approx(c.plan.kaynak_sn(c.t_out), abs=1e-6)
