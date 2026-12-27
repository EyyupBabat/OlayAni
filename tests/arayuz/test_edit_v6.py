"""Edit Konsolu 10 Aralık düzeltmeleri + yeni özellikler: kart/metin kesilmesi, sekme çizgisi, sayı kutusu okları, bitiş anı kutusu, kapatma sorusu düğmeleri,
her boyutta üst üste binmeme (şerit simgeleri, panel-önizleme), animasyon simgeleri, Oyun/Kamera/Chat yerleşimi, bölüm geri ekleme, ✦ AI düğmeleri.
Sahte 3 sn 320x180 kaynak; ağ yok; yapay zekâ işi sahte işlevle."""
import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)
from test_ui_edit_konsolu import _yap, _kapat

pytestmark = ffmpeg_gerek
BOYUTLAR = [(1920, 1080), (1280, 720), (1024, 640), (960, 1040), (800, 600)]


def _tema(m):
    from arayuz.ortak import tema
    tema.baslat(QApplication.instance())
    tema.mod_ata(m, kaydet=False, yumusak=False)


def _kesisir(a, b):
    return a.intersects(b) and not a.intersected(b).isEmpty() and a.intersected(b).width() > 1 and a.intersected(b).height() > 1


def _gorunur_dugmeler(kok):
    return [b for b in kok.findChildren(QPushButton) if b.isVisibleTo(kok) and b.width() > 0]


# ------------------------------------------------------------------ a) Videonun sonu kartları: içeriğe göre yükselir, metin kesilmez
@pytest.mark.parametrize("en", [1920, 1024, 800])
def test_son_kartlari_metin_kesilmez(hafif_kok, olay_klasoru, qtbot, en):
    from arayuz.edit.yardimcilar import SecenekKarti
    _tema("koyu")
    p = _yap(olay_klasoru, qtbot, en, 900 if en > 900 else 600)
    try:
        s = p.sutun
        if s.ray:
            s.cekmece_ac(True, animasyon=False)
        s.sekme_ata("proje")
        qtbot.wait(100)
        kartlar = s.proje_panel.findChildren(SecenekKarti)
        assert len(kartlar) == 3
        for k in kartlar:
            assert k.isVisibleTo(s.proje_panel)
            gerekli = k.heightForWidth(k.width())
            assert k.height() >= gerekli, (k.accessibleName(), k.height(), gerekli)
            for lb in (k._baslik, k._acik):                       # sarılan etiket tam metnini gösterir
                assert lb.height() >= lb.heightForWidth(lb.width()) - 1, (lb.text(), lb.height(), lb.heightForWidth(lb.width()))
    finally:
        _kapat(p)


# ------------------------------------------------------------------ b) sekme çubuğu: altı çizgili ayrı katman; kayan içerik onun altına girmez
def test_sekme_cubugu_icerigin_ustunde(hafif_kok, olay_klasoru, qtbot):
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        s = p.sutun
        sk = s._sekme_cubugu
        for pn in (s.proje_panel, s.oge_panel):
            ust = pn.viewport().mapTo(s.tam, QPoint(0, 0)).y()
            assert ust >= sk.mapTo(s.tam, QPoint(0, 0)).y() + sk.height(), "kayan içerik sekme çubuğunun altına girmemeli (viewport kırpar)"
        assert "border-bottom" in s.styleSheet() and "SagSekme" in s.styleSheet()
        # içerik ilk etiketin üstünde boşlukla başlar
        s.proje_panel.verticalScrollBar().setValue(0)
        qtbot.wait(30)
        ilk = s.proje_panel.widget().layout().itemAt(0).widget()
        assert ilk.geometry().top() >= 0
    finally:
        _kapat(p)


