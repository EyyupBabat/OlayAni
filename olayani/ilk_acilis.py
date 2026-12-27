"""İlk açılış (kurulum) servisi: arayüzdeki ilk açılış rehberi için adım listesi, Kick anahtar doğrulama+kayıt, bitti bayrağı.
Qt'ye bağlı değil. Şemalar: docs/servis_api.md -> 'v5 ilk açılış'. Bayrak/önbellek: data/ilk_acilis.json (depoya girmez).
Ağ çağrıları servis._oturum() (olayani/ag.py, proxy ayarı) ile yapılır; kurulum_durumu() AĞ KULLANMAZ (hızlı)."""
import hashlib
import time

from . import durum as dr
from . import kurulum_oto, sistem
from .kick_api import KOK

DOSYA = KOK / "data" / "ilk_acilis.json"
KICK_ANAHTARLARI = ("KICK_CLIENT_ID", "KICK_CLIENT_SECRET")


def _servis():
    from . import servis
    return servis


def _oku():
    d = dr.json_oku(DOSYA)
    return d if isinstance(d, dict) else {}


def _yaz(**alan):
    dr.atomik_yaz(DOSYA, {**_oku(), **alan})


def _imza(k_id, k_gizli):
    """Doğrulanan anahtar çiftinin geri döndürülemez özeti (anahtar değişince doğrulama düşsün diye)."""
    return hashlib.sha256(f"{k_id}\0{k_gizli}".encode()).hexdigest()[:24]


def _kick_kimligi():
    k_id, k_gizli = sistem.kick_kimligi()
    return (k_id or ""), (k_gizli or "")


def kick_anahtar_dogrula(client_id, client_secret):
    """Kick'e client_credentials ile sorar; geçerliyse mevcut güvenli yola kaydeder (.env 0600; anahtar deposunda eski değer varsa o da güncellenir).
    -> {'gecerli': bool, 'hata_metni': str (sade Türkçe; geçerliyse '')}. Değerler loglanmaz. Ağ kullanır -> thread'de çağır."""
    client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
    r = _servis().kick_anahtar_kaydet(client_id, client_secret)      # doğrular, geçerliyse .env'e yazar
    if not r.get("ok"):
        return {"gecerli": False, "hata_metni": r.get("neden") or "Anahtarlar doğrulanamadı."}
    for ad, deger in zip(KICK_ANAHTARLARI, (client_id, client_secret)):
        try:
            if sistem.gizli_oku(ad):                 # öncelik gizli depodadır; eski değer yeniyi gölgelemesin
                sistem.gizli_yaz(ad, deger)
        except Exception:      # noqa
            pass
    _yaz(kick_dogrulandi=_imza(client_id, client_secret), kick_dogrulama_zamani=int(time.time()))
    return {"gecerli": True, "hata_metni": ""}


def ilk_acilis_bitti():
    return bool(_oku().get("bitti"))


def ilk_acilis_tamamla():
    _yaz(bitti=True, bitis_zamani=int(time.time()))
    return True


def _gecmis_var():
    for yol, desen in ((KOK / "data" / "chat_logs", "*/*.jsonl"), (KOK / "output", "*/*_*")):
        try:
            if next(yol.glob(desen), None) is not None:
                return True
        except OSError:
            pass
    return False


def eski_kullanici_kurulu():
    """Yalnız okur, ağ yok: Kick anahtarları kayıtlı + en az bir yayıncı + daha önce chat kaydı/olay klasörü varsa True
    (sihirbazdan önceki sürümden gelen, fiilen kurulu kullanıcı)."""
    k_id, k_gizli = _kick_kimligi()
    if not (k_id and k_gizli):
        return False
    try:
        if not _servis().ayarlari_oku().yayincilar:
            return False
    except Exception:      # noqa
        return False
    return _gecmis_var()


def _adim(kimlik, baslik, tamam, ayrinti, istege_bagli=False):
    return {"kimlik": kimlik, "baslik": baslik, "tamam": bool(tamam), "ayrinti": ayrinti, "istege_bagli": istege_bagli}


def _eksikler(ad_tamam):
    return [ad for ad, t in ad_tamam if not t]


def kurulum_durumu():
    """-> [{kimlik, baslik, tamam: bool, ayrinti: str, istege_bagli: bool}] sırayla: araclar, modeller, kick_anahtar, webhook, yayinci, youtube.
    Ağ yok, hızlı. Zorunlu adımların hepsi tamam ise program kullanıma hazırdır."""
    adimlar = []
    # araçlar
    mpv = bool(sistem.arac_bul("mpv")) or kurulum_oto._sistem_tamam()
    arac = [("ffmpeg", bool(sistem.arac_bul("ffmpeg"))), ("ffprobe", bool(sistem.arac_bul("ffprobe"))),
            ("yt-dlp", bool(sistem.arac_bul("yt-dlp") or kurulum_oto._modul("yt_dlp"))), ("mpv", mpv)]
    try:
        from .analiz import modeller as M
        llama = bool(M.yol("llama_cpp"))
        whisper, gemma = bool(M.yol("whisper")), bool(M.yol("gemma"))
    except Exception:      # noqa
        llama = whisper = gemma = False
    arac.append(("llama.cpp", llama))
    eks = _eksikler(arac)
    adimlar.append(_adim("araclar", "Gerekli araçlar", not eks, "Hepsi kurulu." if not eks else "Eksik: " + ", ".join(eks)))
    # modeller
    mod = [("konuşma tanıma", whisper), ("yapay zekâ yorumcusu", gemma)]
    eks = _eksikler(mod)
    adimlar.append(_adim("modeller", "Yapay zekâ modelleri", not eks, "İndirildi." if not eks else "İndirilmemiş: " + ", ".join(eks)))
    # Kick anahtarları
    k_id, k_gizli = _kick_kimligi()
    if not (k_id and k_gizli):
        adimlar.append(_adim("kick_anahtar", "Kick anahtarları", False, "Client ID ve Client Secret girilmemiş."))
    elif _oku().get("kick_dogrulandi") == _imza(k_id, k_gizli):
        adimlar.append(_adim("kick_anahtar", "Kick anahtarları", True, "Girildi ve Kick tarafından doğrulandı."))
    else:
        adimlar.append(_adim("kick_anahtar", "Kick anahtarları", False, "Girilmiş ama henüz doğrulanmadı."))
    # webhook adresi
    try:
        url = _servis().tunel_durum().webhook_url
    except Exception:      # noqa
        url = ""
    adimlar.append(_adim("webhook", "Webhook adresi", bool(url), "Adres hazır." if url else "Adres henüz oluşmadı (sabit adres/tünel kurulmadı)."))
    # yayıncı
    try:
        sayi = len(_servis().ayarlari_oku().yayincilar)
    except Exception:      # noqa
        sayi = 0
    adimlar.append(_adim("yayinci", "Yayıncı", sayi > 0, f"{sayi} yayıncı ekli." if sayi else "Henüz yayıncı eklenmedi."))
    # YouTube (isteğe bağlı)
    try:
        from .youtube import kimlik
        yt = bool(kimlik.durum().get("bagli"))
    except Exception:      # noqa
        yt = False
    adimlar.append(_adim("youtube", "YouTube bağlantısı", yt, "Bağlı." if yt else "Bağlı değil (isteğe bağlı; sonra da bağlanabilir).", True))
    return adimlar
