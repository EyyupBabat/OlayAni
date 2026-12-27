from olayani.analiz.ornekler import anahtar


def test_alt_cizgili_yayinci():
    assert anahtar("2026-12-08/001_ali_veli_12-30-05_puan8") == "2026-12-08|ali_veli|12-30-05"


def test_normal_yayinci():
    assert anahtar("2026-11-27/001_yayinci_00-00-49_puan6") == "2026-11-27|yayinci|00-00-49"
