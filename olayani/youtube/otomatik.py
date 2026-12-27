"""Otomatik yükleme (kullanıcı kararı 27 Ara 2026): 'Videoluk' olay → oto edit → kapak → başlık/açıklama/hashtag → YouTube'a GİZLİ yükleme.

  python -m olayani.youtube.otomatik     bekleyen olayları sırayla işler ve kapanır (tek kopya kilidi; düşük öncelik)
  tetikle()                              ayar açıksa ve iş varsa yukarıdaki süreci başlatır. Çağıranlar: analiz/birlesik.py (puan yazılınca),
                                         arayüz (5 dk'da bir: bağlantı/kota düzelince yeniden denensin)
Ayar (config.yaml youtube:)  oto_yukle (varsayılan KAPALI) · oto_yukle_baslangic (açıldığı an; ESKİ olaylar yüklenmez) · oto_yukle_gunluk (5)
                             · oto_yukle_puan (0 = Videoluk eşiği)
Kayıt: data/youtube/otomatik.json {olaylar: {olay_id: {durum, neden, ad, is_id, video_id, deneme, t}}} — kuyruk temizlense de aynı olay iki kez gitmez.
  durum: hazirlaniyor | bekliyor (geçici engel: bağlantı, kota, internet; sonra sürer) | yuklendi | atlandi | hata (DENEME kez olmadı)
Metin kuralı: yapay zekânın yazdığı başlık/kanca KULLANILMAZ (olmamış şeyi olmuş gibi yazabiliyor). Başlık konuşmadan alıntıdır; uygun alıntı
yoksa nötr şablon. Yayımlamak (herkese açmak) her zaman kullanıcıda: gizlilik kuyruk.gizlilik_normalle ile private."""
import logging
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .. import sistem
from ..kilit import Kilit, tutuluyor
from . import _ortak as o
from . import etiket, kimlik, kota, kuyruk, oneri, sablon, yukleme

log = logging.getLogger("youtube.otomatik")
DENEME, EN_ESKI_SN, GUNLUK, AYNI_AN_SN = 3, 48 * 3600, 5, 60
BITMIS = ("yuklendi", "atlandi", "hata")
YUKLEME_BEKLE_SN = 3 * 3600


class Bekle(Exception):
    """Geçici engel: olay 'bekliyor' kalır, sonraki turda sürer."""


