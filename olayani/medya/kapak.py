"""kapak.jpg (1080x1920) + kapak_kucuk.jpg (144x256): tepki anından kare."""
import json, os, subprocess
from pathlib import Path

from .arac import kesit_bilgisi, log, calistir

KUCUK = (144, 256)  # tasarim §16


def _json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def olay_sn_oku(klasor):
    """Kesit.mp4 içinde olay anı (sn) ya da None: kesit_durumu.json pencere/ofset, sonra meta.json."""
    klasor = Path(klasor)
    d = _json(klasor / "kesit_durumu.json")
    once = ((d.get("pencere") or {}).get("kesit") or {}).get("once_sn")
    if isinstance(once, (int, float)):
        return max(0.0, float(once) - float(d.get("gercek_baslangic_ofseti") or 0))
    for ad in ("kesit_durumu.json", "meta.json"):
        j = _json(klasor / ad)
        for k in ("olay_ofset_sn", "olay_an_sn", "kesitte_olay_sn"):
            if isinstance(j.get(k), (int, float)):
                return float(j[k])
    return None


def _an(klasor, sure):
    """(saniye, kaynak). Tepki -> kesitteki olay ofseti -> orta."""
    t = (_json(klasor / "uretim_medya.json").get("tepki") or {})
    if t.get("baslangic_sn") is not None:
        bas, bit = float(t["baslangic_sn"]), float(t.get("bitis_sn") or t["baslangic_sn"] + 1)
        return (bas + bit) / 2, "tepki"
    o = olay_sn_oku(klasor)
    if o is not None:
        return o, "olay_ofset"
    return sure / 2, "orta"


def _kare(kesit, an, hedef, gen, yuk, kalite):
    # ortadan 9:16 kırp, ölçekle; -frames:v 1, JPEG q 2 (yüksek)
    vf = f"crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale={gen}:{yuk}:flags=lanczos,setsar=1"
    r = calistir(["ffmpeg", "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file", "-ss", f"{an:.3f}", "-f", "mov", "-i", str(kesit),
                        "-frames:v", "1", "-vf", vf, "-q:v", str(kalite), "-pix_fmt", "yuvj420p", "-f", "image2", str(hedef)], timeout=120)
    if r.returncode != 0 or not Path(hedef).is_file() or Path(hedef).stat().st_size < 500:
        raise RuntimeError(r.stderr.strip()[-200:] or "kare alınamadı")


def kapak_uret(klasor):
    klasor = Path(klasor)
    kesit = klasor / "kesit.mp4"
    out = {"kapak": None, "kapak_kucuk": None, "an_sn": None, "kaynak": None, "hata": None}
    try:
        b = kesit_bilgisi(kesit)
        if not b["video"]:
            raise RuntimeError("videoda görüntü akışı yok")
        an, kay = _an(klasor, b["sure_sn"])
        an = max(0.0, min(an, max(0.0, b["sure_sn"] - 0.1)))
        out["an_sn"], out["kaynak"] = round(an, 2), kay
        buyuk, kucuk = klasor / "kapak.jpg", klasor / "kapak_kucuk.jpg"
        iz = klasor / ".kapak_kaynak"
        try:
            onceki = iz.read_text().strip()
        except OSError:
            onceki = ""
        # tepki bilgisi sonradan geldiyse (önceki kaynak tepki değilse) yeniden üret
        if onceki == kay and all(p.is_file() and p.stat().st_mtime >= kesit.stat().st_mtime for p in (buyuk, kucuk)):
            out.update(kapak=str(buyuk), kapak_kucuk=str(kucuk), atlandi="zaten güncel")
            return out
        for hedef, (g, y), q in ((buyuk, (1080, 1920), 2), (kucuk, KUCUK, 3)):
            gec = hedef.with_name(hedef.stem + ".gecici.jpg")
            try:
                _kare(kesit, an, gec, g, y, q)
                os.replace(gec, hedef)
            finally:
                gec.unlink(missing_ok=True)
        iz.write_text(kay)
        out.update(kapak=str(buyuk), kapak_kucuk=str(kucuk))
    except Exception as e:
        out["hata"] = f"Kapak üretilemedi: {str(e)[:200]}"
        log(f"[kapak] {out['hata']}")
    return out


# ---------------------------------------------------------------- Edit Konsolu: kutudan kapak
ARKA_SECENEKLER = ("ayni_an_bulanik", "ilgili_an_bulanik", "siyah")


def kutu_yerlesim(kutu, genislik=1080, yukseklik=1920):
    """Saf hesap: kutu (x,y,w,h kaynak pikseli) -> (dolduruyor_mu, fg_w, fg_h). 9:16 (±%1) ise tuvali doldurur; değilse
    tuvale ortalanıp sığdırılır (genişlik ya da yükseklik tam oturur), kalan boşluk arka planla dolar."""
    w, h = float(kutu["w"]), float(kutu["h"])
    if w <= 0 or h <= 0:
        raise ValueError("kutu geçersiz")
    oran, hedef = w / h, genislik / yukseklik
    if abs(oran - hedef) / hedef < 0.01:
        return True, genislik, yukseklik
    if oran > hedef:        # kutu daha yatay: genişliğe oturt
        return False, genislik, max(2, int(round(genislik / oran / 2) * 2))
    return False, max(2, int(round(yukseklik * oran / 2) * 2)), yukseklik


