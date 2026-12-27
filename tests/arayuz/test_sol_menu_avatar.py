"""Sol menü yayıncı satırı: profil fotoğrafı, çevrimdışı soluk / canlı halka, önbellek (offscreen, ağsız)."""
import dataclasses

from PIL import Image
from PySide6.QtGui import QColor

from arayuz.ortak import avatar_gorsel as AG


def _foto(yol, renk=(200, 30, 90)):
    Image.new("RGB", (80, 60), renk).save(yol, "PNG"); return str(yol)


def _satir(p, slug="yayinci_a"): return p.yay_satir[slug]


def _yi(p, ad, **kw):
    d = p.depo; d.ist.yayincilar = [dataclasses.replace(y, **kw) if y.ad == ad else y for y in d.ist.yayincilar]


def test_daire_onbellekli_ve_soluk_ayri(qtbot, tmp_path):
    av = AG.avatar_oku(_foto(tmp_path / "a.png"))
    a = AG.avatar_daire(av, 28, 1.0); assert a is AG.avatar_daire(av, 28, 1.0)           # ikinci çağrı aynı nesne: yeniden çizilmez
    s = AG.avatar_daire(av, 28, 1.0, True); assert s is not a and s is AG.avatar_daire(av, 28, 1.0, True)
    assert a.width() == 28 and a.toImage().pixelColor(0, 0).alpha() == 0                 # köşe şeffaf (yuvarlak)
    c, g = a.toImage().pixelColor(14, 14), s.toImage().pixelColor(14, 14)
    assert abs(g.red() - g.green()) < abs(c.red() - c.green())                           # soluk sürüm daha az doygun
    assert AG.avatar_daire(None, 28) is None
    assert 0.5 <= AG.SOLUK_OPAKLIK <= 0.6


def test_satir_fotografsiz_harfli_daire_kalir(pencere_yap, qtbot):
    p = pencere_yap(); b = _satir(p)
    _yi(p, "yayinci_a", avatar_yol=""); p._menu_degerleri()
    assert b.foto is None and not b.av.isHidden()


def test_satir_fotografli_cevrimdisi_soluk_canli_tam(pencere_yap, tmp_path, qtbot):
    p = pencere_yap(); b = _satir(p)
    _yi(p, "yayinci_a", avatar_yol=_foto(tmp_path / "f.png")); p._menu_degerleri()
    assert b.foto is not None and b.av.isHidden()
    b.ayarla(False, 0); qtbot.wait(300)
    assert b._t == 0.0
    b.ayarla(True, 5); qtbot.waitUntil(lambda: b._t == 1.0, timeout=1500)               # ≤ ~200 ms yumuşak geçiş
    assert b.grab().toImage().pixelColor(30, 22).green() > 0
    b.ayarla(False, 5); qtbot.waitUntil(lambda: b._t == 0.0, timeout=1500)


def test_gecis_200ms_icinde_biter(pencere_yap, qtbot):
    p = pencere_yap(); b = _satir(p); b.ayarla(False, 0); qtbot.wait(300)
    b.ayarla(True, 1); assert 0.0 <= b._t < 1.0 or b._an.duration() <= 200
    assert b._an.duration() <= 200


def test_dar_menude_tasma_yok(pencere_yap, tmp_path, qtbot):
    p = pencere_yap(); b = _satir(p)
    _yi(p, "yayinci_a", avatar_yol=_foto(tmp_path / "f.png")); p._menu_degerleri(); b.dar_ata(True); b.ayarla(True, 12)
    qtbot.wait(300); b.resize(64, 44); img = b.grab().toImage()
    assert img.width() == 64 and b.av.x() + b.av.width() <= 64


def test_ayni_foto_her_yenilemede_yeniden_olceklenmez(pencere_yap, tmp_path, monkeypatch):
    p = pencere_yap(); b = _satir(p); yol = _foto(tmp_path / "f.png")
    _yi(p, "yayinci_a", avatar_yol=yol); p._menu_degerleri()
    sayac = []; asil = AG.avatar_oku
    import arayuz.pencere as pw
    monkeypatch.setattr(pw, "avatar_oku", lambda y: sayac.append(y) or asil(y))
    for _ in range(5): p._menu_degerleri()
    assert sayac == []                                                                    # aynı yol: diskten/ölçekten yeniden geçmez


def test_ekran_goruntusu_koyu_acik(pencere_yap, tmp_path, qtbot):
    """İnceleme için ~/.cache/olayani_sol_menu_{koyu,acik}.png (yalnız OLAYANI_SS=1 iken)."""
    import os
    from pathlib import Path
    if os.environ.get("OLAYANI_SS") != "1": return
    from arayuz.ortak import tema
    p = pencere_yap(); d = p.depo
    fotolar = [(200, 30, 90), (30, 140, 220), (60, 180, 90), (230, 160, 30)]
    for i, y in enumerate(list(d.ist.yayincilar)[:4]):
        _yi(p, y.ad, avatar_yol=_foto(tmp_path / f"{i}.png", fotolar[i]) if i != 2 else "")
    p._menu_degerleri(); qtbot.wait(400)
    for k, b in list(p.yay_satir.items())[:2]: b.ayarla(True, 12 + len(k))      # ilk ikisi canlı görünsün
    qtbot.wait(400)
    for ad in ("koyu", "acik"):
        tema.mod_ata("koyu" if ad == "koyu" else "acik", kaydet=False, yumusak=False)
        for b in p.yay_satir.values(): b.update()
        qtbot.wait(500); p.menu.grab().save(str(Path.home() / ".cache" / f"olayani_sol_menu_{ad}.png"))
