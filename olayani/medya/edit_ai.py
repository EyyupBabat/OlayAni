"""Edit Konsolu "AI" düğmeleri: proje öğelerini mevcut çıktılardan üretir (transkript, hook, "Neden olay?", chat kaydı). Qt yok; arka plan
iş parçacığında çağrılır. Yerel LLM ZORUNLU DEĞİL: yalnız önceden üretilmiş dosyalar kullanılır (yoksa VeriYok).

  altyazi_uret(olay_klasoru, proje)  -> [{"bas","bit","metin"}]   proje["altyazi"]["parcalar"] öğeleri (KAYNAK saniyesi)
  kanca_uret(olay_klasoru, proje)    -> {"bolum": {"bas","bit"}, "yazi": yazilar öğesi, "metin", "kaynak"}   (bolum -> proje["bolumler"]["kanca"])
  yorum_sec(olay_klasoru, proje, adet=8, rng=None) -> [yorum öğesi]  proje["yorumlar"]["ogeler"] öğeleri ("son" bölümüne göreli gecikme)
  yazi_oner(olay_klasoru, proje)     -> [yazilar öğesi]   (en çok 3)
Veri yoksa VeriYok (ValueError alt sınıfı, mesajı Türkçe ve kullanıcıya gösterilebilir) fırlar. Girdi proje DEĞİŞTİRİLMEZ.
"""
import json
import random
import re
import time
from pathlib import Path

from . import edit_proje as ep


class VeriYok(ValueError):
    """Üretim için gerekli veri yok (mesaj kullanıcıya gösterilir)."""


def _json(yol):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ofset(klasor, proje):
    """Kesit saniyesi -> kaynak saniyesi ofseti (kaynak kesit_genis.mp4 ise kesit zamanı + ofset)."""
    dosya = (proje.get("kaynak") or {}).get("dosya") or "kesit.mp4"
    return ep.kaynak_dosyasi(klasor)[1] if dosya == "kesit_genis.mp4" else 0.0


def _sure(proje):
    return float((proje.get("kaynak") or {}).get("sure") or 0.0)


def _ekranda_olur_mu(m, en_cok=80):
    """Ekrana büyük yazılacak metin: küfür/kişisel bilgi/@etiket yok, boş değil, kısa."""
    from ..uretim import grup, hassas
    m = _temiz_metin(m)
    return bool(m) and len(m) <= en_cok and not hassas.isaretler(m) and not grup.ETIKET_RE.search(m)


def _temiz_metin(m):
    return re.sub(r"\s+", " ", str(m or "")).strip()


# ---------------------------------------------------------------- altyazı
def _transkript_satirlari(yol):
    """transkript.txt '[m:ss] metin' -> [(sn, metin)]."""
    out = []
    try:
        for s in Path(yol).read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*\[(?:(\d+):)?(\d+):(\d+)\]\s*(.+)", s)
            if m:
                sn = int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3])
                if _temiz_metin(m[4]):
                    out.append((float(sn), _temiz_metin(m[4])))
    except OSError:
        pass
    return out


