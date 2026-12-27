"""Yorum Stüdyosu (arayuz/yorum_studyo/): model geri al/yinele, oynatma karesi == yorum_anim.konum, şablonlar, gizlenince durma,
kirli kapatma. Geçici şablon klasörü; ağ yok."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from yardim_v4 import hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401 (fixture)


def _oge(i=1, **ek):
    return {"id": f"y{i}", "metin": f"oha {i}", "nick": "k***1", "nick_renk": "#53FC18", "x": 540, "y": 800 + 100 * i, "w": 700, "h": 100,
            "gecikme": 0.3 * i, "giris": {"tur": "belirme", "sure": 0.3}, **ek}


# ------------------------------------------------------------------ model
@pytest.fixture
def model(hafif_kok, qtbot):
    from arayuz.yorum_studyo.model import StudyoModel
    return StudyoModel([_oge(1), _oge(2)])


def test_model_gecmis_siniri_200(model):
    from arayuz.yorum_studyo import model as mm
    assert mm.EN_COK_ADIM == 200
    for i in range(230):
        model.degistir("Kaydır", lambda m, i=i: m.ogeler[0].update({"x": 100.0 + i}), "alan")
    assert len(model._geri) == 200 and model.geri_adi() == "Kaydır"
    for _ in range(200):
        assert model.geri_al()
    assert not model.geri_al() and model.ogeler[0]["x"] == 100.0 + 29        # en eski 30 adım gitti
    for _ in range(200):
        assert model.yinele()
    assert not model.yinele() and model.ogeler[0]["x"] == 100.0 + 229


def test_model_ayni_alan_art_arda_tek_adim(model, monkeypatch):
    from arayuz.yorum_studyo import model as mm
    t = [50.0]
    monkeypatch.setattr(mm.time, "monotonic", lambda: t[0])
    for v in (1.0, 1.2, 1.4):
        t[0] += 0.2
        model.degistir("Süre", lambda m, v=v: m.ogeler[0]["giris"].update({"sure": v}), "alan", birlestir="sure")
    assert len(model._geri) == 1 and model.ogeler[0]["giris"]["sure"] == 1.4
    model.degistir("Başka", lambda m: m.ogeler[1].update({"aci": 5}), "alan", birlestir="aci")      # başka anahtar: yeni adım
    assert len(model._geri) == 2
    t[0] += 1.0
    model.degistir("Süre", lambda m: m.ogeler[0]["giris"].update({"sure": 2.0}), "alan", birlestir="aci")   # süre aşımı: yeni adım
    assert len(model._geri) == 3
    model.geri_al()
    assert model.ogeler[0]["giris"]["sure"] == 1.4
    assert not model.degistir("Aynı", lambda m: None)                                               # değişiklik yoksa adım yok
    assert len(model._geri) == 2


def test_model_kirli_mi_olcu_sayilmaz(model):
    """w/h (PNG ölçüsü, arka planda oturur) 'değişiklik' sayılmaz; başka her alan sayılır."""
    assert not model.kirli_mi()
    model.canli(lambda m: m.ogeler[0].update({"w": 321.0, "h": 55.0}))
    assert not model.kirli_mi()
    model.canli(lambda m: m.ogeler[0].update({"x": 11.0}))
    assert model.kirli_mi()
    model.kaydedildi()
    assert not model.kirli_mi()
    model.degistir("Sil", lambda m: m.ogeler.pop(), "yapi")
    assert model.kirli_mi()
    model.geri_al()
    assert not model.kirli_mi()


# ------------------------------------------------------------------ pencere
@pytest.fixture
def sablon_dizini(tmp_path):
    return tmp_path / "sablonlar"


@pytest.fixture
def studyo(olay_klasoru, sablon_dizini, qtbot):
    from arayuz.yorum_studyo import StudyoPenceresi
    p = StudyoPenceresi(olay_klasoru, sablon_klasoru=sablon_dizini)
    p.resize(1100, 760)
    p.show()
    qtbot.wait(80)
    p.activateWindow(); p.setFocus()
    yield p
    p._kapaniyor = True
    p._zaman.stop()
    from PySide6.QtCore import QThreadPool
    QThreadPool.globalInstance().waitForDone(8000)           # arka PNG/zemin işleri bitmeden pencere yıkılmasın (çıkışta çökme)
    try:
        p.close()
        p.deleteLater()
    except RuntimeError:
        pass
    QThreadPool.globalInstance().waitForDone(8000)
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _doldur(p, n=3):
    for i in range(n):
        p._ekle(f"yorum {i}")
    p._duzen_modu()


def test_oynatma_karesi_konumla_ayni(studyo):
    from olayani.medya import yorum_anim as ya
    p = studyo
    _doldur(p, 3)
    for t in (0.0, 0.5, 1.1, 2.0):
        p._zamana_git(t)
        hazir = ya.hazirla(p.model.ogeler)
        for o in hazir:
            x, y, op, ol, aci = ya.konum(o, t)
            k = p.alan.kutular[o["id"]]
            assert (k.pos().x(), k.pos().y()) == pytest.approx((x, y), abs=1e-6), (t, o["id"])
            assert k.opacity() == pytest.approx(op, abs=1e-6) and k.scale() == pytest.approx(ol, abs=1e-6) and k.rotation() == pytest.approx(aci, abs=1e-6)


def test_pencere_gizlenince_oynatma_durur(studyo, qtbot):
    p = studyo
    _doldur(p, 2)
    p._baslat()
    assert p._oynuyor and p._zaman.isActive()
    qtbot.wait(60)
    p.hide()
    assert not p._oynuyor and not p._zaman.isActive()


def test_oynatma_bos_modelde_baslamaz(studyo):
    studyo._baslat()
    assert not studyo._oynuyor and not studyo._zaman.isActive()


# ------------------------------------------------------------------ şablonlar
def test_sablon_kaydet_cogalt_sil_gomulu_silinmez(studyo, sablon_dizini, monkeypatch):
    from olayani.medya import yorum_anim as ya
    from arayuz.yorum_studyo import studyo_pencere as sp
    p = studyo
    monkeypatch.setattr(sp, "ad_sor", lambda *a, **k: "Benim Düzenim")
    p._sablon_kaydet()                                       # kutu yok: kaydedilmez
    assert not any(not d["gomulu"] for d in ya.listele(sablon_dizini))
    _doldur(p, 3)
    p._sablon_kaydet()
    kul = [d for d in ya.listele(sablon_dizini) if not d["gomulu"]]
    assert [d["id"] for d in kul] == ["benim_duzenim"] and kul[0]["slot_sayisi"] == 3 and p.model.sablon_id == "benim_duzenim"
    yeni = ya.cogalt("benim_duzenim", None, sablon_dizini)
    assert yeni != "benim_duzenim" and len([d for d in ya.listele(sablon_dizini) if not d["gomulu"]]) == 2
    assert ya.sil(yeni, sablon_dizini) is True and len([d for d in ya.listele(sablon_dizini) if not d["gomulu"]]) == 1
    with pytest.raises(ValueError):
        ya.sil("belir_kaybol", sablon_dizini)
    with pytest.raises(ValueError):
        ya.kaydet({**ya.yukle("belir_kaybol"), "id": "belir_kaybol"}, sablon_dizini)


def test_sablon_diyalogu_gomulu_silinemez_kullanici_silinir(studyo, sablon_dizini, monkeypatch):
    from olayani.medya import yorum_anim as ya
    from arayuz.yorum_studyo import sablon as sb
    ya.kaydet({"id": "benimki", "ad": "Benimki", "slotlar": ya.yukle("belir_kaybol")["slotlar"][:2]}, sablon_dizini)
    monkeypatch.setattr(sb.Onay, "sor", staticmethod(lambda *a, **k: True))
    d = sb.SablonDiyalogu(studyo, sablon_dizini)

    def sec(sid):
        for i in range(d.liste.count()):
            if d.liste.item(i).data(Qt.UserRole) == sid:
                d.liste.setCurrentRow(i)
                return
        raise AssertionError(f"{sid} listede yok")
    sec("belir_kaybol")
    assert not d.b_sil.isEnabled() and not d.b_ad.isEnabled() and d.b_cogalt.isEnabled() and d.b_uygula.isEnabled()
    d._sil()
    assert "belir_kaybol" in {x["id"] for x in ya.listele(sablon_dizini)}
    sec("benimki")
    assert d.b_sil.isEnabled()
    d._sil()
    assert "benimki" not in {x["id"] for x in ya.listele(sablon_dizini)}
    sec("yigin")
    d._cogalt()
    assert any(x["id"].startswith("yigin") and not x["gomulu"] for x in ya.listele(sablon_dizini))


@pytest.mark.parametrize("mevcut,beklenen", [(3, 3), (10, 10)])
def test_sablon_uygula_slot_sayisi(studyo, mevcut, beklenen):
    p = studyo
    _doldur(p, mevcut)
    n0 = len(p.model._geri)
    p._sablon_uygula("her_yonden", False)
    assert len(p.model.ogeler) == beklenen and p.model.sablon_id == "her_yonden" and len(p.model._geri) == n0 + 1
    assert [o["metin"] for o in p.model.ogeler] == [f"yorum {i}" for i in range(mevcut)]          # metinler korunur
    assert {o["giris"]["tur"] for o in p.model.ogeler} == {"ekran_disindan"}
    p.geri_al()
    assert len(p.model.ogeler) == mevcut and p.model.sablon_id is None


def test_sablon_uygula_yorumsuz_uyarir(studyo):
    studyo._sablon_uygula("yigin", False)
    assert studyo.model.ogeler == [] and studyo.model.sablon_id is None


# ------------------------------------------------------------------ kapatma
def test_kirli_esc_cikis_yapmaz_ve_kapandi_tek_kez(studyo, qtbot, monkeypatch):
    from arayuz.yorum_studyo import studyo_pencere as sp
    p = studyo
    kapandi, verilen = [], []
    p.kapandi.connect(lambda: kapandi.append(1))
    p.yorumlar_guncellendi.connect(lambda d: verilen.append(d))
    _doldur(p, 2)
    assert p.model.kirli_mi()
    QTest.keyClick(p, Qt.Key_Escape)
    assert p.isVisible() and kapandi == []
    def sahte_exec(self):
        self.sonuc = "kaydet"
        return self.DialogCode.Accepted
    monkeypatch.setattr(sp._UcDugmeli, "exec", sahte_exec)
    p.close()                                                # kirli: kapanmaz, soru sorulur (olay döngüsü dönünce)
    qtbot.waitUntil(lambda: kapandi == [1], timeout=3000)
    qtbot.wait(100)
    assert kapandi == [1] and len(verilen) == 1 and len(verilen[0]["ogeler"]) == 2 and not p.isVisible()


def test_kirli_vazgec_acik_kalir(studyo, qtbot, monkeypatch):
    from arayuz.yorum_studyo import studyo_pencere as sp
    p = studyo
    kapandi = []
    p.kapandi.connect(lambda: kapandi.append(1))
    _doldur(p, 1)
    monkeypatch.setattr(sp._UcDugmeli, "exec", lambda self: self.DialogCode.Rejected)
    p.close()
    qtbot.wait(150)
    assert p.isVisible() and kapandi == []


def test_temiz_kapatma_soru_sormaz(studyo, qtbot, monkeypatch):
    from arayuz.yorum_studyo import studyo_pencere as sp
    monkeypatch.setattr(sp._UcDugmeli, "exec", lambda self: pytest.fail("soru sorulmamalı"))
    kapandi = []
    studyo.kapandi.connect(lambda: kapandi.append(1))
    studyo.close()
    assert kapandi == [1]
