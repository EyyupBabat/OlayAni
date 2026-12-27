"""servis.py için ince sarmalayıcılar: YouTube kanal sayfası + dışa aktarma. Ayrıntı: docs/servis_api.md 'v4 YouTube + Dışa aktarma'.
Bloklayıcı olanlar (ağ/dosya kopyası) arayüzde iş parçacığından çağrılmalı."""
from . import yayin_klasoru
from .youtube import kanal, kuyruk, sablon


def yt_kanal_bilgisi(yenile=False):
    return kanal.kanal_bilgisi(yenile)


def yt_videolar(tur="hepsi", yenile=False):
    return kanal.videolar(tur, yenile)


def yt_oynatma_listeleri(yenile=False):
    return kanal.oynatma_listeleri(yenile)


def yt_oynatma_listesi_videolari(liste_id, yenile=False):
    return kanal.oynatma_listesi_videolari(liste_id, yenile)


def yt_kanal_analiz(gun=28, yenile=False):
    return kanal.kanal_analiz(gun, yenile)


def yt_kanal_saglik(yenile=False):
    return kanal.kanal_saglik(yenile)


def yt_video_detay(video_id, yenile=False):
    return kanal.video_detay(video_id, yenile)


def yt_abone_kaynaklari(gun=90, yenile=False):
    return kanal.abone_kaynaklari(gun, yenile)


def yt_varsayilan_aciklama(yayinci, kanca="", yayin_tarihi="", olay_klasoru=None):
    return sablon.varsayilan_aciklama(yayinci, kanca, yayin_tarihi, olay_klasoru=olay_klasoru)


def yt_otomatik_durum():
    from .youtube import otomatik
    return otomatik.durum()


def yt_otomatik_tetikle():
    from .youtube import otomatik
    return otomatik.tetikle()


def yayin_hazirla(olay_klasoru, video_yolu, kapak_yolu, meta):
    return yayin_klasoru.hazirla(olay_klasoru, video_yolu, kapak_yolu, meta)


def yayin_listele(durum="hepsi"):
    return yayin_klasoru.listele(durum)


def yayin_yuklendi_isaretle(ad, video_id):
    return yayin_klasoru.yuklendi_isaretle(ad, video_id)


def yayin_kuyruga_ekle(ad, **ek):
    """atilmaya_hazir/<ad> -> yükleme kuyruğuna TASLAK (yüklemeyi başlatmaz; gizlilik her zaman private). -> kuyruk işi (dict)."""
    k = yayin_klasoru.yukleme_kaydi(ad)
    k.update({a: b for a, b in ek.items() if a in kuyruk.ALAN_VARSAYILAN or a in ("zamanlanmis_saat",)})
    return kuyruk.is_ekle(k.pop("video"), k.pop("baslik"), k.pop("aciklama"), k.pop("etiketler"), k.pop("kucuk_resim"), **k)