# ---------------------------------------------------------------- ayar + kayıt
def ayar():
    c = o.ayar()

    def sayi(ad, varsayilan, en_cok):
        v = c.get(ad)
        return max(0, min(en_cok, v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else varsayilan
    try:
        bas = datetime.fromisoformat(str(c.get("oto_yukle_baslangic") or "")).timestamp()
    except ValueError:
        bas = None
    return {"acik": c.get("oto_yukle") is True, "baslangic": bas, "gunluk": int(sayi("oto_yukle_gunluk", GUNLUK, 50)), "puan": float(sayi("oto_yukle_puan", 0, 100))}


def _yol():
    return o.klasor() / "otomatik.json"


def kayitlar():
    return (o.json_oku(_yol(), {}) or {}).get("olaylar") or {}


def _kaydet(olay_id, **alan):
    with o.KIL:
        d = o.json_oku(_yol(), {}) or {}
        k = d.setdefault("olaylar", {}).setdefault(olay_id, {"deneme": 0})
        k.update(alan, t=o.simdi().isoformat(timespec="seconds"))
        o.json_yaz(_yol(), d)
        return k


def _bugun_yuklenen():
    gun = o.simdi().strftime("%Y-%m-%d")
    return sum(1 for k in kayitlar().values() if k.get("durum") == "yuklendi" and str(k.get("t", "")).startswith(gun))


def durum():
    """Arayüz için: {acik, calisiyor, gunluk, bugun, bekleyen, son: {olay_id, durum, neden, ad, t}|None}"""
    a, k = ayar(), kayitlar()
    son = max(k.items(), key=lambda x: x[1].get("t") or "", default=None)
    return {**a, "calisiyor": tutuluyor(o.klasor() / "otomatik.kilit"), "bugun": _bugun_yuklenen(),
            "bekleyen": sum(1 for x in k.values() if x.get("durum") in ("bekliyor", "hazirlaniyor")), "son": {"olay_id": son[0], **son[1]} if son else None}


# ---------------------------------------------------------------- aday seçimi
def adaylar(simdi=None):
    """İşlenecek olaylar (puanı yüksek önce). Elenenlerin kalıcı nedeni kayda yazılır."""
    from .. import servis, yayin_klasoru
    a, simdi = ayar(), simdi or time.time()
    if not a["acik"] or a["baslangic"] is None:
        return []
    k = kayitlar()
    esik = a["puan"] or servis.videoluk_esigi()
    uygun = [d for d in servis.olaylari_puana_gore(gunler=3) if d["video_puani"] is not None and d["video_puani"] >= esik and d["olay"].olay_id]
    elle = [x for x in yayin_klasoru.listele()]
    elle_yol = {x.get("olay_klasoru") for x in elle}
    elle_id = {yayin_klasoru.meta_oku(x["ad"]).get("olay_id") for x in elle}
    alinan = [(d["olay"].yayinci, d["olay"].an) for d in uygun if (k.get(d["olay"].olay_id) or {}).get("durum") in ("yuklendi", "bekliyor", "hazirlaniyor")]
    out = []
    for d in uygun:
        ol = d["olay"]
        kay = k.get(ol.olay_id) or {}
        if kay.get("durum") in BITMIS or ol.an < a["baslangic"] or simdi - ol.an > EN_ESKI_SN or not ol.kesit_var:
            continue
        if not kay:
            neden = None
            if ol.etiket == "sahte":
                neden = "Sahte olarak işaretlenmiş."
            elif ol.klasor_yolu in elle_yol or ol.olay_id in elle_id:
                neden = "Zaten elle dışa aktarılmış."
            elif (Path(ol.klasor_yolu) / "edit" / "proje.json").is_file():
                neden = "Edit Konsolu'nda elle düzenleniyor."
            elif any(y == ol.yayinci and abs(t - ol.an) < AYNI_AN_SN for y, t in alinan):
                neden = "Aynı anın daha yüksek puanlı kesiti seçildi."
            if neden:
                _kaydet(ol.olay_id, durum="atlandi", neden=neden)
                continue
            alinan.append((ol.yayinci, ol.an))
        out.append(d)
    return out


# ---------------------------------------------------------------- metin
def _cumle(s):
    s = re.sub(r"\s+", " ", s).strip(" ,.-–—\"'“”")
    return {"i": "İ", "ı": "I"}.get(s[:1], s[:1].upper()) + s[1:]


def alinti_sec(klasor, saniye=None):
    """Konuşmadan başlık olacak kısa, temiz cümle ('' = yok). Olay anına yakın, 3-9 kelime, küfürsüz, tekrar/sayım değil."""
    from ..medya.edit_ai import _transkript_satirlari
    from ..uretim import hassas
    en, en_puan = "", -99.0
    for sn, metin in _transkript_satirlari(Path(klasor) / "transkript.txt"):
        m = _cumle(metin)
        kel = re.findall(r"[^\W\d_]+", etiket.kucuk(m))
        if not (3 <= len(kel) <= 9 and 12 <= len(m) <= 60) or len(set(kel)) < max(3, len(kel) - 1):
            continue
        if hassas.isaretler(m) or etiket.UYGUNSUZ.search(etiket.kucuk(m)) or oneri.denetle("baslik", m) or oneri.tekrar_mi("baslik", m):
            continue
        p = (1.5 if m.endswith("?") or "!" in m else 0) + (1 if 4 <= len(kel) <= 7 else 0) - (abs(sn - saniye) / 6 if saniye is not None else 0)
        if p > en_puan:
            en, en_puan = m, p
    return en


def metin_hazirla(klasor, deger=None, llm=None):
    """-> {baslik, aciklama, hashtagler, etiketler, kaynak: 'alinti'|'sablon'}. LLM yalnız hashtag/etiket fikri verir (dayanakli süzgeci)."""
    klasor, deger = Path(klasor), deger or {}
    b = oneri.olay_bilgisi(klasor)
    alinti = alinti_sec(klasor, deger.get("saniye"))
    t = oneri.taslak_uret(klasor, llm=llm)
    if alinti:
        baslik, kaynak = alinti, "alinti"
        if len(baslik) + len(b["ad"]) + 3 <= oneri.BASLIK_KISA_IPUCU:
            baslik = "%s | %s" % (baslik, b["ad"])
    else:
        baslik, kaynak = oneri._sec("baslik", oneri.BASLIK_KALIPLARI, b["ad"])[0], "sablon"
    kanca = ("“%s”\n%s" % (alinti, oneri._sec("giris", oneri.GIRIS_KALIPLARI, b["ad"])[0])) if alinti else oneri._sec("giris", oneri.GIRIS_KALIPLARI, b["ad"])[0]
    s = sablon.varsayilan_aciklama(b["slug"], kanca, klasor.parent.name, olay_klasoru=klasor, ozel=[h for h in t["hashtagler"][3:] if h not in etiket.HAVUZ])
    return {"baslik": baslik, "aciklama": s["aciklama"], "hashtagler": s["hashtagler"], "etiketler": oneri.etiketler_sec(b, s["hashtagler"]), "kaynak": kaynak}


# ---------------------------------------------------------------- işleme
def _baglanti_kontrol():
    if o.taklit_istendi():
        return
    if kimlik.durum()["durum"] != "bagli":
        raise Bekle("YouTube bağlı değil. YouTube sekmesinden yeniden bağlan; bekleyen videolar kendiliğinden yüklenir.")
    try:
        if kimlik.kimlik_bilgisi() is None:
            raise Bekle("YouTube bağlantısının süresi dolmuş. YouTube sekmesinden yeniden bağlan; bekleyen videolar kendiliğinden yüklenir.")
    except Bekle:
        raise
    except Exception as e:      # noqa  (ağ)
        raise Bekle("İnternete ulaşılamadı (%s)." % type(e).__name__)
    if kota.durum()["kalan"] < 200:
        raise Bekle("Bugünkü YouTube kotası doldu.")


def _dikey_render(klasor):
    """Oto edit planını Edit Konsolu'nun yerleşimiyle (oyun ekranı doldurur) render eder -> Path | None (olmazsa oto_edit.mp4 kullanılır).
    AI'ın kanca yazısı çıkarılır (gerçek kişi hakkında uydurabiliyor); edit/proje.json yazılmaz, kullanıcının düzenlemesine karışmaz."""
    from ..medya import edit_proje, edit_render, oyun_kadraj
    from ..medya.altyazi import metni_maskele
    try:
        p = edit_proje.oto_plandan_proje(klasor)
        p["yazilar"] = []
        for a in p["altyazi"]["parcalar"]:
            a["metin"] = metni_maskele(a["metin"])
        oyun_kadraj.kadraj_uygula(p, oyun_kadraj.oyun_kadrajla(klasor, p))
        cikti = klasor / "oto_yukleme.mp4"
        r = edit_render.render(klasor, p, cikti)
        if r["durum"] == "tamam" and cikti.is_file():
            return cikti
        log.warning("%s: dikey render olmadı: %s", klasor.name, r["hatalar"])
    except Exception as e:      # noqa
        log.warning("%s: dikey render olmadı: %s", klasor.name, e)
    return None


def _hazirla(d):
    """Oto edit + kapak + metin + dışa aktarma klasörü + kuyruk işi. -> (ad, is_id)"""
    from .. import servis_youtube, yayin_klasoru
    from ..medya import kapak, oto_edit
    ol, klasor = d["olay"], Path(d["olay"].klasor_yolu)
    r = oto_edit.kuyruk_girisi(klasor)
    video = klasor / "oto_edit.mp4"
    if r.get("durum") not in ("tamam", "atlandi") or not video.is_file():
        raise RuntimeError("Oto edit hazırlanamadı: " + str((r.get("hatalar") or [r.get("durum_not") or "bilinmeyen sorun"])[0])[:200])
    video = _dikey_render(klasor) or video
    m = metin_hazirla(klasor, d)
    kr = klasor / "kapak.jpg"
    if not kr.is_file():
        kapak.kapak_uret(klasor)
    ozet = yayin_klasoru.hazirla(klasor, video, kr if kr.is_file() else None,
                                 {"yayinci": ol.yayinci, "tarih": ol.tarih, "olay_id": ol.olay_id, "otomatik": True, "baslik": m["baslik"],
                                  "aciklama": m["aciklama"], "hashtagler": m["hashtagler"], "etiketler": m["etiketler"]})
    is_ = servis_youtube.yayin_kuyruga_ekle(ozet["ad"], otomatik=True)
    oneri.kullanildi_kaydet({"baslik": {"metin": m["baslik"], "kalip": m["kaynak"]}})
    return ozet["ad"], is_["id"]


def _yukle(is_id):
    """Kuyruktaki işi yükler ve bitmesini bekler. -> video_id | None (kullanıcı kuyruktan çıkardı)."""
    i = kuyruk.getir(is_id)
    if i is None:
        return None
    if i["durum"] == "durdu":
        raise Bekle("Yüklemeyi sen durdurdun; YouTube sekmesinden Devam'a bas.")
    if i["durum"] != "tamam":
        r = yukleme.yukle_baslat(is_id, kaynak="otomatik")
        if not r["ok"]:
            raise Bekle(r["neden"])
        yukleme.bekle(is_id, YUKLEME_BEKLE_SN)
        i = kuyruk.getir(is_id)
        if i is None:
            return None
    if i["durum"] == "tamam":
        return i["video_id"]
    neden = i.get("hata") or "Yükleme yarım kaldı."
    if i["durum"] in ("kesildi", "durdu", "yukleniyor") or "kota" in neden.lower() or "bağlı" in neden:
        raise Bekle(neden)
    raise RuntimeError(neden)


def isle(d):
    """Tek olay. -> son kayıt (dict)."""
    oid = d["olay"].olay_id
    k = _kaydet(oid, durum="hazirlaniyor", neden="")
    try:
        if not k.get("is_id"):
            ad, is_id = _hazirla(d)
            k = _kaydet(oid, ad=ad, is_id=is_id)
        vid = _yukle(k["is_id"])
        if vid is None:
            return _kaydet(oid, durum="atlandi", neden="Kuyruktan sen çıkardın.")
        return _kaydet(oid, durum="yuklendi", video_id=vid, neden="")
    except Bekle as e:
        return _kaydet(oid, durum="bekliyor", neden=str(e))
    except Exception as e:      # noqa
        n = k.get("deneme", 0) + 1
        log.warning("%s: %s", oid, e)
        return _kaydet(oid, durum="hata" if n >= DENEME else "bekliyor", deneme=n, neden=str(e)[:300] or type(e).__name__)


def calistir():
    """Bekleyen olaylar bitene (ya da günlük sınıra / geçici engele) kadar sırayla işler. -> [kayıt]"""
    kilit, out, denenen = Kilit(o.klasor() / "otomatik.kilit"), [], set()
    if not kilit.al():
        return out
    try:
        while ayar()["acik"] and _bugun_yuklenen() < ayar()["gunluk"]:
            d = next((x for x in adaylar() if x["olay"].olay_id not in denenen), None)
            if d is None:
                break
            try:
                _baglanti_kontrol()
            except Bekle as e:
                _engel_bildir(str(e))
                break
            denenen.add(d["olay"].olay_id)
            if not sistem.bellek_bekle(2000, 1200):
                break
            out.append(isle(d))
        return out
    finally:
        kilit.birak()


def _engel_bildir(neden):
    """Aynı engel günde bir kez bildirilir (5 dk'da bir denenir; kullanıcı bunalmasın)."""
    log.info("bekliyor: %s", neden)
    imza = {"gun": o.simdi().strftime("%Y-%m-%d"), "neden": neden}
    if o.json_oku(o.klasor() / "otomatik_engel.json") != imza:
        o.json_yaz(o.klasor() / "otomatik_engel.json", imza)
        if "internet" not in neden.lower():
            sistem.bildir("Otomatik yükleme bekliyor", neden)


def tetikle():
    """Ayar açık, süreç çalışmıyor ve iş varsa arka plan sürecini başlatır. -> pid | None. Hata çağıranı bozmaz."""
    try:
        a = ayar()
        if not a["acik"] or tutuluyor(o.klasor() / "otomatik.kilit") or _bugun_yuklenen() >= a["gunluk"] or not adaylar():
            return None
        gunluk = sistem.log_klasoru()
        gunluk.mkdir(parents=True, exist_ok=True)
        with open(gunluk / "otomatik_yukleme.log", "ab") as cikti:
            return subprocess.Popen(sistem.agir_is_oneki(15) + [sistem.python_yolu(sistem.KOD), "-m", "olayani.youtube.otomatik"], cwd=sistem.KOD,
                                    stdout=cikti, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **sistem.yeni_oturum_ayari(dusuk=True),
                                    env={**os.environ, "OLAYANI_KOK": str(sistem.veri_klasoru())}).pid
    except Exception as e:      # noqa
        log.warning("otomatik yükleme başlatılamadı: %s", e)
        return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    for _k in calistir():
        log.info("%s: %s %s", _k.get("ad") or "-", _k["durum"], _k.get("neden") or "")
    sys.exit(0)