# ------------------------------------------------------------------ c) sayı kutusu okları
@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_sayi_kutusu_oklari_net(hafif_kok, qtbot, mod):
    from PySide6.QtWidgets import QStyle, QStyleOptionSpinBox
    from arayuz.edit.yardimcilar import SayiKutusu, sayi_qss
    _tema(mod)
    s = SayiKutusu()
    s.setRange(0, 100)
    qtbot.addWidget(s)
    s.resize(240, 34)
    s.show()
    qtbot.wait(30)
    o = QStyleOptionSpinBox()
    s.initStyleOption(o)
    yukari = s.style().subControlRect(QStyle.CC_SpinBox, o, QStyle.SC_SpinBoxUp, s)
    asagi = s.style().subControlRect(QStyle.CC_SpinBox, o, QStyle.SC_SpinBoxDown, s)
    assert yukari.height() >= 14 and asagi.height() >= 14 and yukari.width() >= 22, (yukari, asagi)
    assert yukari.bottom() < asagi.top() + 1 and yukari.right() <= s.width() and asagi.bottom() <= s.height(), "oklar kesilmemeli/üst üste binmemeli"
    q = sayi_qss()
    assert "up-arrow" in q and "down-arrow" in q
    import re, os
    for yol in re.findall(r'url\("([^"]+)"\)', q):
        assert os.path.isfile(yol)
    img = s.grab().toImage()                                      # sağ sütunda yukarı ve aşağı ok pikseli var (kesik/boş değil)
    from PySide6.QtGui import QColor
    zemin = QColor(img.pixel(img.width() - 14, 4))
    for r in (yukari, asagi):
        degisen = sum(1 for x in range(r.left() + 2, r.right() - 1) for y in range(r.top() + 1, r.bottom())
                      if QColor(img.pixel(x, y)).name() != zemin.name())
        assert degisen >= 6, ("ok çizilmemiş", r)


# ------------------------------------------------------------------ d) "yere kadar oynat" bitiş anı
def test_yere_kadar_bitis_ani(hafif_kok, olay_klasoru, qtbot):
    from olayani.medya import edit_proje as ep
    from arayuz.edit.komutlar import son_secimi
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        pn = p.sutun.proje_panel
        zs = pn._zaman_kutusu
        satir = zs.parentWidget().parentWidget()
        assert not satir.isVisibleTo(pn), "bitiş anı kutusu yalnız 'Seçilen yere kadar oynat' seçiliyken görünür"
        kartlar = pn.findChildren(__import__("arayuz.edit.yardimcilar", fromlist=["SecenekKarti"]).SecenekKarti)
        kart = [k for k in kartlar if k.accessibleName() == "Seçilen yere kadar oynat"][0]
        an_bit = p.depo.proje["bolumler"]["ana"]["bit"]
        QTest.mouseClick(kart, Qt.LeftButton, Qt.NoModifier, kart.rect().center())
        qtbot.wait(50)
        pr = p.depo.proje
        assert son_secimi(pr) == "yere_kadar"
        assert satir.isVisibleTo(pn) and zs.isEnabled()
        assert pr["bolumler"]["ana"]["bit"] > 0.4 and pr["bolumler"]["ana"]["bit"] <= pr["kaynak"]["sure"] - 0.5 + 1e-6, "varsayılan geçerli aralıkta (0,0 değil)"
        assert zs.minimum() >= pr["bolumler"]["ana"]["bas"] + 0.5 - 0.06 and zs.maximum() <= pr["kaynak"]["sure"] - 0.5 + 0.06
        assert abs(zs.value() - pr["bolumler"]["ana"]["bit"]) < 0.06
        _o, _h, _u = ep.dogrula(pr)
        assert not _h
        # başka seçeneğe geçince kutu yine gizlenir
        QTest.mouseClick(pn.findChildren(type(kart))[0], Qt.LeftButton, Qt.NoModifier, kart.rect().center())
        qtbot.wait(50)
        assert son_secimi(p.depo.proje) != "yere_kadar" and not satir.isVisibleTo(pn)
        assert an_bit > 0
    finally:
        _kapat(p)


