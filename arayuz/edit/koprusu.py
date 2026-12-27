"""Edit Konsolu <-> medya köprüsü: yerleşim (oyun/kamera/chat) ve bölüm ekleme / yapay zekâ üretim işlerinin TEK giriş noktası.
Medya katmanı (olayani/medya/edit_proje.py, edit_ai.py) işlevi sağlıyorsa o kullanılır; sağlamıyorsa burada saf proje-sözlüğü yedekleri çalışır,
böylece arayüz her durumda açılır ve test edilir. Yapay zekâ işleri yedek olmadan "henüz hazır değil" hatası verir (ValueError) — sahte içerik üretilmez."""
from __future__ import annotations

import copy
import importlib

from olayani.medya import edit_proje as ep


def _medya(modul, ad):
    try:
        return getattr(importlib.import_module(f"olayani.medya.{modul}"), ad, None)
    except Exception:
        return None


# ------------------------------------------------------------------ yerleşim: oyun / kamera / chat (medya: edit_proje.yerlesim_*)
def chat_acik(p):
    return bool(ep.yerlesim_sec(p)["chat"])


def chat_kutusu(p):
    """Kaynak pikselinde {x,y,w,h} ya da None (chat işaretli değilse)."""
    if not chat_acik(p):
        return None
    return ep.chat_kutusu(p, p["kaynak"]["genislik"], p["kaynak"]["yukseklik"])


def chat_yaz(p, kutu=None, acik=None):
    """Chat kutusunu (kaynak pikseli) yerinde günceller; acik verilirse yerleşim seçimini de yazar (sürükleme sırasında True)."""
    W, H = float(p["kaynak"]["genislik"]), float(p["kaynak"]["yukseklik"])
    kr = p["kirpma"]
    if kutu:
        w = min(max(16.0, float(kutu["w"])), W)
        h = min(max(16.0, float(kutu["h"])), H)
        kr["chat"] = {"x": float(round(min(max(0.0, float(kutu["x"])), W - w))), "y": float(round(min(max(0.0, float(kutu["y"])), H - h))),
                      "w": float(round(w)), "h": float(round(h))}
    if acik is not None:
        y = dict(kr.get("yerlesim") or {"oyun": True, "kamera": ep.kamera_aktif(p), "chat": False})
        y["chat"] = bool(acik)
        kr["yerlesim"] = y
        if acik and not kr.get("chat"):
            kr["chat"] = {a: float(v) for a, v in ep.CHAT_KUTUSU_VARSAYILAN.items()}


def yerlesim_secimi(p):
    """(oyun, kamera, chat) -> oyun her zaman True."""
    y = ep.yerlesim_sec(p)
    return True, bool(y["kamera"]), bool(y["chat"])


def yerlesim_ata(p, kamera, chat, kamera_kutusu=None):
    """Projeye oyun + (kamera) + (chat) yerleşimini yazar (yerinde). Kutu yoksa varsayılan konur; kapatılan kutu korunur."""
    ep.yerlesim_ata(p, True, bool(kamera), bool(chat), kamera_kutusu=kamera_kutusu)


