"""Altın örnek (kalibrasyon) ayarı: kullanıcının KENDİ verisi, depoya girmez -> data/analiz/altin/ayar.json.
Alanlar: klasor, vod_url, vod_bas_sn, bas_sn, bit_sn, kimlik, neden. Dosya yoksa/bozuksa {} -> özellik sessizce atlanır."""
import json

from ..kick_api import KOK

DOSYA = KOK / "data" / "analiz" / "altin" / "ayar.json"


def oku():
    try:
        v = json.loads(DOSYA.read_text(encoding="utf-8"))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def klasor():
    return DOSYA.parent / (oku().get("klasor") or "ornek")


def var_mi():
    return bool(oku().get("vod_url") or (klasor() / "ses.m4a").is_file())