# ------------------------------------------------------------------ e) kaydedilmemiş değişiklik penceresi: düğmeler üst üste binmez
@pytest.mark.parametrize("ana_en", [1920, 800])
def test_kapat_sorusu_dugmeler_ayri(hafif_kok, olay_klasoru, qtbot, ana_en):
    from arayuz.edit.edit_penceresi import _KapatSor
    _tema("koyu")
    p = _yap(olay_klasoru, qtbot, ana_en, 700)
    try:
        d = _KapatSor(p)
        qtbot.addWidget(d)
        d.adjustSize()
        d.show()
        qtbot.wait(50)
        ds = [b for b in d.findChildren(QPushButton) if b.isVisibleTo(d)]
        assert {b.text() for b in ds} == {"Vazgeç", "Kaydetmeden kapat", "Kaydet ve kapat"}
        for b in ds:
            assert b.width() >= b.fontMetrics().horizontalAdvance(b.text()) + 16, (b.text(), b.width())
            assert b.mapTo(d.kutu, b.rect().topLeft()).x() >= 0 and b.mapTo(d.kutu, b.rect().topRight()).x() <= d.kutu.width()
        gr = [b.geometry() for b in ds]
        for i in range(len(gr)):
            for j in range(i + 1, len(gr)):
                assert not gr[i].intersects(gr[j]), (ds[i].text(), ds[j].text())
        d.close()
    finally:
        _kapat(p)


# ------------------------------------------------------------------ f) her boyutta üst üste binme yok; dar alanda yalnız simge
@pytest.mark.parametrize("boyut", BOYUTLAR)
@pytest.mark.parametrize("mod", ["koyu", "acik"])
def test_ust_uste_binme_yok(hafif_kok, olay_klasoru, qtbot, boyut, mod):
    _tema(mod)
    p = _yap(olay_klasoru, qtbot, *boyut)
    try:
        qtbot.wait(100)
        s = p.sutun
        # şerit: görünür düğmeler birbirine binmez, simgeler görünür, pencerenin içinde
        sr = p.serit
        gr = [(b, b.mapTo(sr, QPoint(0, 0))) for b in _gorunur_dugmeler(sr)]
        from PySide6.QtCore import QRect
        kutular = [(b, QRect(pt.x(), pt.y(), b.width(), b.height())) for b, pt in gr]
        for i in range(len(kutular)):
            b, r = kutular[i]
            assert r.right() <= sr.width() + 1 and r.left() >= 0, (b.text(), r, sr.width())
            assert not b.icon().isNull() or not b.text() == "", "her düğmede simge ya da metin olmalı"
            for j in range(i + 1, len(kutular)):
                assert not r.intersects(kutular[j][1]), (b.toolTip(), kutular[j][0].toolTip())
        if boyut[0] < 1280:
            for b, _r in kutular:
                if b is not sr.b_daha:
                    assert b.text() == "" and b.toolTip(), ("dar alanda yalnız simge + ipucu", b.text(), b.toolTip())
        # başlık çubuğu düğmeleri
        bs = [b for b in _gorunur_dugmeler(p.baslik)]
        rr = [QRect(b.mapTo(p.baslik, QPoint(0, 0)), b.size()) for b in bs]
        for i in range(len(rr)):
            assert rr[i].right() <= p.baslik.width() + 1
            for j in range(i + 1, len(rr)):
                assert not rr[i].intersects(rr[j]), (bs[i].text() or bs[i].toolTip(), bs[j].text() or bs[j].toolTip())
        # panel açıkken (dar alanda çekmece) önizleme ile kesişmez
        if s.ray:
            s.cekmece_ac(True, animasyon=False)
            s.sekme_ata("animasyon")
            qtbot.wait(120)
        ga, gs = p.onizleme.geometry(), s.geometry()
        assert not ga.intersects(gs) or ga.right() < gs.left() + 1, (ga, gs)
        # önizleme çizimleri sütunun içinde kalır, çizelge ile de kesişmez
        assert p.onizleme.mapTo(p, QPoint(0, 0)).y() + p.onizleme.height() <= p.cizelge.mapTo(p, QPoint(0, 0)).y() + 1
        # panelde alt widget'lar sütun dışına taşmaz
        for w in s.tam.findChildren(QWidget):
            if w.isVisibleTo(s.tam) and w.width() > 0:
                assert w.mapTo(s.tam, w.rect().topRight()).x() <= s.tam.width() + 1, (type(w).__name__, getattr(w, "text", lambda: "")())
    finally:
        _kapat(p)


