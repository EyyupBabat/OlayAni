"""Dışa aktarma: yayinlar/atilmaya_hazir/<ad>/ ve yayinlar/atilanlar/<ad>/ (proje/veri kökünde; temizlikte SİLİNMEZ, depoya girmez).
Klasör adı: <YYYY-MM-DD>_<yayinci>_<kisa-baslik> (Windows'ta geçerli). Her klasör: video.mp4, kapak.jpg, aciklama.md, meta.json.
Ağ yok; hepsi hızlı dosya işi (video kopyası hariç: büyük dosyada saniyeler sürebilir -> thread)."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

from . import sistem

HAZIR, ATILAN = "atilmaya_hazir", "atilanlar"
_TR = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c", "ö": "o", "Ö": "o", "ü": "u", "Ü": "u"})
_WIN_ADLAR = {"con", "prn", "aux", "nul", *("com%d" % i for i in range(1, 10)), *("lpt%d" % i for i in range(1, 10))}


def kok():
    p = sistem.veri_klasoru() / "yayinlar"
    (p / HAZIR).mkdir(parents=True, exist_ok=True)
    (p / ATILAN).mkdir(parents=True, exist_ok=True)
    return p


def _slug(metin, azami=40):
    s = unicodedata.normalize("NFKD", str(metin or "").translate(_TR)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:azami].strip("-")
    return s or "video"


def ad_uret(yayinci, baslik, tarih=None):
    """-> '2026-12-08_yayinci_cok-komik-an' (yalnız a-z 0-9 - _; ayrılmış Windows adı olamaz). Çakışma kontrolü hazirla'da."""
    t = (tarih or datetime.now().strftime("%Y-%m-%d"))[:10]
    y = _slug(yayinci, 24)
    ad = "%s_%s_%s" % (t, y, _slug(baslik))
    return ad if ad.split("_")[-1] not in _WIN_ADLAR else ad + "-v"


def _yol(ad, durum):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ad or ""):
        raise ValueError("Geçersiz klasör adı.")
    return kok() / durum / ad


