"""Varsayılan YouTube açıklama şablonu (config.yaml youtube.aciklama_sablonu). Ağ yok, saf metin."""
import re

from . import _ortak as o
from . import etiket, oneri

VARSAYILAN_SABLON = (
    "{kanca}\n\n"
    "Yayıncı: {yayinci} — Kick: https://kick.com/{kullanici}\n"
    "Yayın tarihi: {yayin_tarihi}\n\n"
    "{kanal_tanitim}\n"
    "{uyari}\n\n"
    "{hashtagler}"
)
VARSAYILAN_TANITIM = ""      # kanal tanıtımı yayımlayan kişinin config.yaml youtube.kanal_tanitim alanından gelir; boşsa satır atlanır


class _Bos(dict):
    def __missing__(self, k):
        return ""


def hashtagler(slug, ekstra=(), olay_klasoru=None, ozel=()):
    """['#<Yayıncı>', '#kick', '#shorts', kullanıcının ekleri, videoya özel…, genel] 10-15 adet, tekrarsız (seçim: etiket.py).
    olay_klasoru verilirse konuşma, chat ve yayın kategorisinden videoya özel etiketler çıkar."""
    b = oneri.olay_bilgisi(olay_klasoru) if olay_klasoru else {}
    cfg = o.ayar().get("hashtag_ekstra") or []
    return etiket.hashtag_sec(oneri.gorunen_ad(slug) if slug else "", list(cfg) + list(ekstra), ozel, b.get("kategori", ""), "%s\n%s" % (b.get("transkript", ""), b.get("chat", "")))


def varsayilan_aciklama(slug, kanca="", yayin_tarihi="", ekstra_hashtag=(), olay_klasoru=None, ozel=()):
    """-> {'aciklama': str, 'hashtagler': [str], 'etiketler': [str], 'sorunlar': [str]}  (sorunlar = oneri.aciklama_denetle çıktısı)"""
    cfg = o.ayar()
    sablon = cfg.get("aciklama_sablonu") or VARSAYILAN_SABLON
    h = hashtagler(slug, ekstra_hashtag, olay_klasoru, ozel)
    deger = _Bos(kanca=(kanca or "").strip(), yayinci=oneri.gorunen_ad(slug), kullanici=slug or "", yayin_tarihi=yayin_tarihi or "",
                 kanal_tanitim=(cfg.get("kanal_tanitim") or VARSAYILAN_TANITIM).strip(), uyari=oneri.DISCLAIMER, hashtagler=" ".join(h))
    try:
        m = sablon.format_map(deger)
    except (ValueError, IndexError):
        m = VARSAYILAN_SABLON.format_map(deger)
    m = re.sub(r"\n{3,}", "\n\n", m).strip()
    et = oneri.etiketler_sec({"slug": slug, "ad": oneri.gorunen_ad(slug)}, h) if slug else []
    return {"aciklama": m, "hashtagler": h, "etiketler": et, "sorunlar": oneri.aciklama_denetle(m)}