def kutudan_kapak(video, sn, kutu, arka="ayni_an_bulanik", ilgili_sn=None, cikti=None):
    """Videodan sn anındaki kareden `kutu` (x,y,w,h — kaynak piksel) bölgesini 1080x1920 JPG kapak yapar.
    Kutu 9:16 ise doldurur; değilse ortalayıp sığdırır, boşluğu `arka` ile doldurur:
    'ayni_an_bulanik' (aynı karenin bulanığı) | 'ilgili_an_bulanik' (ilgili_sn karesinin bulanığı) | 'siyah'. -> cikti yolu (str)."""
    if arka not in ARKA_SECENEKLER:
        raise ValueError(f"arka şunlardan biri olmalı: {ARKA_SECENEKLER}")
    video = Path(video)
    b = kesit_bilgisi(video)
    if not b["video"]:
        raise RuntimeError("videoda görüntü akışı yok")
    W, H = b["video"]["genislik"], b["video"]["yukseklik"]
    x, y = max(0, int(round(float(kutu["x"])))), max(0, int(round(float(kutu["y"]))))
    w, h = min(W - x, int(round(float(kutu["w"])))), min(H - y, int(round(float(kutu["h"]))))
    if w < 16 or h < 16:
        raise ValueError("kutu çok küçük ya da kare dışında")
    dolu, fw, fh = kutu_yerlesim({"w": w, "h": h})
    sn = max(0.0, min(float(sn), max(0.0, b["sure_sn"] - 0.1)))
    il = sn if (arka != "ilgili_an_bulanik" or ilgili_sn is None) else max(0.0, min(float(ilgili_sn), max(0.0, b["sure_sn"] - 0.1)))
    cikti = Path(cikti) if cikti else video.parent / "kapak_kutu.jpg"
    cikti.parent.mkdir(parents=True, exist_ok=True)
    gec = cikti.with_name(cikti.stem + ".gecici.jpg")
    on = f"[0:v]crop={w}:{h}:{x}:{y},scale={fw}:{fh}:flags=lanczos,setsar=1[fg]"
    girdi = ["-ss", f"{sn:.3f}", "-f", "mov", "-i", str(video)]
    if dolu:
        fc, harita = on.replace("[fg]", "[o]"), "[o]"
    elif arka == "siyah":
        fc = f"{on};color=c=black:s=1080x1920:d=1,format=yuv420p[bg];[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[o]"
        harita = "[o]"
    else:
        if arka == "ilgili_an_bulanik" and il != sn:
            girdi += ["-ss", f"{il:.3f}", "-f", "mov", "-i", str(video)]
            bgin = "[1:v]"
        else:
            bgin = "[0:v]"
        fc = (f"{on};{bgin}scale=270:480:force_original_aspect_ratio=increase,crop=270:480,gblur=sigma=9,eq=brightness=-0.15,"
              f"scale=1080:1920:flags=bicubic,setsar=1[bg];[bg][fg]overlay=(W-w)/2:(H-h)/2[o]")
        harita = "[o]"
    komut = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file"] + girdi + [
        "-filter_complex", fc, "-map", harita, "-frames:v", "1", "-q:v", "2", "-pix_fmt", "yuvj420p", "-f", "image2", str(gec)]
    try:
        r = calistir(komut, timeout=120)
        if r.returncode != 0 or not gec.is_file() or gec.stat().st_size < 500:
            raise RuntimeError(r.stderr.strip()[-200:] or "kapak üretilemedi")
        os.replace(gec, cikti)
    finally:
        gec.unlink(missing_ok=True)
    return str(cikti)


def oto_kapak_adaylari(olay_klasoru, n=6, cikis=None):
    """Mevcut aday üreticisi (youtube.kucuk_resim.adaylar: tepki/kanca anı çevresi kareler) ile n adet DİKEY 1080x1920 aday.
    -> [{'yol','sn','bicim':'dikey'}]; çıkış klasörü varsayılan <olay>/edit/kapak_adaylari/ (gerçek kesit dosyasına yazmaz)."""
    from ..youtube import kucuk_resim
    k = Path(olay_klasoru)
    kaynak = k / "kesit.mp4"
    if not kaynak.is_file():
        kaynak = k / "kesit_genis.mp4"
    if not kaynak.is_file():
        return []
    cikis = Path(cikis) if cikis else k / "edit" / "kapak_adaylari"
    return [a for a in kucuk_resim.adaylar(kaynak, cikis=cikis, sayi=max(1, int(n)), dikey=True) if a.get("bicim") == "dikey"][:n]
