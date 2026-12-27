# Mantık cumakaya0000/kick (Apache-2.0) YouTube servislerinden uyarlanmıştır; kod yeniden yazılmıştır.
"""Yükleme yürütücüsü. yukle_baslat(is_id)'yi kullanıcı 'Yükle'si, kuyruk.zamanlayici_tik (kullanıcının verdiği saat) ya da kullanıcının
açtığı otomatik yükleme (otomatik.py, ayrı süreç) çağırır. Süren yükleme data/youtube/yukleme.kilit ile süreçler arası tektir. Resumable (≈10 MB parça, oturum adresi diskte), hata → üstel bekleme. Tek seferde tek yükleme. Silme çağrısı YOK."""
import os
import threading
import time

from .. import sistem
from ..kilit import Kilit, tutuluyor
from . import _ortak as o
from . import istemci as ist
from . import kimlik, kuyruk

_calisan = {}     # is_id -> {'thread','iptal': Event,'tur': None|'iptal'|'durdur'}
_SON = {"t": 0.0}


class HesapYok(Exception):
    pass


def calisiyor_mu(is_id=None):
    with o.KIL:
        return (is_id in _calisan) if is_id else bool(_calisan)


def _kilit_yolu():
    return o.klasor() / "yukleme.kilit"


def baska_surecte_mi(is_):
    """Bu işi ŞU AN başka bir süreç (otomatik yükleme ya da pencere) mi yüklüyor? Kilit süreç ölünce kendiliğinden bırakılır."""
    return is_.get("pid") not in (None, os.getpid()) and tutuluyor(_kilit_yolu())


def yukleme_istemcisi():
    """Taklit (OLAYANI_YOUTUBE_TAKLIT=1) ya da GERÇEK bağlı hesap. Hesap yokken yükleme için sahte istemci KULLANILMAZ (HesapYok)."""
    if o.taklit_istendi():
        return ist.TaklitIstemci()
    c = kimlik.kimlik_bilgisi()
    if not c:
        raise HesapYok("YouTube hesabı bağlı değil (ya da bağlantı düştü). Ayarlar'dan bağlan.")
    return ist.GercekIstemci(c)


def dogrula(is_):
    """Hata listesi (boşsa geçerli). Başlık ≤100, açıklama ≤5000, etiketler ≤500 karakter, video var."""
    h = []
    v = is_.get("video")
    if not v or not os.path.isfile(v):
        h.append("Video dosyası diskte bulunamadı.")
    elif os.path.getsize(v) == 0:
        h.append("Video dosyası boş (0 bayt).")
    b = (is_.get("baslik") or "").strip()
    if not b:
        h.append("Başlık boş olamaz.")
    elif len(b) > 100:
        h.append("Başlık 100 karakteri aşıyor.")
    if len(is_.get("aciklama") or "") > 5000:
        h.append("Açıklama 5000 karakteri aşıyor.")
    if sum(len(t) + 1 for t in (is_.get("etiketler") or [])) > 500:
        h.append("Etiketler toplam 500 karakteri aşıyor.")
    if is_.get("kucuk_resim") and (not os.path.isfile(is_["kucuk_resim"]) or os.path.getsize(is_["kucuk_resim"]) > 2 * 1024 * 1024):
        h.append("Küçük resim bulunamadı ya da 2 MB'dan büyük.")
    return h


def _isi_guncelle(is_id, **alan):
    with o.KIL:
        d = kuyruk._oku()
        for i in d["isler"]:
            if i["id"] == is_id:
                i.update(alan)
                kuyruk._yaz(d)
                return i


def yukle_baslat(is_id, kaynak="kullanici"):
    """Kullanıcının 'Yükle'si (ya da verdiği saat). -> {'ok': bool, 'neden': str}. Arka plan iş parçacığında çalışır."""
    with o.KIL:
        i = kuyruk.getir(is_id)
        if not i:
            return {"ok": False, "neden": "İş bulunamadı."}
        if i["durum"] in ("yukleniyor", "tamam"):
            return {"ok": False, "neden": "Bu iş zaten %s." % ("yükleniyor" if i["durum"] == "yukleniyor" else "tamamlandı")}
        kilit = Kilit(_kilit_yolu())
        if _calisan or not kilit.al():
            return {"ok": False, "neden": "Başka bir yükleme sürüyor; bitmesini bekle."}
        hatalar = dogrula(i)
        if hatalar:
            kilit.birak()
            _isi_guncelle(is_id, durum="hata", hata=" ".join(hatalar))
            return {"ok": False, "neden": " ".join(hatalar)}
        if not (o.taklit_istendi() or kimlik.durum()["durum"] == "bagli"):
            kilit.birak()
            return {"ok": False, "neden": "YouTube hesabı bağlı değil. Ayarlar'dan bağla."}
        k = {"iptal": threading.Event(), "tur": None, "kilit": kilit}
        t = threading.Thread(target=_calistir, args=(is_id, k, kaynak), daemon=True, name="youtube-yukleme")
        k["thread"] = t
        _calisan[is_id] = k
        _isi_guncelle(is_id, durum="yukleniyor", hata=None, istek=None, pid=os.getpid(), deneme=i.get("deneme", 0) + 1)
        t.start()
    return {"ok": True, "neden": ""}


