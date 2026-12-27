"""YouTube kanal sayfası verisi (salt-okuma): kanal başlığı, videolar/Shorts (gizliler dahil), oynatma listeleri, video detayı + Analytics,
abonelerin geldiği videolar. Hepsi BLOKLAYICI ve saftır (arayüz kendi iş parçacığından çağırır). Önbellek: data/youtube/onbellek/.
Ağ hatasında son önbellek döner ('bayat': True, 'hata': metin). Bu dosyada YouTube'a yazan/silen çağrı YOKTUR."""
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import _ortak as o
from . import istemci as ist
from . import kota
from . import saglik as _saglik

TTL = {"kanal": 1800, "videolar": 900, "listeler": 3600, "detay": 900, "abone": 3600, "liste_video": 900, "analiz": 3600, "saglik": 3600}
SHORT_AZAMI_SN = 180
SHORT_KESIN_SN = 60
VIDEO_PARTLARI = "snippet,statistics,contentDetails,status,fileDetails"
# Analytics trafik kaynağı değerleri (gerçek yanıttan doğrulandıkça genişler); bilinmeyen değer HAM gösterilir.
KAYNAK_ADLARI = {"ADVERTISING": "Reklam", "ANNOTATION": "Açıklama notu", "CAMPAIGN_CARD": "Kampanya kartı", "END_SCREEN": "Bitiş ekranı",
                 "EXT_URL": "Dış bağlantı", "HASHTAGS": "Hashtag sayfası", "LIVE_REDIRECT": "Canlı yönlendirme", "NOTIFICATION": "Bildirim",
                 "NO_LINK_EMBEDDED": "Gömülü (bağlantısız)", "NO_LINK_OTHER": "Doğrudan / bilinmeyen", "PLAYLIST": "Oynatma listesi",
                 "PROMOTED": "Tanıtım", "RELATED_VIDEO": "Önerilen video", "SHORTS": "Shorts akışı", "SOUND_PAGE": "Ses sayfası",
                 "SUBSCRIBER": "Abonelik akışı", "VIDEO_REMIXES": "Remix", "YT_CHANNEL": "Kanal sayfası", "YT_OTHER_PAGE": "Diğer YouTube sayfaları",
                 "YT_PLAYLIST_PAGE": "Oynatma listesi sayfası", "YT_SEARCH": "YouTube araması", "RELATED_VIDEO_SHORTS": "Shorts önerisi"}


def _onbellek(ad):
    p = o.klasor() / "onbellek"
    p.mkdir(parents=True, exist_ok=True)
    return p / ad


def _istemci(c=None):
    return c or ist.istemci_al()


def _sar(anahtar, dosya, uret, yenile=False, ttl=None):
    """Önbellekli çağrı. -> sözlük/liste sarmalayıcı: {'veri': ..., 'son_guncelleme': ISO, 'bayat': bool, 'hata': str|None, 'onbellekten': bool}"""
    yol = _onbellek(dosya)
    eski = o.json_oku(yol, None)
    simdi = time.time()
    if eski and not yenile and simdi - eski.get("t", 0) < (ttl or TTL[anahtar]):
        return {"veri": eski["veri"], "son_guncelleme": eski["zaman"], "bayat": False, "hata": None, "onbellekten": True}
    try:
        veri = uret()
    except Exception as e:      # noqa
        o.log.warning("kanal.%s: %s", anahtar, type(e).__name__)
        if eski:
            return {"veri": eski["veri"], "son_guncelleme": eski["zaman"], "bayat": True, "hata": type(e).__name__, "onbellekten": True}
        return {"veri": None, "son_guncelleme": None, "bayat": True, "hata": type(e).__name__, "onbellekten": False}
    z = o.simdi().isoformat(timespec="seconds")
    o.json_yaz(yol, {"t": simdi, "zaman": z, "veri": veri})
    return {"veri": veri, "son_guncelleme": z, "bayat": False, "hata": None, "onbellekten": False}


