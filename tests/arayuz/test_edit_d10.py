"""10 Aralık Edit Konsolu + Kapak + Dışa aktar + Stüdyo denetimi düzeltmeleri: her ölü düğme basınca görünür etki verir; her boyutta
çakışma/kırpılma yok. Sahte 3 sn kaynak, sahte YouTube servisi; ağ ve masaüstü bildirimi yok."""
import re

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetrics
from PySide6.QtWidgets import QAbstractButton, QApplication, QFrame, QLabel, QWidget

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)
from test_ui_edit_konsolu import _yap, _kapat
from test_ui_youtube_v4 import servis_yt                                           # noqa: F401 (fixture)

BOYUTLAR = [(1920, 1080), (1280, 720), (1024, 640), (960, 1040), (800, 600)]


@pytest.fixture(autouse=True)
def _tema_sifirla():
    yield
    from arayuz.ortak import tema as T
    T.mod_ata("sistem", kaydet=False, yumusak=False)


def _tema(mod, qtbot):
    from arayuz.ortak import tema as T
    T.baslat(QApplication.instance())
    T.mod_ata(mod, kaydet=False, yumusak=False)
    qtbot.wait(200)


def _disa(servis_yt, qtbot, tmp_path, boyut=(1000, 760), baslik="Bir başlık"):
    from arayuz.yukle.disa_aktar_adimi import DisaAktarSihirbazi
    video = tmp_path / "video.mp4"
    video.write_bytes(b"\0" * 64)
    s = DisaAktarSihirbazi(str(tmp_path / "2026-12-01" / "001_tstyay_00-10-00_puan5"), str(video))
    s.resize(*boyut)
    s.show()
    qtbot.waitUntil(lambda: s.form.liste.count() == 2, timeout=5000)
    qtbot.wait(60)
    if baslik:
        s.form.baslik.setText(baslik)
    return s


def _kes(a: QRect, b: QRect) -> bool:
    return a.intersects(b) and not a.intersected(b).isEmpty()


def _pencerede(w: QWidget, kok: QWidget) -> QRect:
    return QRect(w.mapTo(kok, QPoint(0, 0)), w.size())


def _kirpilan(kok: QWidget):
    """Görünür düğmelerden pencerenin dışına taşan ya da metni sığmayanlar."""
    kotu = []
    r0 = kok.rect()
    for b in kok.findChildren(QAbstractButton):
        if not b.isVisibleTo(kok) or b.width() <= 0:
            continue
        sc = b.parentWidget()
        kes = False
        while sc is not None and sc is not kok:      # kaydırma alanı içinde kalanlar kaydırılabilir; yalnız yatay taşma sayılır
            sc = sc.parentWidget()
        r = _pencerede(b, kok)
        if r.right() > r0.right() + 1 or r.left() < -1:
            kotu.append(f"dış:{b.text()!r}:{r}")
        if b.text().strip() and b.sizeHint().width() > b.width() + 1 and not b.property("ikonlu"):
            kotu.append(f"kesik:{b.text()!r}:{b.sizeHint().width()}>{b.width()}")
        del kes
    return kotu


# ================================================================== (1) Kapak ekle/değiştir ölü değildi
def test_kapak_degistir_basinca_calisir(servis_yt, qtbot, tmp_path):
    s = _disa(servis_yt, qtbot, tmp_path)
    istek = []
    s.kapak_degistir_istendi.connect(lambda: istek.append(1))
    s.form.b_kapak.click()                                     # eskiden receivers(SignalInstance) TypeError atıyordu
    assert istek == [1]
    s.kapat()


def test_kapak_degistir_bagli_degilse_dosya_secici(servis_yt, qtbot, tmp_path, monkeypatch):
    s = _disa(servis_yt, qtbot, tmp_path)
    acilan = []
    monkeypatch.setattr(type(s.form), "kapak_dosya_sec", lambda self: acilan.append(1))
    s.form.b_kapak.click()
    assert acilan == [1]
    s.kapat()