def durdur_iste(is_id, tur="durdur"):
    with o.KIL:
        k = _calisan.get(is_id)
        if not k:
            i = next((x for x in kuyruk._oku()["isler"] if x["id"] == is_id), None)
            if i and i["durum"] == "yukleniyor" and baska_surecte_mi(i):      # öbür süreç ilerleme yazarken görür
                _isi_guncelle(is_id, istek=tur)
                return True
            return False
        k["tur"] = tur
        k["iptal"].set()
        return True


def yukle_durdur(is_id):
    """Yüklemeyi duraklatır (oturum saklanır; yukle_baslat ile kaldığı yerden sürer)."""
    return durdur_iste(is_id, "durdur")


def bekle(is_id, sn=30):
    """Testler için: yükleme iş parçacığı bitene dek bekler."""
    k = _calisan.get(is_id)
    if k:
        k["thread"].join(sn)


def _calistir(is_id, k, kaynak):
    try:
        i = kuyruk.getir(is_id)
        i["gizlilik_etkin"] = kuyruk.gizlilik_normalle(i["gizlilik"])      # HER ZAMAN private
        c = yukleme_istemcisi()

        def ilerleme(bayt, toplam):
            if time.time() - _SON["t"] > 0.4 or bayt >= toplam:
                _SON["t"] = time.time()
                g = _isi_guncelle(is_id, ilerleme={"bayt": bayt, "toplam": toplam, "yuzde": round(min(99.0, 100 * bayt / toplam) if bayt < toplam else 100.0, 1)})
                if bayt < toplam and (g is None or g.get("istek")):        # başka süreçten Durdur / Kuyruktan çıkar
                    k["tur"] = k["tur"] or ("iptal" if g is None else g["istek"])
                    k["iptal"].set()

        vid = c.yukle(i, ilerleme, k["iptal"], oturum_uri=i.get("oturum_uri"), uri_kaydet=lambda u: _isi_guncelle(is_id, oturum_uri=u))
        kr = None
        if i.get("kucuk_resim"):
            try:
                c.kucuk_resim(vid, i["kucuk_resim"])
                kr = "tamam"
            except Exception as e:      # noqa  (kapak hatası yüklemeyi bozmaz)
                kr = "hata: %s" % type(e).__name__
        lis = None
        if i.get("oynatma_listesi"):
            try:
                c.listeye_ekle(vid, i["oynatma_listesi"])
                lis = "tamam"
            except Exception as e:      # noqa  (liste hatası yüklemeyi bozmaz)
                lis = "hata: %s" % type(e).__name__
        _isi_guncelle(is_id, durum="tamam", video_id=vid, oynatma_listesi_durumu=lis, video_url="https://www.youtube.com/watch?v=" + vid, oturum_uri=None,
                      kucuk_resim_durumu=kr, taklit=bool(c.taklit), hata=None)
        o.jsonl_ekle(o.klasor() / "gecmis.jsonl", {"t": o.simdi().isoformat(timespec="seconds"), "olay": "yuklendi", "is_id": is_id,
                                                    "video_id": vid, "gizlilik": i["gizlilik_etkin"], "taklit": bool(c.taklit), "kaynak": kaynak})
        if i.get("yayin_klasoru"):
            try:
                from .. import yayin_klasoru
                yayin_klasoru.yuklendi_isaretle(i["yayin_klasoru"], vid)
            except Exception as e:      # noqa
                o.log.warning("yayinlar taşınamadı: %s", type(e).__name__)
        sistem.bildir("YouTube yükleme tamam", "%s (%s)" % (i["baslik"][:60], i["gizlilik_etkin"]))
    except ist.Iptal:
        if k["tur"] == "iptal":
            pass        # kuyruk.iptal işi zaten listeden çıkarıyor
        else:
            _isi_guncelle(is_id, durum="durdu")
    except ist.Kesildi as e:
        _isi_guncelle(is_id, durum="kesildi", hata=str(e))
    except HesapYok as e:
        _isi_guncelle(is_id, durum="hata", hata=str(e))
    except Exception as e:      # noqa
        mesaj = _hata_metni(e)
        if "invalid_grant" in str(e) or "401" in mesaj:
            kimlik.yeniden_baglan_isaretle("Yükleme sırasında yetki reddedildi.")
        _isi_guncelle(is_id, durum="hata", hata=mesaj)
    finally:
        with o.KIL:
            _calisan.pop(is_id, None)
            k["kilit"].birak()


def _hata_metni(e):
    s = str(e)
    if "quotaExceeded" in s or "uploadLimitExceeded" in s:
        return "Günlük YouTube kotası/yükleme sınırı doldu. Yarın tekrar dene (Pasifik gece yarısı sıfırlanır)."
    return "%s: %s" % (type(e).__name__, s[:200])