def cakismayi_gider(p):
    """Kamera ve chat kutuları açıkken üst üste biniyorsa (varsayılan: kamera sağ üstte, chat sağ şerit) kamerayı sol üst köşeye alır.
    Kullanıcı kutuyu elle koyduysa ve çakışma yoksa dokunmaz. -> True: kamera taşındı."""
    ua = (p["kirpma"].get("ust_alt") or {})
    kb, cb = ua.get("kamera"), chat_kutusu(p)
    if not kb or not cb or not ua.get("acik", True):
        return False
    W, H = float(p["kaynak"]["genislik"]), float(p["kaynak"]["yukseklik"])
    x, y, w, h = (float(kb[a]) for a in "xywh")
    if max(x, y, w, h) <= 1.0:
        x, y, w, h = x * W, y * H, w * W, h * H
    cx, cy, cw, ch = (float(cb[a]) for a in "xywh")
    if max(cx, cy, cw, ch) <= 1.0:
        cx, cy, cw, ch = cx * W, cy * H, cw * W, ch * H

    def kesisir(ax):
        return ax < cx + cw and ax + w > cx and y < cy + ch and y + h > cy
    if not kesisir(x):
        return False
    yeni = float(int(W * 0.02) // 2 * 2)
    if kesisir(yeni):
        return False
    ua["kamera"] = {"x": yeni, "y": float(y), "w": float(w), "h": float(h)}
    p["kirpma"]["ust_alt"] = ua
    return True


# ------------------------------------------------------------------ bölüm ekleme / çıkarma (kanca / son / ana akış)
def bolum_var(p, ad):
    return bool(ep.bolum_var_mi(p, ad))


def bolum_ekle(p, ad, t=None):
    """Silinmiş kanca / ana akış / son bölümü geri ekler (yerinde). Kanca oynatma çizgisinden başlar; ana akış ve son kendi varsayılanını kullanır."""
    kw = {"bas": max(0.0, float(t))} if (ad == "kanca" and t is not None and t > 0.05) else {}
    ep.bolum_ekle(p, ad, **kw)


def bolum_kaldir(p, ad):
    """Bölümü videodan çıkarır (yerinde). Videoda hiç süre kalacaksa ValueError."""
    ep.bolum_sil(p, ad)


# ------------------------------------------------------------------ yapay zekâ ile üretim (arka plan iş parçacığında çağrılır)
def ai_hazir(tur):
    return True


def ai_calistir(tur, olay_klasoru, proje, t=0.0):
    """Ağır iş: arka plan iş parçacığında çağrılır, arayüz parçacığında DOKUNMAZ. -> sonuç. Hata: ValueError (Türkçe, kullanıcıya gösterilir)."""
    p = copy.deepcopy(proje)
    if tur == "kadraj":
        f = _medya("oyun_kadraj", "oyun_kadrajla")
        if f is None:
            raise ValueError("Otomatik kadraj henüz hazır değil. Kutuyu elle sürükleyebilirsin.")
        return f(olay_klasoru, p)
    f = _medya("edit_ai", AI_ADLARI[tur])
    if f is None:
        raise ValueError("Bu otomatik üretim henüz hazır değil. Elle ekleyebilirsin.")
    return f(olay_klasoru, p)


AI_ADLARI = {"altyazi": "altyazi_uret", "kanca": "kanca_uret", "yorum": "yorum_sec", "yazi": "yazi_oner"}


def ai_uygula(p, tur, sonuc, t=0.0):
    """Yapay zekâ sonucunu proje sözlüğüne yazar (yerinde; arayüz parçacığında, hızlı). Sonuç boşsa ValueError (Türkçe)."""
    if not sonuc:
        raise ValueError("Otomatik üretim bu videoda bir şey bulamadı. Elle ekleyebilirsin.")
    if tur == "altyazi":
        p["altyazi"]["parcalar"] = [dict(q) for q in sonuc]
        p["altyazi"]["aktif"] = True
    elif tur == "kanca":
        b = sonuc.get("bolum") or {}
        kn = p["bolumler"]["kanca"]
        kn["bas"], kn["bit"] = float(b["bas"]), float(b["bit"])
        y = sonuc.get("yazi")
        if y and not any(q.get("metin") == y.get("metin") for q in p["yazilar"]):
            p["yazilar"].append(dict(y))
    elif tur == "yazi":
        var = {q.get("metin") for q in p["yazilar"]}
        yeni = [dict(q) for q in sonuc if q.get("metin") not in var]
        if not yeni:
            raise ValueError("Önerilen yazılar zaten ekli.")
        p["yazilar"].extend(yeni)
    elif tur == "yorum":
        from arayuz.edit.komutlar import yorum_sonucunu_uygula
        yorum_sonucunu_uygula(p, {"ogeler": list(sonuc)})
        p["yorumlar"]["aktif"] = True
    elif tur == "kadraj":
        from olayani.medya.oyun_kadraj import kadraj_uygula
        kadraj_uygula(p, sonuc)