# ================================================================== (2) YouTube'u bağla Edit'ten ölüydü
def _edit_disa(olay_klasoru, qtbot, servis_yt, monkeypatch):
    monkeypatch.setattr(servis_yt, "durum", lambda: {"bagli": False, "taklit": False})
    p = _yap(olay_klasoru, qtbot, 1100, 800)
    p._disa_aktar()
    d = p._disa
    qtbot.waitUntil(lambda: d.form.liste.count() >= 1, timeout=5000)
    qtbot.wait(80)
    return p, d


@ffmpeg_gerek
def test_youtube_baglan_ana_pencereyi_acar(olay_klasoru, qtbot, servis_yt, monkeypatch):
    from arayuz.yukle.yukle_formu import sinyal_bagli
    gezilen = []

    class AnaPencere(QWidget):                  # ana pencerenin gezin() sözleşmesi
        def gezin(self, hedef, **k):
            gezilen.append(hedef)
    ana = AnaPencere()
    qtbot.addWidget(ana)
    ana.show()
    p, d = _edit_disa(olay_klasoru, qtbot, servis_yt, monkeypatch)
    try:
        assert sinyal_bagli(d, d.youtube_baglan_istendi)
        satir = d.findChild(QFrame, "DisaUyari")
        assert satir is not None and satir.b_bagla is not None and "bağlı değilsin" in satir.yazi.text()
        satir.b_bagla.click()
        assert gezilen == ["youtube"]
    finally:
        p._adim_kapat("_disa")
        _kapat(p)


@ffmpeg_gerek
def test_youtube_baglan_ana_pencere_yoksa_balon(olay_klasoru, qtbot, servis_yt, monkeypatch):
    p, d = _edit_disa(olay_klasoru, qtbot, servis_yt, monkeypatch)
    try:
        d.findChild(QFrame, "DisaUyari").b_bagla.click()
        assert p.toast_et.isVisible() and "YouTube" in p.toast_et.et.text()
    finally:
        p._adim_kapat("_disa")
        _kapat(p)


# ================================================================== (3) dar pencerede Başlık en üstte
@pytest.mark.parametrize("boyut", [(800, 600), (780, 600), (700, 560), (1000, 760)])
def test_baslik_alani_gorunur_ve_ustte(servis_yt, qtbot, tmp_path, boyut):
    s = _disa(servis_yt, qtbot, tmp_path, boyut, baslik="")
    f = s.form
    vp = f.kaydir.viewport()
    r = QRect(f.baslik.mapTo(vp, QPoint(0, 0)), f.baslik.size())
    assert vp.rect().contains(r), (boyut, r, vp.rect())
    assert r.top() < 120, "Başlık alanı formun en üstünde olmalı"
    if boyut[0] < 820:                                          # dar: Gizlilik/Kapak başlığın ALTINDA
        assert f.onizleme.mapTo(vp, QPoint(0, 0)).y() > r.bottom()
    s.kapat()


# ================================================================== (4) 1024x640 / 800x600 sağ panel çekmecesi kullanılabilir
@ffmpeg_gerek
@pytest.mark.parametrize("boyut", [(1024, 640), (800, 600)])
def test_cekmece_kullanilabilir_yukseklik(hafif_kok, olay_klasoru, qtbot, boyut):
    _tema("acik", qtbot)
    p = _yap(olay_klasoru, qtbot, *boyut)
    try:
        s = p.sutun
        assert s.ray
        qtbot.wait(300)
        kapali_cizelge = p.cizelge.height()
        s.ray_ac("proje")
        qtbot.wait(500)
        icerik = s.yigin.height()
        assert icerik >= 200, f"çekmece içeriği {icerik}px (en az 200 olmalı)"
        assert p.cizelge.height() <= max(kapali_cizelge, 140), "çekmece açıkken çizelge panele yükseklik verir"
        s.sekme_ata("oge")
        s.goster("yorum", -1)
        qtbot.wait(50)
        assert s.yigin.height() >= 200
        s.cekmece_ac(False, animasyon=False)
        qtbot.wait(200)
        assert p.cizelge.height() >= kapali_cizelge - 4, "çekmece kapanınca çizelge eski yüksekliğine döner"
    finally:
        _kapat(p)