# ------------------------------------------------------------------ g) animasyon kartı simgeleri anlamlı ve birbirinden farklı
def test_animasyon_simgeleri_farkli(hafif_kok, olay_klasoru, qtbot):
    _tema("koyu")
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        p.sutun.sekme_ata("animasyon")
        qtbot.wait(60)
        g = p.sutun.galeri
        bayt = []
        for k in g._kutular:
            img = k.grab().toImage()
            boyali = sum(1 for x in range(0, img.width(), 2) for y in range(8, 50, 2) if QColorAd(img.pixel(x, y)) != QColorAd(img.pixel(1, 1)))
            assert boyali >= 40, (k.ad, "simge boş çizgi gibi")
            bayt.append(bytes(img.constBits())[:img.sizeInBytes()] if hasattr(img, "constBits") else k.ad)
        assert len(set(bayt)) == len(bayt), "her animasyonun simgesi farklı olmalı"
    finally:
        _kapat(p)


def QColorAd(px):
    from PySide6.QtGui import QColor
    return QColor(px).name()


# ------------------------------------------------------------------ 1) yerleşim: Oyun / Kamera / Chat
def test_yerlesim_kamera_chat(hafif_kok, olay_klasoru, qtbot):
    from arayuz.edit import koprusu
    from olayani.medya import edit_proje as ep
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        sr = p.serit
        assert sr.yer.d["oyun"].isChecked() and not sr.yer.d["kamera"].isChecked() and not sr.yer.d["chat"].isChecked()
        n0 = p.depo.yigin.count()
        sr.yer.d["chat"].click()
        qtbot.wait(60)
        pr = p.depo.proje
        assert koprusu.chat_acik(pr) and ep.yerlesim_sec(pr) == {"oyun": True, "kamera": False, "chat": True}
        assert p.depo.yigin.count() == n0 + 1 and sr.yer.d["chat"].isChecked()
        assert [d[0] for d in ep.yerlesim_dilimleri(pr)] == ["oyun", "chat"]
        sr.yer.d["kamera"].click()
        qtbot.wait(80)
        assert [d[0] for d in ep.yerlesim_dilimleri(p.depo.proje)] == ["kamera", "oyun", "chat"], "kamera üstte, oyun ortada, chat altta"
        # önizleme planı AYNI dilimleri kullanır (önizleme = render)
        p.depo.proje["kirpma"]["ust_alt"]["kamera"] = {"x": 4.0, "y": 4.0, "w": 100.0, "h": 100.0}     # sahte 320x180 kaynakta varsayılan kutu çok küçük
        p.onizleme.core.plan_kur()
        d = p.onizleme.core.plan_kare()
        ad = [k["ad"] for k in d["katmanlar"] if k["ad"] in ("kamera", "oyun", "chat")]
        assert ad == ["kamera", "oyun", "chat"], ad
        # panelde de işaretli
        p.sutun.sekme_ata("proje")
        qtbot.wait(40)
        assert "✓" in [b for b in p.sutun.proje_panel.findChildren(QPushButton) if b.accessibleName() == "Chat"][0].text()
        # Oyun'a basınca yalnız oyun
        sr.yer.d["oyun"].click()
        qtbot.wait(60)
        assert ep.yerlesim_sec(p.depo.proje) == {"oyun": True, "kamera": False, "chat": False}
        p.geri_al()
        assert ep.yerlesim_sec(p.depo.proje) == {"oyun": True, "kamera": True, "chat": True}
    finally:
        _kapat(p)


