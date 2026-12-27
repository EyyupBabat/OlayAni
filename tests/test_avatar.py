"""olayani/avatar.py: ağsız, sahte API/oturum, geçici kök."""
import importlib
import logging

import pytest

URL1 = "https://files.kick.com/images/user/1/profile_image/a.webp"
URL2 = "https://files.kick.com/images/user/1/profile_image/b.png"
T0 = 1_700_000_000
GIZLI = "jeton-GIZLI-123"


class SahteYanit:
    def __init__(self, veri=b"x" * 100, tur="image/webp", kod=200):
        self.veri, self.headers, self.kod = veri, {"Content-Type": tur}, kod

    def raise_for_status(self):
        if self.kod >= 400:
            raise RuntimeError(f"HTTP {self.kod} https://x?token={GIZLI}")

    def iter_content(self, n):
        for i in range(0, len(self.veri), n):
            yield self.veri[i:i + n]

    def close(self): pass


class SahteOturum:
    def __init__(self, yanit): self.yanit, self.istekler = yanit, []

    def get(self, adres, **k):
        self.istekler.append(adres)
        return self.yanit


class SahteAPI:
    def __init__(self, url=URL1, yanit=None):
        self.url, self.s, self.cagri = url, SahteOturum(yanit or SahteYanit()), 0

    def get(self, yol, params=None):
        self.cagri += 1
        return {"data": [{"user_id": 7, "profile_picture": self.url}]}


KANALLAR = [{"slug": "yayinci_a", "broadcaster_user_id": 7}]


@pytest.fixture
def av(kok):
    return importlib.import_module("olayani.avatar")


def test_ilk_indirme_ve_vadesi_gelmeyen_istek_yok(av):
    api = SahteAPI()
    assert av.yenile(api, KANALLAR, simdi=T0) == {"yayinci_a": 100}
    assert api.cagri == 1 and av.yol("yayinci_a").endswith("yayinci_a.webp") and av.url("yayinci_a") == URL1
    assert av.yenile(api, KANALLAR, simdi=T0 + 3600) == {} and api.cagri == 1


def test_url_ayniysa_indirme_yok(av):
    api = SahteAPI(); av.yenile(api, KANALLAR, simdi=T0)
    n = len(api.s.istekler)
    assert av.yenile(api, KANALLAR, simdi=T0 + av.YENILE_SN + 1) == {}
    assert api.cagri == 2 and len(api.s.istekler) == n


@pytest.mark.parametrize("adres", ["https://evil.com/a.png", "http://files.kick.com/a.png", "https://kick.com.evil.com/a.png"])
def test_guvenli_olmayan_url_atlanir(av, adres):
    api = SahteAPI(url=adres)
    assert av.yenile(api, KANALLAR, simdi=T0) == {} and api.s.istekler == [] and av.yol("yayinci_a") == ""


def test_buyuk_ve_yanlis_tur_reddedilir(av):
    for yanit in (SahteYanit(veri=b"x" * (av.MAX_BAYT + 10)), SahteYanit(tur="text/html")):
        api = SahteAPI(yanit=yanit)
        assert av.yenile(api, KANALLAR, simdi=T0) == {} and av.yol("yayinci_a") == ""
        av._meta_yaz({})


def test_hata_eski_dosya_kalir_bekleme_log_temiz(av, caplog):
    api = SahteAPI(); av.yenile(api, KANALLAR, simdi=T0)
    eski = av.yol("yayinci_a"); assert eski
    api2 = SahteAPI(url=URL2, yanit=SahteYanit(kod=500))
    t = T0 + av.YENILE_SN + 5
    with caplog.at_level(logging.DEBUG):
        assert av.yenile(api2, KANALLAR, simdi=t) == {}
    assert av.yol("yayinci_a") == eski
    assert URL2 not in caplog.text and GIZLI not in caplog.text and "token=" not in caplog.text
    assert av.yenile(api2, KANALLAR, simdi=t + 60) == {} and api2.cagri == 1      # 30 dk bekleme
    assert av.yenile(SahteAPI(url=URL2, yanit=SahteYanit(tur="image/png")), KANALLAR, simdi=t + av.HATA_BEKLE_SN + 1)


def test_uzanti_degisince_eski_silinir(av):
    av.yenile(SahteAPI(), KANALLAR, simdi=T0)
    av.yenile(SahteAPI(url=URL2, yanit=SahteYanit(tur="image/png")), KANALLAR, simdi=T0 + av.YENILE_SN + 1)
    assert av.yol("yayinci_a").endswith("yayinci_a.png")
    assert sorted(p.name for p in av.KLASOR.glob("yayinci_a.*")) == ["yayinci_a.png"]


def test_servis_yayinci_avatar_ve_ozet(kok):
    sv = kok.sv; av = importlib.import_module("olayani.avatar")
    assert sv.yayinci_avatar("yayinci_a") == ""
    av.yenile(SahteAPI(), KANALLAR, simdi=T0)
    assert sv.yayinci_avatar("yayinci_a") == av.yol("yayinci_a") != ""
    assert str(kok.root) in sv.yayinci_avatar("yayinci_a")
    assert sv.yayinci_ozet("yayinci_a").avatar_yol == sv.yayinci_avatar("yayinci_a")
    for f in av.KLASOR.glob("yayinci_a.*"):
        if f.suffix != ".json": f.unlink()
    assert sv.yayinci_avatar("yayinci_a") == "" and sv.yayinci_ozet("yayinci_a").avatar_yol == ""