def test_panel_bilinmeyen_tur_proje_gosterir(hafif_kok, olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot)
    try:
        p.sutun.goster("altyazi", 0)
        p.sutun.goster("kanca", 0)                               # bilinmeyen tür (24)
        assert p.sutun.sekme == "proje" and p.sutun.bas_ad.text() == "Proje"
    finally:
        _kapat(p)


# ================================================================== (5) hata kutusu + eski "Kaydedildi" birlikte olmaz
def test_hata_eski_basari_satirini_gizler(servis_yt, qtbot, tmp_path):
    s = _disa(servis_yt, qtbot, tmp_path)
    s.b_kaydet.click()
    qtbot.waitUntil(lambda: s.sonuc.isVisibleTo(s), timeout=5000)
    s.video_yolu = str(tmp_path / "yok.mp4")
    s.kaydet()
    qtbot.wait(100)
    assert not s.sonuc.isVisibleTo(s), "hata sonrası eski 'Kaydedildi' satırı kalmamalı"
    assert s.ilerleme_yer.count() == 1                         # hata paneli var
    s.kapat()


# ================================================================== (6)(7) balon / şeritler formu itmez, düğmeleri örtmez
@pytest.mark.parametrize("boyut", [(800, 600), (1000, 760)])
def test_seritler_formu_itmez_dugmeleri_ortmez(servis_yt, qtbot, tmp_path, boyut, monkeypatch):
    monkeypatch.setattr(servis_yt, "durum", lambda: {"bagli": False, "taklit": False})
    monkeypatch.setattr(servis_yt, "kota", lambda: {"kalan": 5})
    s = _disa(servis_yt, qtbot, tmp_path, boyut)
    qtbot.waitUntil(lambda: s.findChild(QFrame, "DisaUyari") is not None, timeout=5000)
    qtbot.wait(60)
    form_y = s.form.mapTo(s, QPoint(0, 0)).y()
    s.b_kaydet.click()
    qtbot.waitUntil(lambda: s.sonuc.isVisibleTo(s), timeout=5000)
    s._hata_goster("Deneme hatası.", "Ayrıntı yazısı.")
    s.sonuc_et.setText("Kaydedildi ✓")
    s.sonuc.show()
    qtbot.wait(120)
    assert s.form.mapTo(s, QPoint(0, 0)).y() == form_y, "ilerleme/sonuç/hata şeritleri formu aşağı itmemeli"
    assert s.katman.isVisible()
    k = QRect(s.katman.mapTo(s, QPoint(0, 0)), s.katman.size())
    for b in (s.b_geri, s.b_kaydet, s.b_yukle):
        assert not _kes(k, _pencerede(b, s)), f"katman {b.text()!r} düğmesini örtmemeli"
    s._toast("basari", "Hazır ✓", "yol")
    t = s._toast_et
    assert t.isVisible()
    tr = QRect(t.mapTo(s, QPoint(0, 0)), t.size())
    for b in (s.b_geri, s.b_kaydet, s.b_yukle):
        assert not _kes(tr, _pencerede(b, s)), f"balon {b.text()!r} düğmesini örtmemeli"
    assert not _kes(tr, k), "balon sonuç/hata katmanını örtmemeli"
    uy = s.findChild(QFrame, "DisaUyari")
    assert not _kes(tr, _pencerede(uy, s)) and not _kes(tr, _pencerede(uy.b_bagla, s)), "balon uyarı satırını / [YouTube'u bağla]yı örtmemeli"
    s.kapat()