def _json_yaz(yol, veri):
    fd, g = tempfile.mkstemp(dir=str(Path(yol).parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=1)
        os.replace(g, yol)
    finally:
        if os.path.exists(g):
            os.unlink(g)


def _json_oku(yol):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _boyut(video):
    """ffprobe ile (genislik, yukseklik) ya da (None, None). Hata sessiz."""
    try:
        from . import sistem
        exe = sistem.arac_bul("ffprobe")
        if not exe:
            return None, None
        r = subprocess.run([exe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
                           capture_output=True, text=True, timeout=20, creationflags=sistem.alt_surec_bayraklari())
        w, h = r.stdout.strip().split(",")[:2]
        return int(w), int(h)
    except Exception:       # noqa
        return None, None


def aciklama_md(m, ek=""):
    et = m.get("etiketler") or []
    return "\n".join([
        "# %s" % m.get("baslik", ""), "",
        "## Açıklama", "", (m.get("aciklama") or "").strip(), "",
        "## Hashtag'ler", "", " ".join(m.get("hashtagler") or []), "",
        "## Etiketler", "", ", ".join(et), "",
        "## Ayarlar", "",
        "- Kategori: %s" % m.get("kategori", "20"),
        "- Dil: %s" % m.get("dil", "tr"),
        "- Kitle: %s" % ("Çocuklara özel" if m.get("cocuklara_ozel") else "Çocuklara özel değil"),
        "- Oynatma listesi: %s" % (m.get("oynatma_listesi") or "-"),
        "- Kaynak olay klasörü: %s" % m.get("olay_klasoru", "-"),
        "- Oluşturma: %s" % m.get("olusturma", ""), "", ek]).rstrip() + "\n"


def hazirla(olay_klasoru, video_yolu, kapak_yolu, meta):
    """Edit bitince çağrılır. meta: {yayinci, baslik, aciklama, hashtagler[], etiketler[], kategori='20', dil='tr', cocuklara_ozel=False,
    oynatma_listesi=None, tarih='YYYY-MM-DD'}. video.mp4 + kapak.jpg KOPYALANIR (kaynak değişmez). Aynı ad varsa -2, -3 eklenir.
    -> {'ad','yol','video','kapak','aciklama_md','meta_json'} """
    meta = dict(meta or {})
    if not video_yolu or not Path(video_yolu).is_file():
        raise FileNotFoundError("Video dosyası yok: %s" % video_yolu)
    ad0 = ad_uret(meta.get("yayinci"), meta.get("baslik"), meta.get("tarih"))
    ad, n = ad0, 1
    while _yol(ad, HAZIR).exists() or _yol(ad, ATILAN).exists():
        n += 1
        ad = "%s-%d" % (ad0, n)
    hedef = _yol(ad, HAZIR)
    gecici = hedef.with_name(".yeni_" + ad)
    shutil.rmtree(gecici, ignore_errors=True)
    gecici.mkdir(parents=True)
    try:
        shutil.copy2(video_yolu, gecici / "video.mp4")
        kapak = None
        if kapak_yolu and Path(kapak_yolu).is_file():
            shutil.copy2(kapak_yolu, gecici / "kapak.jpg")
            kapak = "kapak.jpg"
        w, h = _boyut(gecici / "video.mp4")
        meta.update(ad=ad, olay_klasoru=str(olay_klasoru or ""), olusturma=datetime.now().astimezone().isoformat(timespec="seconds"),
                    genislik=w, yukseklik=h, dikey=bool(w and h and h > w), video_id=None, yukleme_zamani=None,
                    kategori=str(meta.get("kategori", "20")), dil=meta.get("dil", "tr"), cocuklara_ozel=bool(meta.get("cocuklara_ozel", False)))
        _json_yaz(gecici / "meta.json", meta)
        (gecici / "aciklama.md").write_text(aciklama_md(meta), encoding="utf-8")
        os.replace(gecici, hedef)
    except Exception:
        shutil.rmtree(gecici, ignore_errors=True)
        raise
    return _ozet(hedef, "hazir")


def _ozet(klasor, durum):
    m = _json_oku(klasor / "meta.json")
    return {"ad": klasor.name, "durum": durum, "yol": str(klasor), "video": str(klasor / "video.mp4"),
            "kapak": str(klasor / "kapak.jpg") if (klasor / "kapak.jpg").is_file() else None,
            "aciklama_md": str(klasor / "aciklama.md"), "meta_json": str(klasor / "meta.json"),
            "baslik": m.get("baslik", ""), "yayinci": m.get("yayinci", ""), "olusturma": m.get("olusturma"),
            "video_id": m.get("video_id"), "video_url": ("https://www.youtube.com/watch?v=" + m["video_id"]) if m.get("video_id") else None,
            "yukleme_zamani": m.get("yukleme_zamani"), "dikey": m.get("dikey"), "olay_klasoru": m.get("olay_klasoru")}


def listele(durum="hepsi"):
    """durum: 'hazir' | 'atilan' | 'hepsi'. -> [ _ozet sözlüğü ] yeniden eskiye (olusturma)."""
    out = []
    for d, etiket in ((HAZIR, "hazir"), (ATILAN, "atilan")):
        if durum not in ("hepsi", etiket):
            continue
        for k in (kok() / d).iterdir():
            if k.is_dir() and not k.name.startswith(".") and (k / "meta.json").is_file():
                out.append(_ozet(k, etiket))
    return sorted(out, key=lambda x: x.get("olusturma") or "", reverse=True)


def getir(ad):
    for d, e in ((HAZIR, "hazir"), (ATILAN, "atilan")):
        k = _yol(ad, d)
        if k.is_dir():
            return _ozet(k, e)
    return None


def meta_oku(ad):
    k = (getir(ad) or {}).get("yol")
    return _json_oku(Path(k) / "meta.json") if k else {}


def yuklendi_isaretle(ad, video_id):
    """Yüklenen video: atilmaya_hazir/<ad> -> atilanlar/<ad>; aciklama.md'ye link + yükleme zamanı, meta.json'a video_id. Zaten atilanlardaysa
    yalnız günceller. -> _ozet sözlüğü | None (klasör yok)"""
    kaynak, hedef = _yol(ad, HAZIR), _yol(ad, ATILAN)
    if kaynak.is_dir() and not hedef.exists():
        os.replace(kaynak, hedef)
    elif not hedef.is_dir():
        return None
    m = _json_oku(hedef / "meta.json")
    zaman = datetime.now().astimezone().isoformat(timespec="seconds")
    m.update(video_id=video_id, yukleme_zamani=zaman)
    _json_yaz(hedef / "meta.json", m)
    ek = "## YouTube\n\n- Video: https://www.youtube.com/watch?v=%s\n- Yükleme zamanı: %s\n- Durum: gizli yüklendi; yayımlamak için YouTube Studio'yu kullan.\n" % (video_id, zaman)
    (hedef / "aciklama.md").write_text(aciklama_md(m, ek), encoding="utf-8")
    return _ozet(hedef, "atilan")


def yerel_eslesme():
    """{video_id: video.mp4 yolu} — yalnız atilanlar/ içinde dosyası hâlâ duranlar."""
    out = {}
    for x in listele("atilan"):
        if x.get("video_id") and Path(x["video"]).is_file():
            out[x["video_id"]] = x["video"]
    return out


def yerel_yol(video_id):
    return yerel_eslesme().get(video_id)


def yukleme_kaydi(ad):
    """Kuyruğa eklemek için alanlar (yukleme.kuyruk.is_ekle ile birlikte). -> {video, baslik, aciklama, etiketler, kucuk_resim, kategori, dil,
    kitle, oynatma_listesi, yayin_klasoru}"""
    g = getir(ad)
    if not g or g["durum"] != "hazir":
        raise FileNotFoundError("atilmaya_hazir içinde yok: %s" % ad)
    m = meta_oku(ad)
    return {"video": g["video"], "baslik": m.get("baslik", ""), "aciklama": m.get("aciklama", ""), "etiketler": m.get("etiketler") or [],
            "kucuk_resim": g["kapak"], "kategori": str(m.get("kategori", "20")), "dil": m.get("dil", "tr"),
            "cocuklara_ozel": bool(m.get("cocuklara_ozel")), "oynatma_listesi": m.get("oynatma_listesi"), "yayin_klasoru": ad}