def _sure_sn(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def short_tespit(sure_sn, genislik=None, yukseklik=None):
    """-> (tur, kesin). tur 'short'|'video'. fileDetails (sahibe) varsa: süre<=180 ve dikey. Yoksa: <=60 sn short (kesin), 61-180 'short' ama
    kesin=False (arayüz 'belki Short' desin; yerel kayıt dikeyse yerel meta ile kesinleşir)."""
    if sure_sn <= 0 or sure_sn > SHORT_AZAMI_SN:
        return "video", True
    if genislik and yukseklik:
        return ("short" if yukseklik > genislik else "video"), True
    return "short", sure_sn <= SHORT_KESIN_SN


def _boyut_fd(v):
    try:
        s = v["fileDetails"]["videoStreams"][0]
        w, h = int(s["widthPixels"]), int(s["heightPixels"])
        if str(s.get("rotation", "")).lower() in ("clockwise", "counterclockwise"):
            w, h = h, w
        return w, h
    except (KeyError, IndexError, ValueError, TypeError):
        return None, None


def _yerel_bilgi():
    try:
        from .. import yayin_klasoru
        return {x["video_id"]: x for x in yayin_klasoru.listele("atilan") if x.get("video_id")}
    except Exception:       # noqa
        return {}


def _video_sozlugu(v, yerel):
    s, st, cd = v.get("statistics", {}), v.get("status", {}), v.get("contentDetails", {})
    sure = _sure_sn(cd.get("duration"))
    w, h = _boyut_fd(v)
    y = yerel.get(v["id"])
    if not (w and h) and y and y.get("dikey") is not None and SHORT_KESIN_SN < sure <= SHORT_AZAMI_SN:
        w, h = (1, 2) if y["dikey"] else (2, 1)      # yerel kopya dikeyse Short say
    tur, kesin = short_tespit(sure, w, h)
    yol = y["video"] if y and Path(y["video"]).is_file() else None
    th = (v["snippet"].get("thumbnails") or {})
    return {"id": v["id"], "baslik": v["snippet"].get("title", ""), "tarih": v["snippet"].get("publishedAt"), "sure_sn": sure,
            "gizlilik": st.get("privacyStatus"), "isleme": st.get("uploadStatus"), "tur": tur, "short_kesin": kesin,
            "genislik": w, "yukseklik": h, "izlenme": int(s.get("viewCount", 0)), "begeni": int(s.get("likeCount", 0)),
            "yorum": int(s.get("commentCount", 0)), "kucuk_resim_url": (th.get("medium") or th.get("default") or {}).get("url"),
            "url": "https://www.youtube.com/watch?v=" + v["id"], "yerel_yol": yol}


# ------------------------------------------------------------------ resim önbelleği (günde en çok 1 yenileme)
def _resim_indir(url, ad):
    """-> yerel yol | None. Dosya 24 saatten yeniyse indirilmez."""
    if not url:
        return None
    yol = _onbellek(ad)
    if yol.is_file() and time.time() - yol.stat().st_mtime < 86400:
        return str(yol)
    try:
        r = ist.kimlik.requests_oturumu().get(url, timeout=20)
        if r.status_code == 200 and r.content:
            yol.write_bytes(r.content)
            return str(yol)
    except Exception as e:      # noqa
        o.log.info("resim indirilemedi: %s", type(e).__name__)
    return str(yol) if yol.is_file() else None


# ------------------------------------------------------------------ 1) kanal bilgisi
def _kanal_uret(c):
    if c.taklit:
        d = c.kanal()
        return {"kanal_id": d["kanal_id"], "ad": d["kanal_adi"], "handle": "@taklit", "aciklama": "", "avatar_url": None, "banner_url": None,
                "abone": d["abone"], "abone_gizli": False, "video_sayisi": d["video_sayisi"], "izlenme": d["izlenme"],
                "yukleme_listesi": d["yukleme_listesi"], "taklit": True}
    r = c.yt.channels().list(part="snippet,statistics,contentDetails,brandingSettings", mine=True).execute()
    kota.harca("channels.list")
    if not r.get("items"):
        raise LookupError("kanal yok")
    k = r["items"][0]
    s, sn = k.get("statistics", {}), k["snippet"]
    th = sn.get("thumbnails") or {}
    return {"kanal_id": k["id"], "ad": sn.get("title"), "handle": sn.get("customUrl"), "aciklama": sn.get("description", ""),
            "avatar_url": (th.get("medium") or th.get("default") or {}).get("url"),
            "banner_url": ((k.get("brandingSettings") or {}).get("image") or {}).get("bannerExternalUrl"),
            "abone": int(s.get("subscriberCount", 0)), "abone_gizli": bool(s.get("hiddenSubscriberCount")),
            "video_sayisi": int(s.get("videoCount", 0)), "izlenme": int(s.get("viewCount", 0)),
            "yukleme_listesi": k["contentDetails"]["relatedPlaylists"].get("uploads"), "taklit": False}


def kanal_bilgisi(yenile=False, istemci=None):
    """-> {ad, handle, aciklama, kanal_id, abone, abone_gizli, video_sayisi, izlenme, avatar_yol, banner_yol, avatar_url, banner_url,
    yukleme_listesi, taklit, son_guncelleme, bayat, hata}. Hata + önbellek yoksa ad None. 1 kota birimi / yenileme."""
    c = _istemci(istemci)
    r = _sar("kanal", "kanal.json", lambda: _kanal_uret(c), yenile)
    d = dict(r["veri"] or {"ad": None})
    if r["veri"]:       # ağ yalnız dosya yoksa ya da 24 saatten eskiyse kullanılır
        d["avatar_yol"] = _resim_indir(d.get("avatar_url"), "avatar.img")
        bu = d.get("banner_url")
        d["banner_yol"] = _resim_indir((bu + "=w1707") if bu and "=" not in bu else bu, "banner.img")
    d.update(son_guncelleme=r["son_guncelleme"], bayat=r["bayat"], hata=r["hata"])
    return d


# ------------------------------------------------------------------ 2) videolar
def _videolar_uret(c, en_cok):
    if c.taklit:
        out = []
        for v in c.videolar(en_cok):
            out.append({"id": v["id"], "baslik": v["baslik"], "tarih": v["tarih"], "sure_sn": 30, "gizlilik": v["gizlilik"], "isleme": "processed",
                        "tur": "short", "short_kesin": True, "genislik": 1080, "yukseklik": 1920, "izlenme": v["izlenme"], "begeni": v["begeni"],
                        "yorum": v["yorum"], "kucuk_resim_url": None, "url": v["url"], "yerel_yol": None})
        return out
    kb = o.json_oku(_onbellek("kanal.json"), None)
    pl = (kb["veri"] if kb else _kanal_uret(c))["yukleme_listesi"]
    return _liste_video_getir(c, pl, en_cok)


def _liste_video_getir(c, liste_id, en_cok):
    """playlistItems.list (1/50 sayfa) + videos.list (1/50) -> video sözlükleri (gizlilik, short tespiti dahil)."""
    ids, sayfa = [], None
    while len(ids) < en_cok:
        kw = {"part": "contentDetails", "playlistId": liste_id, "maxResults": 50}
        if sayfa:
            kw["pageToken"] = sayfa
        r = c.yt.playlistItems().list(**kw).execute()
        kota.harca("playlistItems.list")
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        sayfa = r.get("nextPageToken")
        if not sayfa:
            break
    ids = ids[:en_cok]
    out = []
    yerel = _yerel_bilgi()
    for i in range(0, len(ids), 50):
        r = c.yt.videos().list(part=VIDEO_PARTLARI, id=",".join(ids[i:i + 50])).execute()
        kota.harca("videos.list")
        out += [_video_sozlugu(v, yerel) for v in r.get("items", [])]
    return out


def videolar(tur="hepsi", yenile=False, en_cok=200, istemci=None):
    """tur: 'hepsi' | 'video' | 'short' (gizli/liste dışı dahil; 'short' kesin olmayanları da içerir, her kayıtta short_kesin var).
    -> {'liste': [{id, baslik, tarih, sure_sn, gizlilik, isleme, tur, short_kesin, genislik, yukseklik, izlenme, begeni, yorum, kucuk_resim_url,
    url, yerel_yol}], 'toplam', son_guncelleme, bayat, hata}. Yeniden eskiye. 2 birim / 50 video."""
    c = _istemci(istemci)
    r = _sar("videolar", "videolar.json", lambda: _videolar_uret(c, en_cok), yenile)
    liste = r["veri"] or []
    yerel = _yerel_bilgi()          # yerel_yol önbellekteki değerden taze olsun
    for v in liste:
        y = yerel.get(v["id"])
        v["yerel_yol"] = y["video"] if y and Path(y["video"]).is_file() else None
    liste = sorted(liste, key=lambda v: v.get("tarih") or "", reverse=True)
    if tur in ("video", "short"):
        liste = [v for v in liste if v["tur"] == tur]
    return {"liste": liste, "toplam": len(liste), "son_guncelleme": r["son_guncelleme"], "bayat": r["bayat"], "hata": r["hata"]}


# ------------------------------------------------------------------ 3) oynatma listeleri
def _listeler_uret(c):
    if c.taklit:
        return []
    out, sayfa = [], None
    while True:
        kw = {"part": "snippet,contentDetails,status", "mine": True, "maxResults": 50}
        if sayfa:
            kw["pageToken"] = sayfa
        r = c.yt.playlists().list(**kw).execute()
        kota.harca("playlists.list")
        for p in r.get("items", []):
            th = p["snippet"].get("thumbnails") or {}
            out.append({"id": p["id"], "baslik": p["snippet"].get("title", ""), "aciklama": p["snippet"].get("description", ""),
                        "video_sayisi": int(p.get("contentDetails", {}).get("itemCount", 0)), "gizlilik": (p.get("status") or {}).get("privacyStatus"),
                        "kucuk_resim_url": (th.get("medium") or th.get("default") or {}).get("url"),
                        "url": "https://www.youtube.com/playlist?list=" + p["id"]})
        sayfa = r.get("nextPageToken")
        if not sayfa:
            return out


def oynatma_listeleri(yenile=False, istemci=None):
    """-> {'liste': [{id, baslik, aciklama, video_sayisi, gizlilik, kucuk_resim_url, url}], son_guncelleme, bayat, hata}. 1 birim."""
    c = _istemci(istemci)
    r = _sar("listeler", "listeler.json", lambda: _listeler_uret(c), yenile)
    return {"liste": r["veri"] or [], "son_guncelleme": r["son_guncelleme"], "bayat": r["bayat"], "hata": r["hata"]}


# ------------------------------------------------------------------ 4) video detayı + Analytics
def _rapor(c, **kw):
    a = c.analytics_servisi()
    r = a.reports().query(ids="channel==MINE", **kw).execute()
    kota.harca("analytics.query")
    return r


def _detay_uret(c, video_id):
    if c.taklit:
        v = next((x for x in c.videolar(50) if x["id"] == video_id), None)
        if not v:
            raise LookupError("video yok")
        return {"video": {"id": v["id"], "baslik": v["baslik"], "tarih": v["tarih"], "gizlilik": v["gizlilik"], "tur": "short", "short_kesin": True,
                          "sure_sn": 30, "izlenme": v["izlenme"], "begeni": v["begeni"], "yorum": v["yorum"], "url": v["url"],
                          "kucuk_resim_url": None, "yerel_yol": None},
                "analytics": None, "analytics_hata": "taklit", "trafik": [], "gunluk": []}
    r = c.yt.videos().list(part=VIDEO_PARTLARI, id=video_id).execute()
    kota.harca("videos.list")
    if not r.get("items"):
        raise LookupError("video yok")
    v = r["items"][0]
    sz = _video_sozlugu(v, _yerel_bilgi())
    sz["aciklama"] = v["snippet"].get("description", "")
    sz["etiketler"] = v["snippet"].get("tags", [])
    out = {"video": sz, "analytics": None, "analytics_hata": None, "trafik": [], "gunluk": []}
    bas = (sz["tarih"] or "2005-04-24")[:10]
    bit = datetime.now().strftime("%Y-%m-%d")
    try:
        t = _rapor(c, startDate=bas, endDate=bit, filters="video==" + video_id,
                   metrics="views,likes,subscribersGained,estimatedMinutesWatched,averageViewDuration")
        sat = (t.get("rows") or [[0, 0, 0, 0, 0]])[0]
        out["analytics"] = {"izlenme": sat[0], "begeni": sat[1], "abone_kazanc": sat[2], "izlenen_dakika": sat[3], "ort_izlenme_sn": sat[4]}
        k = _rapor(c, startDate=bas, endDate=bit, filters="video==" + video_id, dimensions="insightTrafficSourceType",
                   metrics="views,estimatedMinutesWatched", sort="-views")
        out["trafik"] = [{"kaynak_ham": r_[0], "kaynak": KAYNAK_ADLARI.get(r_[0], r_[0]), "izlenme": r_[1], "dakika": r_[2]} for r_ in k.get("rows", [])]
        g = _rapor(c, startDate=max(bas, (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")), endDate=bit, filters="video==" + video_id,
                   dimensions="day", metrics="views", sort="day")
        out["gunluk"] = [{"gun": r_[0], "izlenme": r_[1]} for r_ in g.get("rows", [])]
    except Exception as e:      # noqa
        out["analytics_hata"] = type(e).__name__
    return out


def video_detay(video_id, yenile=False, istemci=None):
    """-> {'video': {id, baslik, aciklama, etiketler, tarih, sure_sn, gizlilik, tur, short_kesin, izlenme, begeni, yorum, url, kucuk_resim_url,
    yerel_yol (program içinde mpv ile oynat; None=yerel kopya yok)}, 'analytics': {izlenme, begeni, abone_kazanc, izlenen_dakika, ort_izlenme_sn}|None,
    'analytics_hata': str|None, 'trafik': [{kaynak_ham, kaynak (Türkçe/ham), izlenme, dakika}], 'gunluk': [{gun, izlenme}] (son 90 gün),
    'analytics_not': 'Analytics verisi 1-3 gün gecikmeli', son_guncelleme, bayat, hata}. ~4 birim (1 Data + 3 Analytics)."""
    if not re.fullmatch(r"[\w-]{6,20}", video_id or ""):
        raise ValueError("Geçersiz video kimliği.")
    c = _istemci(istemci)
    r = _sar("detay", "detay_%s.json" % video_id, lambda: _detay_uret(c, video_id), yenile)
    d = r["veri"] or {"video": None, "analytics": None, "analytics_hata": None, "trafik": [], "gunluk": []}
    if d.get("video"):
        y = _yerel_bilgi().get(video_id)
        d["video"]["yerel_yol"] = y["video"] if y and Path(y["video"]).is_file() else None
    d.update(analytics_not="Analytics verisi 1-3 gün gecikmeli gelir.", son_guncelleme=r["son_guncelleme"], bayat=r["bayat"], hata=r["hata"])
    return d


# ------------------------------------------------------------------ 5) abone kaynakları
def _abone_uret(c, gun):
    if c.taklit:
        return []
    bit = datetime.now().strftime("%Y-%m-%d")
    bas = (datetime.now() - timedelta(days=gun)).strftime("%Y-%m-%d")
    r = _rapor(c, startDate=bas, endDate=bit, dimensions="video", metrics="subscribersGained,subscribersLost,views", sort="-subscribersGained", maxResults=25)
    satirlar = [x for x in r.get("rows", []) if x[1] or x[2]]
    basliklar = {v["id"]: v["baslik"] for v in (o.json_oku(_onbellek("videolar.json"), {}) or {}).get("veri", []) or []}
    eksik = [x[0] for x in satirlar if x[0] not in basliklar][:50]
    if eksik:
        q = c.yt.videos().list(part="snippet", id=",".join(eksik)).execute()
        kota.harca("videos.list")
        basliklar.update({v["id"]: v["snippet"]["title"] for v in q.get("items", [])})
    return [{"video_id": x[0], "baslik": basliklar.get(x[0], x[0]), "abone_kazanc": x[1], "abone_kayip": x[2], "izlenme": x[3],
             "url": "https://www.youtube.com/watch?v=" + x[0]} for x in satirlar]


def abone_kaynaklari(gun=90, yenile=False, istemci=None):
    """Abonelerin hangi videodan geldiği (son `gun` gün, abone_kazanc'a göre çoktan aza, en çok 25).
    -> {'liste': [{video_id, baslik, abone_kazanc, abone_kayip, izlenme, url}], 'toplam_kazanc', 'not', son_guncelleme, bayat, hata}. ~1-2 birim."""
    c = _istemci(istemci)
    r = _sar("abone", "abone_%d.json" % gun, lambda: _abone_uret(c, gun), yenile)
    l = r["veri"] or []
    return {"liste": l, "toplam_kazanc": sum(x["abone_kazanc"] for x in l), "not": "Analytics verisi 1-3 gün gecikmeli; abone kaynağı kanal/hesap bazında bölünemez.",
            "son_guncelleme": r["son_guncelleme"], "bayat": r["bayat"], "hata": r["hata"]}


# ------------------------------------------------------------------ 6) oynatma listesi videoları
def oynatma_listesi_videolari(liste_id, yenile=False, en_cok=200, istemci=None):
    """Bir oynatma listesindeki videolar, LİSTE SIRASIYLA (yeniden sıralanmaz).
    -> {'liste': [yt_videolar ile aynı alanlar], 'toplam', son_guncelleme, bayat, hata}. 2 birim / 50 video (playlistItems 1 + videos 1).
    Gizli/silinmiş video videos.list'te dönmeyebilir (listede olmaz). Taklit modda boş."""
    if not re.fullmatch(r"[\w-]{6,64}", liste_id or ""):
        raise ValueError("Geçersiz liste kimliği.")
    c = _istemci(istemci)

    def uret():
        return [] if c.taklit else _liste_video_getir(c, liste_id, en_cok)
    r = _sar("liste_video", "liste_video_%s.json" % liste_id, uret, yenile)
    liste = r["veri"] or []
    yerel = _yerel_bilgi()
    for v in liste:
        y = yerel.get(v["id"])
        v["yerel_yol"] = y["video"] if y and Path(y["video"]).is_file() else None
    return {"liste": liste, "toplam": len(liste), "son_guncelleme": r["son_guncelleme"], "bayat": r["bayat"], "hata": r["hata"]}


# ------------------------------------------------------------------ 7) kanal analizi
def _analiz_uret(c, gun):
    if c.taklit:
        return {"gunluk": [], "trafik": [], "son_veri_gunu": None}
    bit = datetime.now().strftime("%Y-%m-%d")
    bas = (datetime.now() - timedelta(days=gun)).strftime("%Y-%m-%d")
    g = _rapor(c, startDate=bas, endDate=bit, dimensions="day", metrics="views,subscribersGained,subscribersLost", sort="day")
    gunluk = [{"gun": r_[0], "izlenme": r_[1], "abone_kazanc": r_[2], "abone_kayip": r_[3]} for r_ in g.get("rows", [])]
    k = _rapor(c, startDate=bas, endDate=bit, dimensions="insightTrafficSourceType", metrics="views,estimatedMinutesWatched", sort="-views")
    trafik = [{"kaynak_ham": r_[0], "kaynak": KAYNAK_ADLARI.get(r_[0], r_[0]), "izlenme": r_[1], "dakika": r_[2]} for r_ in k.get("rows", [])]
    return {"gunluk": gunluk, "trafik": trafik, "son_veri_gunu": gunluk[-1]["gun"] if gunluk else None}


def kanal_analiz(gun=28, yenile=False, istemci=None):
    """Kanal geneli son `gun` gün (1-365).
    -> {'gunluk': [{gun 'YYYY-MM-DD', izlenme, abone_kazanc, abone_kayip}] eskiden yeniye, 'trafik': [{kaynak_ham, kaynak (bilinmeyen HAM), izlenme, dakika}] çoktan aza,
    'son_veri_gunu': 'YYYY-MM-DD'|None (Analytics gecikmesi: bundan sonraki günler henüz yok; gunluk'ta olmayan gün = veri yok, 0 değil),
    'analytics_not', son_guncelleme, bayat, hata}. 2 Analytics sorgusu (Data kotasından 0 birim). Önbellek 1 sa. Kanal 0 videolu ise listeler boş gelir (normal)."""
    gun = max(1, min(365, int(gun)))
    c = _istemci(istemci)
    r = _sar("analiz", "analiz_%d.json" % gun, lambda: _analiz_uret(c, gun), yenile)
    d = r["veri"] or {"gunluk": [], "trafik": [], "son_veri_gunu": None}
    return {"gunluk": d["gunluk"], "trafik": d["trafik"], "son_veri_gunu": d["son_veri_gunu"],
            "analytics_not": "Analytics verisi 1-3 gün gecikmeli gelir; son veri gününden sonrası henüz yok.",
            "son_guncelleme": r["son_guncelleme"], "bayat": r["bayat"], "hata": r["hata"]}


# ------------------------------------------------------------------ 8) kanal sağlığı (gizli engel belirtileri, D19)
SAGLIK_GUN = 56


def _saglik_uret(c):
    if c.taklit:
        return {"satirlar": []}
    bit = datetime.now().strftime("%Y-%m-%d")
    bas = (datetime.now() - timedelta(days=SAGLIK_GUN)).strftime("%Y-%m-%d")
    r = _rapor(c, startDate=bas, endDate=bit, dimensions="day,insightTrafficSourceType", metrics="views", sort="day")
    return {"satirlar": [list(x) for x in r.get("rows", [])]}


def kanal_saglik(yenile=False, istemci=None):
    """Son 56 günün günlük trafik kaynaklarından gizli engel BELİRTİLERİ (seçili döneme bağlı değil).
    -> saglik.saglik_degerlendir() sözlüğü + son_guncelleme, bayat, hata. 1 Analytics sorgusu (Data kotasından 0 birim). Önbellek 1 sa."""
    c = _istemci(istemci)
    r = _sar("saglik", "saglik.json", lambda: _saglik_uret(c), yenile)
    d = _saglik.saglik_degerlendir((r["veri"] or {}).get("satirlar") or [])
    d.update(son_guncelleme=r["son_guncelleme"], bayat=r["bayat"], hata=r["hata"])
    return d