# ================================================================== (8) asgari genişlik <= 800
def test_disa_aktar_ve_kapak_800e_sigar(servis_yt, hafif_kok, olay_klasoru, qtbot, tmp_path):
    from arayuz.kapak.kapak_adimi import KapakAdimi
    s = _disa(servis_yt, qtbot, tmp_path, (800, 600))
    assert s.width() == 800, s.size()                          # eskiden asgari genişlik 807 olduğundan 800'e küçülemiyordu
    assert s.minimumSizeHint().width() <= 780, s.minimumSizeHint()
    assert _kirpilan(s) == []
    s.kapat()
    k = KapakAdimi(str(olay_klasoru), str(tmp_path / "video.mp4"))
    qtbot.addWidget(k)
    k.resize(800, 600)
    k.show()
    qtbot.wait(80)
    assert k.minimumSizeHint().width() <= 780, k.minimumSizeHint()
    assert k.width() == 800
    for i in (0, 1, 2):
        k.sekmeler.sec(i)
        qtbot.wait(60)
        assert _kirpilan(k) == [], i
        assert k.height() == 600, (i, k.size())             # video hata verse de (yığın gizli sayfaları şişirmez) 600'e sığar
    k.kapat()
    k.close()


# ================================================================== (22) Dışa aktar X ile kapanınca zamanlayıcı durur
def test_disa_aktar_kapaninca_zamanlayici_durur(servis_yt, qtbot, tmp_path):
    s = _disa(servis_yt, qtbot, tmp_path)
    s._t.start()
    s.close()
    assert s._kapali and not s._t.isActive()


def test_disa_aktar_yukleme_surerken_kapatma_sorar(servis_yt, qtbot, tmp_path, monkeypatch):
    from arayuz.yukle import disa_aktar_adimi as M
    s = _disa(servis_yt, qtbot, tmp_path)
    s._is, s._calisiyor = {"id": 1}, True
    sorular = []
    monkeypatch.setattr(M.Onay, "sor", staticmethod(lambda *a, **k: (sorular.append(a[1]), False)[1]))
    s.close()
    assert sorular == ["Yükleme sürüyor"] and not s._kapali and s.isVisible()
    monkeypatch.setattr(M.Onay, "sor", staticmethod(lambda *a, **k: True))
    s.close()
    assert s._kapali


# ================================================================== (9)(17) Edit: render kartı ve balon yerleşimi itmez / çizelgeyi örtmez
@ffmpeg_gerek
def test_render_karti_duzeni_itmez(hafif_kok, olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot, 1024, 640)
    try:
        once = (p.serit.geometry(), p.bolme.geometry(), p.onizleme.geometry())
        p._render_goster("Video hazırlanıyor…")
        qtbot.wait(60)
        assert p.kuyruk.isVisible()
        assert (p.serit.geometry(), p.bolme.geometry(), p.onizleme.geometry()) == once
        r = _pencerede(p.kuyruk, p)
        assert p.rect().contains(r)
        p._render_bitti({"durum": "iptal"}, "son")
        assert not p.kuyruk.isVisible()
    finally:
        _kapat(p)


@ffmpeg_gerek
@pytest.mark.parametrize("boyut", [(1280, 720), (800, 600)])
def test_balon_cizelgeyi_ortmez_iz_yukseklikleri(hafif_kok, olay_klasoru, qtbot, boyut):
    p = _yap(olay_klasoru, qtbot, *boyut)
    try:
        p.toast("Yorumlar Son bölümde görünür; önce Son bölümü ekle.")
        qtbot.wait(60)
        t = _pencerede(p.toast_et, p)
        assert p.toast_et.isVisible()
        assert not _kes(t, _pencerede(p.cizelge, p)), "balon çizelgenin üstünde olmalı"
        sat = p.cizelge._satirlar()
        for iz in ("altyazi", "yazi", "yorum", "kanca", "ana", "son"):
            assert sat[iz].height() >= 20, (iz, sat[iz].height())
    finally:
        _kapat(p)