def test_chat_kutusu_ham_videoda_tasinir(hafif_kok, olay_klasoru, qtbot):
    from arayuz.edit import koprusu
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        p.serit.yer.d["chat"].click()
        qtbot.wait(100)
        ham = p.onizleme.ham
        ham.grab()
        k0 = dict(koprusu.chat_kutusu(p.depo.proje))
        r = ham._rect(ham._chat_kutusu())
        n0 = p.depo.yigin.count()
        a = r.center().toPoint()
        QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, a)
        assert ham.secili == "chat" and p.sutun._tur == "chat", "seçilince sağ panel Chat kutusu sayfasına geçer"
        for d in (-4, -8, -12):
            QTest.mouseMove(ham, a + QPoint(d, 0))
        QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, a + QPoint(-12, 0))
        k1 = koprusu.chat_kutusu(p.depo.proje)
        assert k1["x"] < k0["x"] and k1["w"] == k0["w"] and p.depo.yigin.count() == n0 + 1, "tek geri alınabilir adım"
        p.geri_al()
        assert koprusu.chat_kutusu(p.depo.proje)["x"] == k0["x"]
        # köşeden boyutlandırma (serbest en-boy)
        ham.grab()
        r = ham._rect(ham._chat_kutusu())
        nok = ham._tutamac_noktalari(r, True)["sol_alt"].toPoint()
        QTest.mousePress(ham, Qt.LeftButton, Qt.NoModifier, nok)
        QTest.mouseMove(ham, nok + QPoint(-10, -14))
        QTest.mouseRelease(ham, Qt.LeftButton, Qt.NoModifier, nok + QPoint(-10, -14))
        k2 = koprusu.chat_kutusu(p.depo.proje)
        assert k2["w"] > k0["w"] and k2["h"] < k0["h"]
        # sağ panel sayfası sayılarla düzenler
        p.sutun.goster("chat", 0)
        qtbot.wait(40)
        assert p.sutun.oge_panel._tur == "chat"
    finally:
        _kapat(p)


# ------------------------------------------------------------------ 2) silinen bölüm geri eklenir
def test_bolum_cikar_ve_geri_ekle(hafif_kok, olay_klasoru, qtbot):
    from arayuz.edit import koprusu
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        pn = p.sutun.proje_panel
        assert koprusu.bolum_var(p.depo.proje, "kanca")
        cikar = [b for b in _gorunur_dugmeler(pn) if b.text() == "Çıkar"]
        assert cikar, "kanca satırında Çıkar düğmesi"
        cikar[0].click()
        qtbot.wait(60)
        assert not koprusu.bolum_var(p.depo.proje, "kanca")
        # çizelgede boş izde "+ Kanca ekle" hapı
        sat = p.cizelge._satirlar()
        pil = p.cizelge._bos_pil(None, sat["kanca"], 0, ciz=False)
        tuval = p.cizelge.tuval
        QTest.mouseClick(tuval, Qt.LeftButton, Qt.NoModifier, pil.center().toPoint())
        qtbot.wait(80)
        assert koprusu.bolum_var(p.depo.proje, "kanca"), "boş izdeki + Kanca ekle bölümü geri getirmeli"
        p.geri_al()
        assert not koprusu.bolum_var(p.depo.proje, "kanca")
        # şeritten + Kanca
        p.serit.dugmeler["kanca_ekle"].click()
        qtbot.wait(60)
        assert koprusu.bolum_var(p.depo.proje, "kanca")
        # Son bölümü de eklenip çıkarılır
        p._bolum_ekle("son")
        qtbot.wait(40)
        assert koprusu.bolum_var(p.depo.proje, "son")
        p.depo.uygula("x", lambda q: koprusu.bolum_kaldir(q, "son"))
        assert not koprusu.bolum_var(p.depo.proje, "son")
    finally:
        _kapat(p)


# ------------------------------------------------------------------ 3) ✦ AI düğmeleri: arka planda, geri alınabilir tek adım, hata Türkçe
def test_ai_dugmeleri(hafif_kok, olay_klasoru, qtbot, monkeypatch):
    from arayuz.edit import koprusu
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        toastlar = []
        eski = p.toast
        p.toast = lambda m, *a, **k: (toastlar.append(m), eski(m, *a, **k))[1]
        sonuc = {"altyazi": [{"bas": 0.2, "bit": 1.0, "metin": "oha ne oldu"}, {"bas": 1.0, "bit": 2.0, "metin": "yok artık"}]}

        def sahte(tur, klasor, proje, t=0.0):
            time.sleep(0.15)
            if tur == "altyazi":
                return sonuc["altyazi"]
            raise ValueError("Kanca üretilemedi: bu olayda 'Neden olay?' anı yok.")
        monkeypatch.setattr(koprusu, "ai_calistir", sahte)
        assert set(p.serit.ai) == {"altyazi", "yazi", "yorum", "kanca"}
        n0 = p.depo.yigin.count()
        t0 = time.monotonic()
        p.serit.ai["altyazi"].click()
        assert time.monotonic() - t0 < 0.1, "arayüz donmaz: iş arka planda"
        assert not p.serit.ai["altyazi"].isEnabled(), "çalışırken tekrar basılamaz"
        qtbot.waitUntil(lambda: p.serit.ai["altyazi"].isEnabled() and bool(p.depo.proje["altyazi"]["parcalar"]), timeout=5000)
        pr = p.depo.proje
        assert [q["metin"] for q in pr["altyazi"]["parcalar"]] == ["oha ne oldu", "yok artık"] and pr["altyazi"]["aktif"]
        assert p.depo.yigin.count() == n0 + 1, "tek geri alınabilir adım"
        assert any("otomatik eklendi" in m for m in toastlar)
        p.geri_al()
        assert not p.depo.proje["altyazi"]["parcalar"]
        # hata: kullanıcının anlayacağı mesaj, proje değişmez
        n1 = p.depo.yigin.count()
        p.serit.ai["kanca"].click()
        qtbot.waitUntil(lambda: p.serit.ai["kanca"].isEnabled() and any("Kanca üretilemedi" in m for m in toastlar), timeout=5000)
        assert p.depo.yigin.count() == n1
    finally:
        _kapat(p)