def _bol(metin, bas, bit, en_cok=4):
    """Uzun satırı 2-4 kelimelik parçalara eşit sürede böler."""
    k = metin.split()
    n = max(1, -(-len(k) // en_cok))
    boy = -(-len(k) // n)
    out = []
    for i in range(n):
        g = k[i * boy:(i + 1) * boy]
        if g:
            out.append({"bas": bas + (bit - bas) * i / n, "bit": bas + (bit - bas) * (i + 1) / n, "metin": " ".join(g)})
    return out


def altyazi_uret(olay_klasoru, proje):
    k = Path(olay_klasoru)
    of, D = _ofset(k, proje), _sure(proje)
    parcalar = []
    kel = _json(k / "oto_edit_kelimeler.json").get("kelimeler") or []       # kelime zamanlı (whisper): en iyisi
    kel = [w for w in kel if isinstance(w, dict) and all(isinstance(w.get(a), (int, float)) for a in ("b", "e")) and w.get("k")]
    if kel:
        from .altyazi import gruplar
        parcalar = [{"bas": g["b"], "bit": g["e"], "metin": g["metin"]} for g in gruplar(kel)]
    else:
        satir = _transkript_satirlari(k / "transkript.txt")
        for i, (sn, metin) in enumerate(satir):
            son = satir[i + 1][0] if i + 1 < len(satir) else sn + 3.0
            parcalar += _bol(metin, sn, min(son, sn + 4.0) - 0.05)
    if not parcalar:
        raise VeriYok("Altyazı üretilemedi: bu olayda transkript yok (konuşma çözümü henüz yapılmamış ya da konuşma yok).")
    out = []
    for q in parcalar:
        a, b = round(q["bas"] + of, 3), round(q["bit"] + of, 3)
        if b > 0 and a < D and b - a > 0.05:
            out.append({"bas": max(0.0, a), "bit": min(D, b), "metin": q["metin"]})
    if not out:
        raise VeriYok("Altyazı üretilemedi: transkript videonun zaman aralığına düşmüyor.")
    return out


# ---------------------------------------------------------------- kanca
def _kanca_metni(k, satirlar):
    """Kanca yazısı: kaynak sırası hook.txt > neden_olay.json > transkript; işaretli (küfür/kişisel) kaynak atlanır, hiçbiri temiz değilse ("", "")."""
    try:
        for s in (k / "hook.txt").read_text(encoding="utf-8").splitlines():
            if _ekranda_olur_mu(s):
                return _temiz_metin(s), "hook.txt"
    except OSError:
        pass
    ne = _json(k / "neden_olay.json")
    if _ekranda_olur_mu(ne.get("kanca")):
        return _temiz_metin(ne["kanca"]), "neden_olay.json"
    sn = ne.get("saniye")
    sirali = sorted(satirlar, key=lambda x: abs(x[0] - float(sn))) if isinstance(sn, (int, float)) else sorted(satirlar, key=lambda x: -len(x[1]))
    for _t, m in sirali:            # son çare: transkriptin olay anına en yakın temiz cümlesi
        c = " ".join(m.split()[:8])
        if _ekranda_olur_mu(c):
            return c, "transkript"
    return "", ""


def kanca_uret(olay_klasoru, proje):
    k = Path(olay_klasoru)
    of, D = _ofset(k, proje), _sure(proje)
    ne = _json(k / "neden_olay.json")
    satirlar = _transkript_satirlari(k / "transkript.txt")
    metin, kaynak = _kanca_metni(k, satirlar)
    sn = ne.get("saniye")
    if not isinstance(sn, (int, float)):
        t = (_json(k / "uretim_medya.json").get("tepki") or {}).get("tepe_sn")
        sn = t if isinstance(t, (int, float)) else None
    if sn is None and not metin:
        raise VeriYok("Kanca üretilemedi: bu olayda 'Neden olay?' anı, hook.txt ya da transkript yok.")
    if sn is None:
        raise VeriYok("Kanca anı bilinmiyor ('Neden olay?' saniyesi yok); bölümü elle seç.")
    bas = min(max(float(sn) + of - 0.4, 0.0), max(0.0, D - 0.5))
    bolum = {"bas": round(bas, 3), "bit": round(min(D, bas + 1.5), 3)}
    yazi = None
    if metin:
        yazi = {"metin": metin[:80], "bas": bolum["bas"], "bit": bolum["bit"], "x": 540.0, "y": 330.0, "boyut": 72.0, "renk": "#FFFFFF"}
    return {"bolum": bolum, "yazi": yazi, "metin": metin, "kaynak": kaynak or "neden_olay.json"}


# ---------------------------------------------------------------- yazı önerisi
def yazi_oner(olay_klasoru, proje):
    k = Path(olay_klasoru)
    of, D = _ofset(k, proje), _sure(proje)
    an = proje["bolumler"]["ana"]
    ne = _json(k / "neden_olay.json")
    aday = []
    hook, _ = _kanca_metni(k, _transkript_satirlari(k / "transkript.txt"))
    if hook:
        aday.append(hook)
    gerekce = _temiz_metin(ne.get("gerekce"))
    if gerekce and _ekranda_olur_mu(gerekce, 400):
        ilk = re.split(r"(?<=[.!?])\s", gerekce)[0]
        aday.append(" ".join(ilk.split()[:9]))
    try:                            # chat'in en çok yazdığı tepki: "oha ×142"
        g = _gruplar(k)
        for x in g[:10]:                # en kalabalık TEMİZ grup (işaretsiz, @'siz, kısa)
            if x["adet"] >= 3 and _ekranda_olur_mu(x["etiket"], 30) and all(_ekranda_olur_mu(o, 120) for o in x["ornekler"]):
                aday.append(f"Chat: {x['etiket']} x{x['adet']}")
                break
    except VeriYok:
        pass
    gor, out = set(), []
    t0 = max(an["bas"], 0.0) + 0.5
    for m in aday:
        m = m.strip()[:80]
        if not m or m.lower() in gor:
            continue
        gor.add(m.lower())
        bas = min(t0 + len(out) * 3.0, max(0.0, D - 2.0))
        out.append({"metin": m, "bas": round(bas, 3), "bit": round(min(D, bas + 2.5), 3), "x": 540.0, "y": 300.0 + 90 * len(out), "boyut": 64.0, "renk": "#FFFFFF"})
        if len(out) == 3:
            break
    if not out:
        raise VeriYok("Yazı önerilemedi: ne hook.txt/'Neden olay?' ne de chat kaydı var.")
    return out


# ---------------------------------------------------------------- yorumlar
def _gruplar(k):
    from ..uretim import grup, hassas, veri
    try:
        meta = veri.meta_oku(k)
        bas, bit, _o, _s, _an = veri.pencere(meta)
        mesajlar = veri.pencere_mesajlari(meta["yayinci"], bas, bit)
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise VeriYok(f"Yorum seçilemedi: olay bilgisi ya da chat kaydı okunamadı ({type(e).__name__}).")
    if not mesajlar:
        raise VeriYok("Yorum seçilemedi: bu olayın penceresinde chat kaydı yok.")
    for m in mesajlar:
        ham = " ".join(p for t, p in veri.parcala(m["icerik"]) if t == "m")
        m["isaret"] = hassas.isaretler(ham) if ham.strip() else []
    return grup.gruplari_kur(mesajlar)


def yorum_sec(olay_klasoru, proje, adet=8, rng=None):
    """CLAUDE.md yorum kuralları: küfür/kişisel bilgi/@etiket yok, gruplardan ağırlıklı rastgele (her çağrıda farklı), nick ayara göre maskeli."""
    from ..uretim import grup, gorsel, nick_maske_acik
    from . import edit_render, yorum_anim as ya
    k = Path(olay_klasoru)
    adet = max(1, min(int(adet), 24))
    rng = rng or random.Random(time.time_ns())
    sec = grup.yorum_sec(_gruplar(k), adet, adet, rng)
    if not sec:
        raise VeriYok("Yorum seçilemedi: uygun (temiz) mesaj kalmadı.")
    maske = nick_maske_acik()
    kam = ep.yerlesim_sec(proje)["kamera"]
    ust, alt = (980, 1600) if kam else (1060, 1660)
    ogeler = []
    for i, (g, m) in enumerate(sec):
        goster = grup.nick_maskele(m["nick"]) if maske else m["nick"]
        o = {"id": f"ai{i + 1}", "metin": grup.mesaj_maskele(m["icerik"], maske), "nick": goster, "nick_renk": m.get("renk") or None, "z": i,
             "giris": {"tur": "kayarak", "yon": "ust", "mesafe": 45, "sure": 0.25}, "cikis": {"tur": "yok"}, "kalis": None}
        ogeler.append(edit_render.yorum_png_hazirla(k, o))
    # PNG ölçülerine göre dikey diz (taslak.yorum_yerlesim ile aynı mantık)
    gap, maksg = 12.0, 960.0
    ham = [(o, o["w"] * min(1.0, maksg / o["w"]), o["h"] * min(1.0, maksg / o["w"])) for o in ogeler]
    toplam = sum(h for _, _, h in ham) + gap * (len(ham) - 1)
    s = min(1.0, (alt - ust) / toplam) if toplam else 1.0
    y, t = float(ust), rng.uniform(0.3, 0.5)
    out = []
    for o, w, h in ham:
        o = dict(o)
        o.pop("_png_yol", None)
        o.update(w=round(w * s, 1), h=round(h * s, 1), x=540.0, y=round(y + h * s / 2, 1), gecikme=round(t, 3))
        out.append(ya.normallestir(o))
        y += (h + gap) * s
        t += rng.uniform(0.5, 0.75)
    return out
