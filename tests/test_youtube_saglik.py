"""olayani.youtube.saglik (ağsız, saf hesap): gizli engel belirtileri – yetersiz veri, yavaş düşüş, tek gün çöküş, boş gün, trafik denklemi."""
from datetime import date, timedelta

from olayani.youtube import saglik as S


def _gunler(n):
    b = date(2026, 10, 1)
    return [(b + timedelta(days=i)).isoformat() for i in range(n)]


def _satirlar(degerler, algo_oran=0.8, arama=None):
    """degerler: günlük toplam izlenme; algoritma payı algo_oran, kalan 'NO_LINK_OTHER'; arama ayrıca eklenir.
    Son eleman 'yarım gün' olarak eklenir ve hesaba girmemeli."""
    out = []
    for i, (g, v) in enumerate(zip(_gunler(len(degerler)), degerler)):
        if v is None:                       # o güne satır yok
            continue
        a = arama[i] if arama else 0
        out += [[g, "SHORTS", round(v * algo_oran)], [g, "NO_LINK_OTHER", v - round(v * algo_oran)]]
        if a:
            out.append([g, "YT_SEARCH", a])
    return out


def _kontrol(d, kod):
    return next(k for k in d["kontroller"] if k["kod"] == kod)


def test_bos_ve_az_veri_yetersiz():
    d = S.saglik_degerlendir([])
    assert d["durum"] == "yetersiz" and d["son_tam_gun"] is None and d["elle"]
    d = S.saglik_degerlendir(_satirlar([10, 12, 0, 3] * 8))        # 32 gün ama günde ~6 izlenme: yüzdelik anlamsız
    assert d["durum"] == "yetersiz"
    assert all(k["durum"] == "yetersiz" for k in d["kontroller"])


def test_az_izlenmede_3ten_0a_dusus_alarm_degil():
    d = S.saglik_degerlendir(_satirlar([3] * 20 + [0, 0, 5]))
    assert _kontrol(d, "cokus")["durum"] == "yetersiz"


def test_yavas_dusus_belirti_degil():
    vals = [200] * 20 + [160, 120, 90, 60, 40, 999]               # 4-5 güne yayılan düşüş; son gün yarım (999) yok sayılır
    d = S.saglik_degerlendir(_satirlar(vals))
    assert _kontrol(d, "cokus")["durum"] == "iyi"


def test_tek_gun_cokus_belirti():
    vals = [200] * 20 + [30, 25, 5]                               # 200 → 30 tek günde; son (5) yarım gün
    d = S.saglik_degerlendir(_satirlar(vals))
    k = _kontrol(d, "cokus")
    assert k["durum"] == "belirti" and "%85" in k["ayrinti"] and d["durum"] == "belirti"


def test_viral_sicrama_sonrasi_normale_donus_belirti_degil():
    vals = [200] * 20 + [2000] * 7 + [200] * 10 + [200]
    d = S.saglik_degerlendir(_satirlar(vals))
    assert _kontrol(d, "cokus")["durum"] == "iyi"


def test_10_gun_onceki_kalici_cokus_belirti():
    vals = [200] * 20 + [20] * 10 + [20]                         # çöküş 10 gün önce, o günden beri düşük
    d = S.saglik_degerlendir(_satirlar(vals))
    k = _kontrol(d, "cokus")
    assert k["durum"] == "belirti" and _gunler(31)[20] in k["ayrinti"]


def test_son_yarim_gun_karsilastirilmaz():
    vals = [200] * 20 + [1]                                       # yalnız son (yarım) gün düşük → belirti yok
    d = S.saglik_degerlendir(_satirlar(vals))
    assert _kontrol(d, "cokus")["durum"] == "iyi"
    assert d["son_tam_gun"] == _gunler(21)[-2]


def test_satirsiz_gun_sifir_sayilmaz():
    vals = [200] * 10 + [None, None] + [200] * 10 + [200]         # iki gün hiç satır yok
    d = S.saglik_degerlendir(_satirlar(vals))
    assert _kontrol(d, "cokus")["durum"] == "iyi"


def test_denklem_bozuk_belirti():
    n = 29
    toplam = [300] * 21 + [150] * 7 + [150]                       # son 7 gün algoritma yarıya indi
    algo = [0.9] * n
    arama = [10] * n                                              # arama aynı
    out = []
    for g, v, a, ar in zip(_gunler(n), toplam, algo, arama):
        out += [[g, "SHORTS", round(v * a)], [g, "NO_LINK_OTHER", v - round(v * a)], [g, "YT_SEARCH", ar]]
    d = S.saglik_degerlendir(out)
    assert _kontrol(d, "denklem")["durum"] == "belirti"


def test_denklem_birlikte_dusus_belirti_degil():
    n = 29
    out = []
    for i, g in enumerate(_gunler(n)):
        k = 1.0 if i < 21 else 0.4                                # arama da düştü: genel düşüş, denklem bozuk değil
        out += [[g, "SHORTS", round(270 * k)], [g, "YT_SEARCH", round(10 * k)]]
    d = S.saglik_degerlendir(out)
    assert _kontrol(d, "denklem")["durum"] == "iyi"


def test_bozuk_satir_atlanir():
    d = S.saglik_degerlendir([["2026-10-01"], None, ["2026-10-02", "SHORTS", "x"]])
    assert d["durum"] == "yetersiz"


def test_kanal_saglik_taklit_modda_yetersiz(kok, monkeypatch):
    monkeypatch.setenv("OLAYANI_YOUTUBE_TAKLIT", "1")
    from olayani.youtube import kanal
    d = kanal.kanal_saglik(yenile=True)
    assert d["durum"] == "yetersiz" and d["hata"] is None and len(d["kontroller"]) == 2