def test_ai_sonuclari_projeye_dogru_yazilir(hafif_kok, olay_klasoru, qtbot):
    from arayuz.edit import koprusu
    from olayani.medya import edit_proje as ep
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        pr = ep.kopya(p.depo.proje)
        pr["bolumler"]["kanca"] = {"bas": 0.0, "bit": 0.0}
        koprusu.ai_uygula(pr, "kanca", {"bolum": {"bas": 0.5, "bit": 2.0}, "yazi": {"metin": "Bu ne!", "bas": 0.5, "bit": 2.0, "x": 540.0, "y": 330.0, "boyut": 72.0, "renk": "#FFFFFF"}}, 0)
        assert pr["bolumler"]["kanca"] == {"bas": 0.5, "bit": 2.0} and pr["yazilar"][-1]["metin"] == "Bu ne!"
        n = len(pr["yazilar"])
        koprusu.ai_uygula(pr, "yazi", [{"metin": "Bu ne!", "bas": 0, "bit": 1, "x": 1, "y": 1, "boyut": 60, "renk": "#FFFFFF"},
                                       {"metin": "Yeni", "bas": 0, "bit": 1, "x": 1, "y": 1, "boyut": 60, "renk": "#FFFFFF"}], 0)
        assert len(pr["yazilar"]) == n + 1
        with pytest.raises(ValueError):
            koprusu.ai_uygula(pr, "altyazi", [], 0)
        _t, hata, _u = ep.dogrula(pr)
        assert not hata
    finally:
        _kapat(p)


def test_ai_isi_bitmeden_silinmez(hafif_kok, olay_klasoru, qtbot, monkeypatch):
    """Windows CI 0xC0000409: bitti sinyali run() dönmeden gelir; iş parçacığı o an silinirse Qt süreci çökertir.
    Yavaş makineyi taklit: sonucu bildirdikten sonra iş parçacığı 0,4 sn daha sürer — süreç çökmemeli, iş bitince silinmeli."""
    from arayuz.edit import ai_is, koprusu
    from arayuz.edit import edit_penceresi as epn
    monkeypatch.setattr(koprusu, "ai_calistir", lambda tur, k, p, t=0.0: [{"bas": 0.2, "bit": 1.0, "metin": "deneme"}])
    eski_run = ai_is.AiIs.run

    def yavas_run(self):
        eski_run(self)
        time.sleep(0.4)
    monkeypatch.setattr(ai_is.AiIs, "run", yavas_run)
    p = _yap(olay_klasoru, qtbot, 1500, 900)
    try:
        p.serit.ai["altyazi"].click()
        qtbot.waitUntil(lambda: bool(p.depo.proje["altyazi"]["parcalar"]), timeout=5000)
        qtbot.wait(150)                      # deleteLater işlenecek kadar olay döngüsü (iş hâlâ uykuda)
        assert epn._SAKLI_ISLER, "iş bitene dek canlı tutulmalı"
        qtbot.waitUntil(lambda: not epn._SAKLI_ISLER, timeout=5000)
    finally:
        _kapat(p)