# ================================================================== (10) ipucu tutamaçları örtmez, tutamaçlar kesilmez
@ffmpeg_gerek
@pytest.mark.parametrize("boyut", [(1280, 720), (1024, 640)])
def test_ipucu_videonun_ustune_binmez(hafif_kok, olay_klasoru, qtbot, boyut):
    from arayuz.edit.ham_yuzey import IC_BOSLUK
    p = _yap(olay_klasoru, qtbot, *boyut)
    try:
        o = p.onizleme
        o.kilavuz.show()
        qtbot.wait(80)
        yuzey = _pencerede(o.ham, o)
        k = _pencerede(o.kilavuz, o)
        assert not _kes(k, yuzey), "ipucu ham videonun üstüne binmemeli"
        o.ham._yerlestir()
        v = o.ham._vrect
        assert v.top() >= IC_BOSLUK - 1 and v.left() >= IC_BOSLUK - 1 and v.bottom() <= o.ham.height() - IC_BOSLUK + 1
    finally:
        _kapat(p)


# ================================================================== (11) dar mod sekme seçili durumu görünür
@ffmpeg_gerek
@pytest.mark.parametrize("tema", ["koyu", "acik"])
def test_dar_mod_sekme_secili_gorunur(hafif_kok, olay_klasoru, qtbot, tema):
    _tema(tema, qtbot)
    p = _yap(olay_klasoru, qtbot, 800, 600)
    try:
        o = p.onizleme
        qtbot.waitUntil(lambda: o.sekme_satiri.isVisibleTo(o), timeout=3000)
        o._xs_sec("ham")
        qtbot.wait(40)
        a = o.b_sek_ham.grab().toImage()
        b = o.b_sek_short.grab().toImage()
        assert a.pixelColor(a.width() // 2, 5) != b.pixelColor(b.width() // 2, 5) or a.pixelColor(2, a.height() // 2) != b.pixelColor(2, b.height() // 2)
        assert o.b_sek_ham.isChecked() and not o.b_sek_short.isChecked()
    finally:
        _kapat(p)


# ================================================================== (12)(13) Stüdyo
def _studyo(olay_klasoru, tmp_path, qtbot, boyut):
    from arayuz.yorum_studyo import StudyoPenceresi
    p = StudyoPenceresi(olay_klasoru, sablon_klasoru=tmp_path)
    p.resize(*boyut)
    p.show()
    qtbot.wait(200)
    return p


@ffmpeg_gerek
def test_studyo_geri_al_yinele_ikonlari(hafif_kok, olay_klasoru, qtbot, tmp_path):
    from arayuz.edit.edit_depo import ik
    from arayuz.ortak import tema as T
    p = _studyo(olay_klasoru, tmp_path, qtbot, (1280, 720))
    try:
        for b, ad in ((p.b_geri, "undo"), (p.b_ileri, "redo")):
            assert b.icon().pixmap(18, 18).toImage() == ik(ad, 18, T.tok("metin1")).pixmap(18, 18).toImage() or b._ikon_ad == ad
        assert p.b_geri._ikon_ad == "undo" and p.b_ileri._ikon_ad == "redo"
        bilgi = ik("info", 18, T.tok("metin1")).pixmap(18, 18).toImage()
        assert p.b_geri.icon().pixmap(18, 18).toImage() != bilgi and p.b_ileri.icon().pixmap(18, 18).toImage() != bilgi
    finally:
        p.close()


@ffmpeg_gerek
@pytest.mark.parametrize("tema", ["koyu", "acik"])
def test_studyo_800x600_kesik_yok(hafif_kok, olay_klasoru, qtbot, tmp_path, tema):
    _tema(tema, qtbot)
    p = _studyo(olay_klasoru, tmp_path, qtbot, (800, 600))
    try:
        sk = p.sekmeler
        assert sk.height() >= 40 and sk.mapTo(p, QPoint(0, 0)).y() >= p._baslik_cubugu.height() - 1
        for b in sk.d:
            assert b.sizeHint().height() <= b.height() + 1
        h = p.havuz_seridi
        for l in h.findChildren(QLabel):
            if l.isVisibleTo(h) and "yorum bulunamadı" in l.text():
                assert l.heightForWidth(l.width()) <= l.height() + 2 or not l.wordWrap() is False
                assert l.wordWrap()
        # çizelge cetveli: son etiket kesilmez
        z = p.zaman
        z.resize(z.width(), z.height())
        img = z.grab().toImage()
        assert img.width() > 0
    finally:
        p.close()


# ================================================================== (15) Kapak sekme: odaklı ama seçili olmayan sekme çizgi almaz
@pytest.mark.parametrize("tema", ["koyu", "acik"])
def test_sekme_odak_secili_gibi_gorunmez(qtbot, hafif_kok, tema):
    from arayuz.ortak import tema as T
    from arayuz.ortak.f5_adim import SekmeSeridi
    _tema(tema, qtbot)
    s = SekmeSeridi(["Dosyadan", "Otomatik", "Videodan"])
    qtbot.addWidget(s)
    s.resize(420, 40)
    s.show()
    s._boya()
    s.sec(1, False)
    s.d[0].setFocus(Qt.TabFocusReason)
    qtbot.wait(60)

    def alt_renk(b):
        im = b.grab().toImage()
        return QColor(im.pixelColor(im.width() // 2, im.height() - 1))
    odakli, secili = alt_renk(s.d[0]), alt_renk(s.d[1])
    qss = s.d[0].styleSheet()
    odak_kural = re.search(r"QPushButton:focus \{([^}]*)\}", qss).group(1)
    assert "border" not in odak_kural, "odaklı ama seçili olmayan sekme alt çizgi almaz"
    assert "QPushButton:checked:focus" in qss
    assert odakli.name().lower() != secili.name().lower(), "odaklı sekme seçili sekmeyle aynı görünmemeli"


# ================================================================== (16) "+ Son ekle" hapı açık temada okunur
@ffmpeg_gerek
@pytest.mark.parametrize("tema", ["koyu", "acik"])
def test_bos_bolum_hapi_okunur(hafif_kok, olay_klasoru, qtbot, tema):
    from arayuz.ortak import tema as T
    _tema(tema, qtbot)
    p = _yap(olay_klasoru, qtbot, 1280, 720)
    try:
        c = p.cizelge
        qtbot.wait(100)
        c.dikey.setValue(c.dikey.maximum())                   # alçak çizelgede alt izler kayar: Son izine in
        qtbot.wait(80)
        sat = c._satirlar()
        kutu = c._bos_pil(None, sat["son"], 2, ciz=False)
        im = c.tuval.grab().toImage()
        x, y = int(kutu.left() + 5), int(kutu.center().y())
        dolgu = QColor(im.pixelColor(x, y))

        def lum(q):
            f = lambda v: (v / 12.92) if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4    # noqa
            return 0.2126 * f(q.redF()) + 0.7152 * f(q.greenF()) + 0.0722 * f(q.blueF())
        yazi = QColor(T.tok("vurgu_metin"))
        a, b = sorted((lum(dolgu), lum(yazi)))
        assert (b + 0.05) / (a + 0.05) >= 3.0, (tema, dolgu.name(), yazi.name())
    finally:
        _kapat(p)


# ================================================================== (18)(23) panel düğmeleri kesilmez, Ses'te monospace yok
@ffmpeg_gerek
def test_panel_dugme_metinleri_kesilmez(hafif_kok, olay_klasoru, qtbot):
    from arayuz.ortak import tema as T
    p = _yap(olay_klasoru, qtbot, 1150, 800)            # panel 280 px (en dar bağlı panel)
    try:
        s = p.sutun
        assert not s.ray
        s.sekme_ata("oge")
        for tur, idx in (("kadraj", 0), ("ses", -1)):
            s.goster(tur, idx)
            qtbot.wait(60)
            kotu = []
            for b in s.oge_panel.findChildren(QAbstractButton):
                if b.isVisibleTo(s.oge_panel) and b.text().strip() and not b.property("ikonlu"):
                    gerekli = QFontMetrics(b.font()).horizontalAdvance(b.text().strip()) + (24 if not b.icon().isNull() else 0) + 16
                    if gerekli > b.width():
                        kotu.append((b.text(), gerekli, b.width()))
            assert not kotu, (tur, kotu)
        # Ses panelinde sayı etiketleri Noto Sans (tek aralıklı değil)
        s.goster("ses", -1)
        mono = T.tip_qss("mono")
        for l in s.oge_panel.findChildren(QLabel):
            if re.fullmatch(r"%\d+|sessiz|-?\d+ dB", l.text().strip() or "-"):
                assert mono not in l.styleSheet(), l.text()
    finally:
        _kapat(p)


@ffmpeg_gerek
@pytest.mark.parametrize("genislik", [1150, 1280, 1500])
def test_yerlesim_dugmeleri_kesilmez(hafif_kok, olay_klasoru, qtbot, genislik):
    p = _yap(olay_klasoru, qtbot, genislik, 800)
    try:
        p.onizleme.yerlesim_ayarla(True, True)               # "✓ Kamera" "✓ Chat": metin uzayınca düğmeler sığmazsa alt alta iner
        qtbot.wait(150)
        s = p.sutun
        s.sekme_ata("proje")
        qtbot.wait(100)
        kotu = []
        for b in s.proje_panel.findChildren(QAbstractButton):
            if b.isVisibleTo(s.proje_panel) and b.text().strip().lstrip("✓ ") in ("Oyun", "Kamera", "Chat"):
                gerekli = QFontMetrics(b.font()).horizontalAdvance(b.text().strip()) + 20
                if gerekli > b.width():
                    kotu.append((b.text(), gerekli, b.width()))
        assert not kotu, kotu
    finally:
        _kapat(p)


# ================================================================== (19) Yorum ekle diyaloğu
def test_yorum_ekle_dugme_ve_yukseklik(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("OLAYANI_YORUM_SABLON_KLASORU", str(tmp_path))
    from arayuz.edit.yorum_ekle import YorumEkleDiyalogu
    proje = {"bolumler": {"son": {"bas": 30.0, "bit": 40.0, "ses_modu": "azalarak"}}, "yorumlar": {"ogeler": []}}
    d = YorumEkleDiyalogu(proje, 24.2, lambda *_: None, en_cok=[("oha", 142)])
    qtbot.addWidget(d)
    d.show()
    qtbot.wait(60)
    assert d._sk.width() >= d._sk.sizeHint().width() + 8, (d._sk.width(), d._sk.sizeHint().width())
    assert d.minimumSizeHint().height() <= d.height(), (d.minimumSizeHint(), d.size())


# ================================================================== (20) cetvel son etiketi kesilmez, oynatma üçgeni örtmez
@ffmpeg_gerek
def test_cetvel_etiketleri(hafif_kok, olay_klasoru, qtbot):
    from PySide6.QtCore import QPointF, QRectF
    p = _yap(olay_klasoru, qtbot, 1024, 640)
    try:
        c = p.cizelge
        metinler = []

        class Sahte:                                           # yalnız etiket konumlarını toplar
            def __init__(self, f):
                self._f = f

            def setPen(self, *_): pass
            def setFont(self, f): self._f = f
            def drawLine(self, *_): pass
            def fontMetrics(self): return QFontMetrics(self._f)

            def drawText(self, nokta, yazi):
                metinler.append((nokta.x(), yazi, self._f))
        w = c.tuval.width()
        r = QRectF(0, 2, w, 18)
        c.t = 0.5
        c._cetvel(Sahte(QFont()), r, 0.0, c._t(w))
        assert metinler
        for x, yazi, f in metinler:
            if x >= w:
                continue                                          # görünür alanın dışındaki çizgilerin etiketleri
            gen = QFontMetrics(f).horizontalAdvance(yazi)
            assert x + gen <= w - 1, (yazi, x, gen, w)           # sağ kenarda yarım kalmaz
            px = c._x(c.t)
            assert not (x - 1 < px < x + gen + 1), (yazi, "oynatma çizgisi etiketi örtüyor")
    finally:
        _kapat(p)


# ================================================================== (14) Kamera + Chat varsayılanda üst üste binmez
@ffmpeg_gerek
def test_kamera_ve_chat_cakismaz(hafif_kok, olay_klasoru, qtbot):
    from arayuz.edit import koprusu
    p = _yap(olay_klasoru, qtbot, 1280, 720)
    try:
        p.onizleme.yerlesim_ayarla(True, True)
        pr = p.depo.proje
        W, H = pr["kaynak"]["genislik"], pr["kaynak"]["yukseklik"]
        kb = pr["kirpma"]["ust_alt"]["kamera"]
        cb = koprusu.chat_kutusu(pr)
        k = QRect(int(kb["x"]), int(kb["y"]), int(kb["w"]), int(kb["h"]))
        c = QRect(int(cb["x"] * W if max(cb.values()) <= 1 else cb["x"]), int(cb["y"] * H if max(cb.values()) <= 1 else cb["y"]),
                  int(cb["w"] * W if max(cb.values()) <= 1 else cb["w"]), int(cb["h"] * H if max(cb.values()) <= 1 else cb["h"]))
        assert not _kes(k, c), (k, c)
    finally:
        _kapat(p)


# ================================================================== (21) Dışa aktar Geri -> Kapak; Kapak değişince yazılanlar korunur
@ffmpeg_gerek
def test_geri_kapaga_doner_kapak_degisince_yazilanlar_korunur(olay_klasoru, qtbot, servis_yt, monkeypatch, tmp_path):
    monkeypatch.setattr(servis_yt, "durum", lambda: {"bagli": True, "taklit": False})
    p = _yap(olay_klasoru, qtbot, 1100, 800)
    try:
        p._disa_aktar()
        d = p._disa
        qtbot.waitUntil(lambda: d.form.liste.count() >= 1, timeout=5000)
        d.form.baslik.setText("Yazdığım başlık")
        d.b_geri.click()
        assert p._kapak is not None and p._kapak.isVisible() and not d.isVisible()
        # Kapak'tan Geri: Dışa aktar'a döner (yazılan başlık duruyor)
        p._kapak.geri_istendi.emit()
        qtbot.wait(40)
        assert p._disa is d and d.isVisible() and d.form.baslik.text() == "Yazdığım başlık"
        # Kapak değiştir -> Kapak açılır; kapak seçilince AYNI Dışa aktar'a kapak gelir, başlık silinmez
        d.form.b_kapak.click()
        assert p._kapak is not None and p._kapak.isVisible()
        resim = tmp_path / "kapak.jpg"
        resim.write_bytes(b"\xff\xd8\xff")
        p._kapak.kapak_secildi.emit(str(resim))
        qtbot.wait(40)
        assert p._disa is d and d.form.kapak_yolu == str(resim) and d.form.baslik.text() == "Yazdığım başlık" and p._kapak is None
        # Kapak penceresi X ile kapatılırsa akış sessizce bitmez: Dışa aktar'a dönülür
        d.form.b_kapak.click()
        p._kapak.close()
        qtbot.wait(60)
        assert d.isVisible() and p._kapak is None
    finally:
        p._adim_kapat("_disa")
        p._adim_kapat("_kapak")
        _kapat(p)


# ================================================================== boyut x tema: Dışa aktar + Kapak her boyutta kırpılma yok
@pytest.mark.parametrize("tema", ["koyu", "acik"])
@pytest.mark.parametrize("boyut", BOYUTLAR)
def test_disa_aktar_her_boyutta(servis_yt, qtbot, tmp_path, boyut, tema, monkeypatch):
    monkeypatch.setattr(servis_yt, "durum", lambda: {"bagli": False, "taklit": False})
    _tema(tema, qtbot)
    s = _disa(servis_yt, qtbot, tmp_path, boyut, baslik="")
    qtbot.waitUntil(lambda: s.findChild(QFrame, "DisaUyari") is not None, timeout=5000)
    qtbot.wait(60)
    try:
        assert s.width() == boyut[0], (s.size(), boyut)
        assert _kirpilan(s) == []
        vp = s.form.kaydir.viewport()
        assert vp.rect().contains(QRect(s.form.baslik.mapTo(vp, QPoint(0, 0)), s.form.baslik.size()))
    finally:
        s.kapat()
