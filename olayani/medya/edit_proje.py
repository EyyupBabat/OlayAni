"""Edit proje modeli: olay klasöründe edit/proje.json. Saf veri + doğrulama + varsayılan üretim.

Bütün zamanlar KAYNAK saniyesidir (kaynak = kesit_genis.mp4 varsa o, yoksa kesit.mp4), yalnız yorum ögeleri "son" bölümün başından
itibaren göreli zamanlıdır (yorum_anim). Konumlar kaynak videoda 0-1 oran (cx, cy) ya da çıktı pikseli (yazı/yorum).

  varsayilan_proje(...) / oto_plandan_proje(olay_klasoru) -> proje dict
  dogrula(proje) -> (temiz_proje, hatalar[list[str]], uyarilar[list[str]])   (eksik alan doldurur, sınırlara kırpar, ileri uyumlu)
  oku(olay_klasoru) -> proje | None     yaz(olay_klasoru, proje) -> yol   (atomik; yalnız <olay>/edit/ altına)
  kopya(p), farklar(a, b) -> ['bolumler.ana.bit', ...], esit_mi(a, b)   (geri al/yinele için saf yardımcılar)
  zaman_haritasi(proje) -> [(cikti_bas, cikti_bit, kaynak_bas, kaynak_bit, ad)]    kaynaktan_ciktilar(harita, bas, bit)
  kirpma_kutusu(proje, t, W, H) -> (x, y, w, h) kaynak pikseli (9:16 kutu, doğrusal ara değer)
  kamera_aktif(proje) -> bool    yerlesim(proje) -> 1080x1920 yerleşim sözlüğü (render + canlı önizleme ortak)
Kamera (üst-alt) düzeni: kirpma.mod == "ust_alt" ve kirpma.ust_alt = {"kamera": {x,y,w,h} (kaynak PİKSELİ ya da hepsi <=1 ise oran),
  "oyun": {x,y,w,h} (isteğe bağlı; oyun bölgesi, kamera gibi piksel/oran, en-boy 1080:960'a kilitli; yoksa otomatik),
  "ust_oran": 0.15-0.5 (Short yüksekliğinin kameraya ayrılan üst bölümü; varsayılan 650/1920), "acik": bool (False = kutu korunur, düzen kapalı)}.
"""
import copy, json, math, os, time
from pathlib import Path

SURUM = 1
EN_BOY = 9 / 16
ALTYAZI_STIL = {"yazi_tipi": "Noto Sans", "boyut": 64, "renk": "#FFFFFF", "kenar_renk": "#101010", "kenar_kalinlik": 3.2,
                "arka_kutu": None, "konum_y": 1380, "vurgu": "yok"}          # arka_kutu: None | "#RRGGBBAA"; vurgu: yok|kelime_kelime|pop
VURGULAR = ("yok", "kelime_kelime", "pop")
SON_MODLARI = ("azalarak", "normal")
UST_ORAN_VARSAYILAN = 650 / 1920
KAPAK_ARKA = ("ayni_an_bulanik", "ilgili_an_bulanik", "siyah")


def varsayilan_proje(kaynak=None, sure=40.0):
    """Boş ama geçerli proje. kaynak: {'dosya','sure','genislik','yukseklik','fps'}."""
    k = {"dosya": "kesit.mp4", "sure": float(sure), "genislik": 1920, "yukseklik": 1080, "fps": 60.0}
    k.update(kaynak or {})
    return {
        "surum": SURUM, "olusturma": round(time.time(), 1), "kaynak": k,
        "bolumler": {"kanca": {"bas": 0.0, "bit": min(1.5, k["sure"])},
                     "ana": {"bas": 0.0, "bit": k["sure"], "kesilenler": []},
                     "son": {"bas": k["sure"], "bit": k["sure"], "ses_modu": "azalarak", "azalma_sn": 2.0, "azalma_hedef_db": -60.0}},
        "kirpma": {"mod": "tek", "kareler": [{"t": 0.0, "cx": 0.5, "cy": 0.5, "olcek": 1.0}], "ust_alt": None,
                   "chat": None, "yerlesim": {"oyun": True, "kamera": False, "chat": False}},
        "altyazi": {"aktif": True, "parcalar": [], "stil": copy.deepcopy(ALTYAZI_STIL)},
        "yazilar": [],
        "ses": {"seviye_db": 0.0, "giris_fade_sn": 0.02, "cikis_fade_sn": 0.05},
        "yorumlar": {"aktif": True, "sablon_id": None, "ogeler": []},
        "zoomlar": [],
        "kapak": {"mod": "oto", "sn": None, "kutu": None, "arka": "ayni_an_bulanik", "ilgili_sn": None, "dosya": None},
        "cikti": {"genislik": 1080, "yukseklik": 1920, "fps": None},
    }


# ---------------------------------------------------------------- doğrulama
def _say(v, vars_, lo=None, hi=None):
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")
    x = float(v) if ok else float(vars_)
    if lo is not None: x = max(lo, x)
    if hi is not None: x = min(hi, x)
    return x, ok


class _Dg:
    def __init__(self):
        self.h, self.u = [], []

    def say(self, v, vars_, lo, hi, ad):
        x, ok = _say(v, vars_, lo, hi)
        if v is not None and (not ok or x != v):
            self.u.append(f"{ad}: {v!r} -> {x:g}")
        return x


def dogrula(proje):
    """-> (temiz, hatalar, uyarilar). hatalar doluysa proje render edilemez (temiz yine de en iyi çaba). Bilinmeyen anahtarlar
    korunur (ileri uyum); daha yeni sürüm okunur, 'uyarilar'a not düşülür. Girdiyi değiştirmez."""
    d = _Dg()
    if not isinstance(proje, dict):
        return varsayilan_proje(), ["Proje bir sözlük olmalı."], []
    p = copy.deepcopy(proje)
    var = varsayilan_proje(p.get("kaynak") if isinstance(p.get("kaynak"), dict) else None)
    sv = p.get("surum")
    if isinstance(sv, int) and sv > SURUM:
        d.u.append(f"proje sürümü {sv} bu programdan yeni; bilinen alanlar okundu")
    out = {k: v for k, v in p.items() if k not in var}           # bilinmeyen üst anahtarlar
    out["surum"] = SURUM if not isinstance(sv, int) or sv < SURUM else sv
    out["olusturma"] = p.get("olusturma", var["olusturma"])
    # kaynak
    k = {**var["kaynak"], **(p.get("kaynak") if isinstance(p.get("kaynak"), dict) else {})}
    k["sure"] = d.say(k.get("sure"), var["kaynak"]["sure"], 0.1, 36000, "kaynak.sure")
    k["genislik"], k["yukseklik"] = int(d.say(k.get("genislik"), 1920, 16, 16384, "kaynak.genislik")), int(d.say(k.get("yukseklik"), 1080, 16, 16384, "kaynak.yukseklik"))
    k["fps"] = d.say(k.get("fps"), 30.0, 1, 240, "kaynak.fps")
    if not isinstance(k.get("dosya"), str) or not k["dosya"] or "/" in k["dosya"] or "\\" in k["dosya"] or k["dosya"].startswith("."):
        d.h.append("kaynak.dosya olay klasöründeki bir dosya adı olmalı.")
        k["dosya"] = "kesit.mp4"
    out["kaynak"] = k
    D = k["sure"]
    # bölümler
    b = p.get("bolumler") if isinstance(p.get("bolumler"), dict) else {}
    kn = {**var["bolumler"]["kanca"], **(b.get("kanca") if isinstance(b.get("kanca"), dict) else {})}
    kn["bas"] = d.say(kn.get("bas"), 0.0, 0.0, D, "bolumler.kanca.bas")
    kn["bit"] = d.say(kn.get("bit"), min(kn["bas"] + 1.5, D), 0.0, D, "bolumler.kanca.bit")
    an = {**var["bolumler"]["ana"], **(b.get("ana") if isinstance(b.get("ana"), dict) else {})}
    an["bas"] = d.say(an.get("bas"), 0.0, 0.0, D, "bolumler.ana.bas")
    an["bit"] = d.say(an.get("bit"), D, 0.0, D, "bolumler.ana.bit")
    so = {**var["bolumler"]["son"], **(b.get("son") if isinstance(b.get("son"), dict) else {})}
    so["bas"] = d.say(so.get("bas"), an["bit"], 0.0, D, "bolumler.son.bas")
    so["bit"] = d.say(so.get("bit"), so["bas"], 0.0, D, "bolumler.son.bit")
    if so["ses_modu"] not in SON_MODLARI:
        d.u.append(f"bolumler.son.ses_modu {so['ses_modu']!r} -> azalarak")
        so["ses_modu"] = "azalarak"
    so["azalma_sn"] = d.say(so.get("azalma_sn"), 2.0, 0.0, 10.0, "bolumler.son.azalma_sn")
    so["azalma_hedef_db"] = d.say(so.get("azalma_hedef_db"), -60.0, -60.0, 0.0, "bolumler.son.azalma_hedef_db")
    if so.get("secim") == "yere_kadar" and an["bit"] - an["bas"] < 0.5:
        # "Seçilen yere kadar oynat" ama bitiş 0 / ana akıştan önce: modu yok say, ana akış sonuna sabitle (render düşmesin)
        d.u.append("bolumler.son.secim 'yere_kadar' geçersiz bitiş (ana akıştan önce/0) -> ana akış sonuna sabitlendi")
        so.pop("secim", None)
        an["bit"] = D
        so["bas"], so["bit"] = D, D
    for ad, bl in (("kanca", kn), ("ana", an), ("son", so)):
        if bl["bit"] < bl["bas"]:
            d.h.append(f"bolumler.{ad}: bitiş başlangıçtan önce.")
    kes = []
    for r in an.get("kesilenler") or []:
        if isinstance(r, (list, tuple)) and len(r) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in r):
            a_, b_ = max(an["bas"], float(r[0])), min(an["bit"], float(r[1]))
            if b_ - a_ > 0.02:
                kes.append([round(a_, 3), round(b_, 3)])
        else:
            d.u.append(f"bolumler.ana.kesilenler: geçersiz öge {r!r} atıldı")
    an["kesilenler"] = _birlestir_aralik(kes)
    an["bosluk_kes"] = bool(an.get("bosluk_kes", False))
    ba = an.get("bosluk_ayar") if isinstance(an.get("bosluk_ayar"), dict) else {}
    an["bosluk_ayar"] = {**{x: y for x, y in ba.items() if x not in ("esik_db", "min_sn", "pay_sn")},
                         "esik_db": None if ba.get("esik_db") is None else d.say(ba.get("esik_db"), -40.0, -90.0, 0.0, "ana.bosluk_ayar.esik_db"),
                         "min_sn": d.say(ba.get("min_sn"), 0.8, 0.2, 10.0, "ana.bosluk_ayar.min_sn"),
                         "pay_sn": d.say(ba.get("pay_sn"), 0.12, 0.0, 1.0, "ana.bosluk_ayar.pay_sn")}
    # an["bolmeler"]: arayüzün böl noktaları (kaynak sn listesi) — olduğu gibi korunur (bilinmeyen anahtar), render yok sayar
    out["bolumler"] = {**{x: y for x, y in b.items() if x not in ("kanca", "ana", "son")}, "kanca": kn, "ana": an, "son": so}
    if not (kn["bit"] > kn["bas"] or an["bit"] > an["bas"]):
        d.h.append("Videoda hiç süre yok (kanca ve ana akış boş).")
    # kırpma
    kr = p.get("kirpma") if isinstance(p.get("kirpma"), dict) else {}
    mod = kr.get("mod") if kr.get("mod") in ("tek", "ust_alt") else "tek"
    kareler = []
    for q in kr.get("kareler") or []:
        if isinstance(q, dict):
            kareler.append({"t": d.say(q.get("t"), 0.0, 0.0, D, "kirpma.t"), "cx": d.say(q.get("cx"), 0.5, 0.0, 1.0, "kirpma.cx"),
                            "cy": d.say(q.get("cy"), 0.5, 0.0, 1.0, "kirpma.cy"), "olcek": d.say(q.get("olcek"), 1.0, 1.0, 6.0, "kirpma.olcek")})
    if not kareler:
        kareler = [{"t": 0.0, "cx": 0.5, "cy": 0.5, "olcek": 1.0}]
    kareler.sort(key=lambda z: z["t"])
    ua = kr.get("ust_alt")
    if mod == "ust_alt":
        try:
            kb = ua.get("kamera") if isinstance(ua, dict) else None
            kb = {a_: float(kb[a_]) for a_ in "xywh"}
            if min(kb["w"], kb["h"]) <= 0 or min(kb["x"], kb["y"]) < 0:
                raise ValueError
            oy = _oyun_temiz(ua.get("oyun"), k["genislik"], k["yukseklik"], d, _oyun_orani_kamerali(ua.get("ust_oran"), bool((kr.get("yerlesim") or {}).get("chat"))))
            ua = {**{x: y for x, y in ua.items() if x not in ("kamera", "ust_oran", "acik", "oyun")}, "kamera": kb,
                  "ust_oran": d.say(ua.get("ust_oran"), UST_ORAN_VARSAYILAN, 0.15, 0.5, "kirpma.ust_alt.ust_oran"),
                  "acik": bool(ua.get("acik", True))}
            if oy:
                ua["oyun"] = oy
            try:
                from .yuz_kamera import kutu_coz
                kutu_coz(kb, k["genislik"], k["yukseklik"])
            except ValueError as e:
                d.u.append(f"kirpma.ust_alt.kamera: {e}; render tek kutuya düşer")
        except (TypeError, KeyError, ValueError):
            d.u.append("kirpma.ust_alt: kamera kutusu geçersiz -> tek kutu")
            mod, ua = "tek", None
    else:
        ua = None
    # yerleşim seçimi [Oyun][Kamera][Chat]: kamera durumu mod/ust_alt.acik'tan türer (tek doğru kaynak); eski projede 'yerlesim' yoksa türetilir
    ch = kr.get("chat")
    try:
        ch = None if ch is None else _kutu_temiz(ch)
    except (TypeError, KeyError, ValueError):
        d.u.append("kirpma.chat kutusu geçersiz atıldı")
        ch = None
    yz = kr.get("yerlesim") if isinstance(kr.get("yerlesim"), dict) else {}
    chat_acik = bool(yz.get("chat", False))
    if chat_acik and ch is None:
        d.u.append("kirpma.yerlesim.chat açık ama chat kutusu yok -> varsayılan kutu (sağ şerit)")
        ch = dict(CHAT_KUTUSU_VARSAYILAN)
    kam_acik = mod == "ust_alt" and bool(ua) and ua.get("acik", True)
    out["kirpma"] = {**{x: y for x, y in kr.items() if x not in ("mod", "kareler", "ust_alt", "yerlesim", "chat")}, "mod": mod, "kareler": kareler,
                     "ust_alt": ua, "chat": ch, "yerlesim": {"oyun": True, "kamera": kam_acik, "chat": chat_acik}}
    # altyazı
    al = p.get("altyazi") if isinstance(p.get("altyazi"), dict) else {}
    st = {**ALTYAZI_STIL, **(al.get("stil") if isinstance(al.get("stil"), dict) else {})}
    st["boyut"] = d.say(st.get("boyut"), 64, 12, 300, "altyazi.stil.boyut")
    st["kenar_kalinlik"] = d.say(st.get("kenar_kalinlik"), 3.2, 0, 20, "altyazi.stil.kenar_kalinlik")
    st["konum_y"] = d.say(st.get("konum_y"), 1380, 0, 1920, "altyazi.stil.konum_y")
    for rk in ("renk", "kenar_renk"):
        if not _renk_mi(st.get(rk)):
            d.u.append(f"altyazi.stil.{rk} geçersiz -> varsayılan")
            st[rk] = ALTYAZI_STIL[rk]
    if st.get("arka_kutu") is not None and not _renk_mi(st["arka_kutu"], True):
        st["arka_kutu"] = None
    if st.get("vurgu") not in VURGULAR:
        d.u.append(f"altyazi.stil.vurgu {st.get('vurgu')!r} -> yok")
        st["vurgu"] = "yok"
    if not isinstance(st.get("yazi_tipi"), str) or not st["yazi_tipi"].strip():
        st["yazi_tipi"] = ALTYAZI_STIL["yazi_tipi"]
    parc = []
    for q in al.get("parcalar") or []:
        if isinstance(q, dict) and isinstance(q.get("metin"), str):
            a_, b_ = d.say(q.get("bas"), 0, 0, D, "altyazi.bas"), d.say(q.get("bit"), 0, 0, D, "altyazi.bit")
            if b_ > a_:
                parc.append({**{x: y for x, y in q.items() if x not in ("bas", "bit", "metin")}, "bas": a_, "bit": b_, "metin": q["metin"]})
    out["altyazi"] = {**{x: y for x, y in al.items() if x not in ("aktif", "parcalar", "stil")}, "aktif": bool(al.get("aktif", True)),
                      "parcalar": sorted(parc, key=lambda z: z["bas"]), "stil": st}
    # yazılar
    yz = []
    for q in p.get("yazilar") or []:
        if isinstance(q, dict) and isinstance(q.get("metin"), str) and q["metin"].strip():
            a_, b_ = d.say(q.get("bas"), 0, 0, D, "yazilar.bas"), d.say(q.get("bit"), 0, 0, D, "yazilar.bit")
            if b_ > a_:
                yz.append({**{x: y for x, y in q.items() if x not in ("bas", "bit", "x", "y", "boyut", "renk")}, "metin": q["metin"], "bas": a_, "bit": b_,
                           "x": d.say(q.get("x"), 540, -2000, 3000, "yazilar.x"), "y": d.say(q.get("y"), 300, -2000, 4000, "yazilar.y"),
                           "boyut": d.say(q.get("boyut"), 72, 12, 400, "yazilar.boyut"),
                           "renk": q.get("renk") if _renk_mi(q.get("renk")) else "#FFFFFF"})
    out["yazilar"] = yz
    # ses
    se = p.get("ses") if isinstance(p.get("ses"), dict) else {}
    out["ses"] = {**{x: y for x, y in se.items() if x not in ("seviye_db", "giris_fade_sn", "cikis_fade_sn")},
                  "seviye_db": d.say(se.get("seviye_db"), 0.0, -60.0, 20.0, "ses.seviye_db"),
                  "giris_fade_sn": d.say(se.get("giris_fade_sn"), 0.02, 0.0, 5.0, "ses.giris_fade_sn"),
                  "cikis_fade_sn": d.say(se.get("cikis_fade_sn"), 0.05, 0.0, 10.0, "ses.cikis_fade_sn")}
    # yorumlar
    yo = p.get("yorumlar") if isinstance(p.get("yorumlar"), dict) else {}
    ogeler = []
    for i, q in enumerate(yo.get("ogeler") or []):
        if isinstance(q, dict):
            ogeler.append(_oge_temiz(q, i))
    out["yorumlar"] = {**{x: y for x, y in yo.items() if x not in ("aktif", "sablon_id", "ogeler")},
                       "aktif": bool(yo.get("aktif", True)), "sablon_id": yo.get("sablon_id") if isinstance(yo.get("sablon_id"), str) else None, "ogeler": ogeler}
    # zoomlar
    zl = []
    for q in p.get("zoomlar") or []:
        if isinstance(q, dict):
            a_, b_ = d.say(q.get("bas"), 0, 0, D, "zoomlar.bas"), d.say(q.get("bit"), 0, 0, D, "zoomlar.bit")
            if b_ - a_ > 0.1:
                zl.append({"bas": a_, "bit": b_, "oran": d.say(q.get("oran"), 0.06, 0.0, 1.0, "zoomlar.oran"), "rampa": d.say(q.get("rampa"), 0.45, 0.05, 5.0, "zoomlar.rampa")})
    out["zoomlar"] = sorted(zl, key=lambda z: z["bas"])
    # kapak
    ka = {**var["kapak"], **(p.get("kapak") if isinstance(p.get("kapak"), dict) else {})}
    if ka.get("mod") not in ("oto", "dosya", "video"):
        ka["mod"] = "oto"
    if ka.get("arka") not in KAPAK_ARKA:
        ka["arka"] = "ayni_an_bulanik"
    ka["sn"] = None if ka.get("sn") is None else d.say(ka.get("sn"), 0.0, 0.0, D, "kapak.sn")
    ka["ilgili_sn"] = None if ka.get("ilgili_sn") is None else d.say(ka.get("ilgili_sn"), 0.0, 0.0, D, "kapak.ilgili_sn")
    kb = ka.get("kutu")
    try:
        ka["kutu"] = None if kb is None else {a_: float(kb[a_]) for a_ in "xywh"}
        if ka["kutu"] and (ka["kutu"]["w"] <= 0 or ka["kutu"]["h"] <= 0):
            raise ValueError
    except (TypeError, KeyError, ValueError):
        d.u.append("kapak.kutu geçersiz atıldı")
        ka["kutu"] = None
    if ka["mod"] == "dosya" and (not isinstance(ka.get("dosya"), str) or not ka["dosya"]):
        d.h.append("kapak.mod 'dosya' ama dosya yok.")
    out["kapak"] = ka
    # çıktı
    ci = p.get("cikti") if isinstance(p.get("cikti"), dict) else {}
    out["cikti"] = {**{x: y for x, y in ci.items() if x not in ("genislik", "yukseklik", "fps")},
                    "genislik": int(d.say(ci.get("genislik"), 1080, 144, 4320, "cikti.genislik")), "yukseklik": int(d.say(ci.get("yukseklik"), 1920, 256, 7680, "cikti.yukseklik")),
                    "fps": None if ci.get("fps") is None else d.say(ci.get("fps"), 30.0, 1, 120, "cikti.fps")}
    return out, d.h, d.u


def oyun_en_boy(proje=None):
    """Short'taki oyun diliminin en/boy oranı: oyun kutusu bu orana kilitli. proje yoksa kamera+oyun varsayılanı."""
    if proje is None:
        return 1080 / (1920 - round(UST_ORAN_VARSAYILAN * 1920))
    d = dilim_pikselleri(proje)
    o = [x for x in d if x[0] == "oyun"][0]
    return 1080 / (o[2] - o[1])


def _ust_px(ust_oran):
    v = ust_oran if isinstance(ust_oran, (int, float)) and not isinstance(ust_oran, bool) and ust_oran == ust_oran else UST_ORAN_VARSAYILAN
    return int(round(min(max(float(v), 0.15), 0.5) * 1920))


def _oyun_orani_kamerali(ust_oran, chat):
    o = [x for x in dilimler(True, chat, ust_oran if isinstance(ust_oran, (int, float)) and not isinstance(ust_oran, bool) else UST_ORAN_VARSAYILAN) if x[0] == "oyun"][0]
    return 1080 / max(2, round((o[2] - o[1]) * 1920))


def _kutu_temiz(b):
    """{x,y,w,h} (piksel ya da hepsi <=1 ise oran) -> temiz float sözlüğü; geçersizse ValueError/TypeError/KeyError."""
    q = {a: float(b[a]) for a in "xywh"}
    if not all(math.isfinite(v) for v in q.values()) or q["w"] <= 0 or q["h"] <= 0 or q["x"] < 0 or q["y"] < 0:
        raise ValueError
    return q


def _oyun_temiz(oy, W, H, d, oran_hedef=None):
    """kirpma.ust_alt.oyun {x,y,w,h} (piksel; hepsi <=1 ise oran) -> temiz sözlük (aynı birimde) ya da None (yok/geçersiz).
    Oran kilitli değilse merkezden düzeltir, kaynağa sığdırır; uyarı yazar."""
    if oy is None:
        return None
    try:
        x, y, w, h = (float(oy[a]) for a in "xywh")
        if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
            raise ValueError
    except (TypeError, KeyError, ValueError):
        d.u.append("kirpma.ust_alt.oyun geçersiz atıldı (otomatik oyun kırpması)")
        return None
    oran = max(x, y, w, h) <= 1.0
    if oran:
        x, y, w, h = x * W, y * H, w * W, h * H
    r = oran_hedef or oyun_en_boy()
    cx, cy = x + w / 2, y + h / 2
    w2, h2 = w, h
    if abs(w / h - r) > 0.01 * r:
        h2 = min(h, w / r)
        w2 = h2 * r
    sc = min(1.0, W / w2, H / h2)
    w2, h2 = w2 * sc, h2 * sc
    x2, y2 = min(max(cx - w2 / 2, 0), W - w2), min(max(cy - h2 / 2, 0), H - h2)
    if abs(w2 - w) > 1 or abs(h2 - h) > 1 or abs(x2 - x) > 1 or abs(y2 - y) > 1:
        d.u.append("kirpma.ust_alt.oyun: oran Short oyun alanına kilitli, merkezden düzeltildi")
    if oran:
        return {"x": x2 / W, "y": y2 / H, "w": w2 / W, "h": h2 / H}
    return {"x": x2, "y": y2, "w": w2, "h": h2}


def oyun_kutusu(proje, W, H):
    """kirpma.ust_alt.oyun -> kaynak pikseli {x,y,w,h} (çift tamsayı) ya da None (yoksa otomatik kırpma sürer)."""
    oy = (proje["kirpma"].get("ust_alt") or {}).get("oyun")
    if not oy:
        return None
    x, y, w, h = (float(oy[a]) for a in "xywh")
    if max(x, y, w, h) <= 1.0:
        x, y, w, h = x * W, y * H, w * W, h * H
    w, h = max(2, int(w) // 2 * 2), max(2, int(h) // 2 * 2)
    return {"x": min(max(int(x) // 2 * 2, 0), W - w), "y": min(max(int(y) // 2 * 2, 0), H - h), "w": w, "h": h}


def _renk_mi(r, alfa=False):
    if not isinstance(r, str) or not r.startswith("#"):
        return False
    h = r[1:]
    return len(h) in ((6, 8) if alfa else (6,)) and all(c in "0123456789abcdefABCDEF" for c in h)


def _birlestir_aralik(a):
    a = sorted([list(x) for x in a])
    out = []
    for x in a:
        if out and x[0] <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], x[1])
        else:
            out.append(x)
    return out


def _oge_temiz(q, i):
    from . import yorum_anim as ya
    n = ya.normallestir(q)
    n["id"] = str(q.get("id") or f"y{i + 1}")
    n["metin"] = str(q.get("metin") or "")[:500]
    png = q.get("png")
    n["png"] = png if isinstance(png, str) and png and ".." not in png.replace("\\", "/").split("/") else None
    n.pop("_itme", None)
    return n


# ---------------------------------------------------------------- G/Ç
def klasor(olay_klasoru):
    return Path(olay_klasoru) / "edit"


def oku(olay_klasoru):
    """edit/proje.json -> doğrulanmış proje ya da None (yok/bozuk)."""
    try:
        h = json.loads((klasor(olay_klasoru) / "proje.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    t, _hata, _uy = dogrula(h)
    return t


def yaz(olay_klasoru, proje):
    """Atomik yazar. Hatalı projeyi (doğrulama hatası) YAZMAZ -> ValueError."""
    t, hata, _ = dogrula(proje)
    if hata:
        raise ValueError("; ".join(hata))
    k = klasor(olay_klasoru)
    k.mkdir(parents=True, exist_ok=True)
    hedef = k / "proje.json"
    g = k / "proje.json.gecici"
    g.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(g, hedef)
    return str(hedef)


# ---------------------------------------------------------------- saf yardımcılar
def kopya(p):
    return copy.deepcopy(p)


def farklar(a, b, yol=""):
    """İki proje arasındaki değişen yolların listesi (geri al/yinele ve 'kaydedilmemiş değişiklik' için)."""
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            out += farklar(a.get(k), b.get(k), f"{yol}.{k}" if yol else k)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += farklar(x, y, f"{yol}[{i}]")
    elif a != b:
        out.append(yol)
    return out


def esit_mi(a, b):
    return not farklar(a, b)


def ana_parcalar(proje):
    """Ana bölümün tutulan kaynak aralıkları [(bas, bit)] (kesilenler çıkarılmış)."""
    an = proje["bolumler"]["ana"]
    out, imle = [], an["bas"]
    for a, b in an.get("kesilenler") or []:
        if a - imle > 0.02:
            out.append((imle, a))
        imle = max(imle, b)
    if an["bit"] - imle > 0.02:
        out.append((imle, an["bit"]))
    return out


def zaman_haritasi(proje):
    """Çıktı zaman çizelgesi: [(cikti_bas, cikti_bit, kaynak_bas, kaynak_bit, ad)] (kanca, ana parçaları, son)."""
    b = proje["bolumler"]
    parca = [("kanca", b["kanca"]["bas"], b["kanca"]["bit"])] + [("ana", a, c) for a, c in ana_parcalar(proje)] + [("son", b["son"]["bas"], b["son"]["bit"])]
    out, o = [], 0.0
    for ad, a, c in parca:
        if c - a > 0.02:
            out.append((round(o, 4), round(o + c - a, 4), a, c, ad))
            o += c - a
    return out


def toplam_sure(proje):
    h = zaman_haritasi(proje)
    return h[-1][1] if h else 0.0


def kaynaktan_ciktilar(harita, bas, bit):
    """Kaynak aralığının çıktıdaki karşılıkları [(cikti_bas, cikti_bit)] (aralık birden çok parçaya/kanca+ana'ya düşebilir)."""
    out = []
    for ob, oe, kb, ke, _ad in harita:
        a, c = max(bas, kb), min(bit, ke)
        if c - a > 0.01:
            out.append((round(ob + a - kb, 4), round(ob + c - kb, 4)))
    return out


def ciktidan_kaynaga(harita, t):
    """Çıktı sn -> kaynak sn (yoksa None)."""
    for ob, oe, kb, ke, _ad in harita:
        if ob - 1e-6 <= t <= oe + 1e-6:
            return kb + (t - ob)
    return None


def son_bas_cikti(proje):
    h = [x for x in zaman_haritasi(proje) if x[4] == "son"]
    return h[0][0] if h else toplam_sure(proje)


def kirpma_kutusu(proje, t, W, H, en_boy=None):
    """t (kaynak sn) anındaki oyun kutusu (x, y, w, h) kaynak pikseli (çift sayıya yuvarlı, kaynak içine kıstırılmış).
    en_boy verilmezse oyun diliminin oranı (yalnız oyun: 9:16)."""
    en_boy = en_boy or (EN_BOY if len(dilim_pikselleri(proje)) == 1 else oyun_en_boy(proje))
    kr = [k for k in proje["kirpma"]["kareler"]]
    if t <= kr[0]["t"] or len(kr) == 1:
        c = kr[0]
        cx, cy, ol = c["cx"], c["cy"], c["olcek"]
    elif t >= kr[-1]["t"]:
        c = kr[-1]
        cx, cy, ol = c["cx"], c["cy"], c["olcek"]
    else:
        for a, b in zip(kr, kr[1:]):
            if a["t"] <= t <= b["t"]:
                u = (t - a["t"]) / max(1e-6, b["t"] - a["t"])
                cx, cy, ol = (a[k] + (b[k] - a[k]) * u for k in ("cx", "cy", "olcek"))
                break
    ol = max(1.0, ol)
    bh = H / ol
    bw = bh * en_boy
    if bw > W:
        bw, bh = W, W / en_boy
    x = min(max(cx * W - bw / 2, 0), W - bw)
    y = min(max(cy * H - bh / 2, 0), H - bh)
    return int(x) // 2 * 2, int(y) // 2 * 2, int(bw) // 2 * 2, int(bh) // 2 * 2


def kamera_aktif(proje):
    """Üst-alt (kamera) düzeni açık mı: mod 'ust_alt', kutu var ve 'acik' kapatılmamış."""
    kr = proje["kirpma"]
    return kr["mod"] == "ust_alt" and bool(kr.get("ust_alt")) and kr["ust_alt"].get("acik", True)


def yerlesim(proje):
    """Kamera düzeninin 1080x1920 yerleşimi (render ve canlı önizleme AYNI sözlüğü kullanır): oto_edit varsayılanı, ust_oran'a göre
    kamera bandı/oyun üstü ölçeklenmiş. Varsayılan ust_oran'da sonuç eskisiyle birebir (kamera_ust 100, maks_boy 520, oyun_ust 650)."""
    from .oto_edit import VARSAYILAN
    yer = dict(VARSAYILAN["yerlesim"])
    ua = proje["kirpma"].get("ust_alt") or {}
    ust = int(round(float(ua.get("ust_oran", UST_ORAN_VARSAYILAN)) * 1920))
    f = ust / 650.0
    yer.update(oyun_ust=ust, oyun_boy=1920 - ust, kamera_ust=int(round(100 * f)), kamera_maks_boy=int(round(520 * f)))
    return yer


# ---------------------------------------------------------------- YERLEŞİM MODELİ [Oyun] [Kamera] [Chat]  (önizleme + render TEK kaynak)
CHAT_KUTUSU_VARSAYILAN = {"x": 0.74, "y": 0.0, "w": 0.26, "h": 1.0}      # yayın ekranında sağ şerit (oran)
KAMERALI_UC_UST = 0.22          # kamera+oyun+chat: kamera dilimi (Short yüksekliği oranı)
CHAT_ALT_UC = 0.22              # kamera+oyun+chat: chat dilimi
CHAT_ALT_IKI = 0.28             # oyun+chat: chat dilimi


def dilimler(kamera, chat, ust_oran=UST_ORAN_VARSAYILAN):
    """Saf: yerleşim seçiminden dilimler [(ad, y0_oran, y1_oran)] (Short yüksekliği 1920'ye oran, yukarıdan aşağı). Oyun her zaman var."""
    if kamera and chat:
        return [("kamera", 0.0, KAMERALI_UC_UST), ("oyun", KAMERALI_UC_UST, 1 - CHAT_ALT_UC), ("chat", 1 - CHAT_ALT_UC, 1.0)]
    if kamera:
        u = _ust_px(ust_oran) / 1920
        return [("kamera", 0.0, u), ("oyun", u, 1.0)]
    if chat:
        return [("oyun", 0.0, 1 - CHAT_ALT_IKI), ("chat", 1 - CHAT_ALT_IKI, 1.0)]
    return [("oyun", 0.0, 1.0)]


def yerlesim_sec(proje):
    """Seçili yerleşim {"oyun": True, "kamera": bool, "chat": bool} (eski projede kamera mod/ust_alt'tan türer, chat yok).
    (Not: yerlesim(proje) eski kamera-geometri sözlüğüdür; bu fonksiyon SEÇİMİ verir.)"""
    kr = proje["kirpma"]
    yz = kr.get("yerlesim") if isinstance(kr.get("yerlesim"), dict) else {}
    return {"oyun": True, "kamera": kamera_aktif(proje), "chat": bool(yz.get("chat")) and bool(kr.get("chat"))}


def yerlesim_ata(proje, oyun=True, kamera=False, chat=False, kamera_kutusu=None, chat_kutusu=None):
    """Projeyi YERİNDE değiştirir. Oyun her zaman açıktır (False verilse de True kalır). Kamera/chat ilk kez açılıyorsa ve kutu yoksa
    varsayılan kutu konur (kamera: yuz_bul sonucu kamera_kutusu verilebilir; chat: sağ şerit). Kapatılan kutu KORUNUR (yeniden açınca aynı).
    -> yerlesim_sec(proje)."""
    kr = proje["kirpma"]
    W, H = float(proje["kaynak"]["genislik"]), float(proje["kaynak"]["yukseklik"])
    if kamera:
        ua = kr.get("ust_alt") if isinstance(kr.get("ust_alt"), dict) else None
        kb = kamera_kutusu or (ua or {}).get("kamera")
        if not kb:
            kw = 0.22 * W
            kb = {"x": W - kw - 0.02 * W, "y": 0.02 * H, "w": kw, "h": kw * 9 / 16}          # sağ üst köşe, 16:9
        kr["mod"] = "ust_alt"
        kr["ust_alt"] = {**(ua or {}), "kamera": {a: float(kb[a]) for a in "xywh"}, "acik": True}
    elif isinstance(kr.get("ust_alt"), dict):
        kr["ust_alt"]["acik"] = False                  # mod 'ust_alt' kalır, kutu korunur (kamera_aktif False)
    if chat:
        kr["chat"] = {a: float(v) for a, v in (chat_kutusu or kr.get("chat") or CHAT_KUTUSU_VARSAYILAN).items() if a in "xywh"}
    kr["yerlesim"] = {"oyun": True, "kamera": bool(kamera), "chat": bool(chat)}
    ua = kr.get("ust_alt")
    if kamera and isinstance(ua, dict) and ua.get("oyun"):      # oyun kutusu yeni dilim oranına göre (dogrula ile aynı kural): önizleme = render
        oy = _oyun_temiz(ua["oyun"], W, H, _Dg(), _oyun_orani_kamerali(ua.get("ust_oran"), bool(chat)))
        if oy:
            ua["oyun"] = oy
    return yerlesim_sec(proje)


def yerlesim_dilimleri(proje):
    """Çıktı (1080x1920) dilimleri [(ad, y0_oran, y1_oran)]: ad kamera | oyun | chat. Önizleme ve render AYNI fonksiyonu kullanır."""
    y = yerlesim_sec(proje)
    ua = proje["kirpma"].get("ust_alt") or {}
    return dilimler(y["kamera"], y["chat"], ua.get("ust_oran", UST_ORAN_VARSAYILAN))


def dilim_pikselleri(proje, Y=1920):
    """yerlesim_dilimleri'nin tam sayı (çift) pikseli [(ad, y0, y1)] — Y yüksekliğinde tuval; komşu dilimler boşluksuz biter."""
    d = yerlesim_dilimleri(proje)
    sinir = [0] + [int(round(a[2] * Y / 2) * 2) for a in d[:-1]] + [Y]
    return [(a[0], sinir[i], sinir[i + 1]) for i, a in enumerate(d)]


def dilim_icerik(ad, kw, kh, dilim_h, genislik=1080):
    """Kamera/chat içeriğinin dilim içindeki yeri (içerik oranı korunur, dilimin ortasında; kamera kenar boşluklu, chat dilimi doldurur).
    -> (cw, ch, x, y) dilime göre piksel."""
    en, boy = (1000, int(dilim_h * 0.8)) if ad == "kamera" else (genislik, dilim_h)
    r = min(en / kw, boy / kh)
    cw, ch = max(2, int(kw * r) // 2 * 2), max(2, int(kh * r) // 2 * 2)
    return cw, ch, (genislik - cw) // 2, (dilim_h - ch) // 2


def chat_kutusu(proje, W, H):
    """kirpma.chat -> kaynak pikseli {x,y,w,h} (çift tamsayı, kaynak içine kıstırılmış) ya da None."""
    q = proje["kirpma"].get("chat")
    if not q:
        return None
    x, y, w, h = (float(q[a]) for a in "xywh")
    if max(x, y, w, h) <= 1.0:
        x, y, w, h = x * W, y * H, w * W, h * H
    w, h = min(max(16, int(w) // 2 * 2), int(W) // 2 * 2), min(max(16, int(h) // 2 * 2), int(H) // 2 * 2)
    return {"x": min(max(int(x) // 2 * 2, 0), int(W) - w), "y": min(max(int(y) // 2 * 2, 0), int(H) - h), "w": w, "h": h}


def oyun_kaynak_kutusu(proje, W, H, kamera_kutu=None):
    """Kamera YOK/açık, sabit oyun kutusu (kullanıcının kirpma.ust_alt.oyun'u ya da kameranın karşı yanından otomatik) -> {x,y,w,h} kaynak pikseli,
    oyun diliminin oranında. Kamera yok ve oyun kutusu yoksa None (o zaman kirpma.kareler yolu: kirpma_kutusu)."""
    r = oyun_en_boy(proje)
    ok = oyun_kutusu(proje, W, H) if kamera_kutu is not None else None
    if ok:
        return ok
    if kamera_kutu is None:
        return None
    gw = int(round(min(W, H * r) / 2) * 2)
    gh = int(round(gw / r / 2) * 2)
    gh = min(gh, int(H) // 2 * 2)
    orta = (W - gw) // 2
    kx, kw = kamera_kutu["x"], kamera_kutu["w"]
    if kx + kw / 2 < W / 2:
        gx = max(orta, min(kx + kw + 28, W - gw))
    else:
        gx = min(orta, max(kx - 28 - gw, 0))
    return {"x": int(gx) // 2 * 2, "y": int((H - gh) / 2) // 2 * 2, "w": gw, "h": gh}


# ---------------------------------------------------------------- bölüm ekle/çıkar ("+ Kanca", "+ Son", "+ Ana akış")
def bolum_var_mi(proje, ad):
    b = proje["bolumler"][ad]
    return b["bit"] - b["bas"] > 0.02


def bolum_sil(proje, ad):
    """Bölümü boşaltır (bas == bit); yerinde. Hiç süre kalacaksa ValueError (proje değişmez)."""
    if ad not in ("kanca", "ana", "son"):
        raise ValueError("Bilinmeyen bölüm.")
    yeni = copy.deepcopy(proje)
    b = yeni["bolumler"][ad]
    b["bit"] = b["bas"]
    if ad == "ana":
        b["kesilenler"] = []
    if toplam_sure(yeni) <= 0.02:
        raise ValueError("Videoda en az bir bölüm kalmalı.")
    proje["bolumler"] = yeni["bolumler"]
    return proje


def bolum_ekle(proje, ad, bas=None, bit=None, sure=None):
    """Silinmiş (boş) ya da var olan bölümü YERİNDE geri koyar. kaynak saniyesi: kanca (varsayılan 1,5 sn, bas yoksa ana akışın başı),
    ana (varsayılan: videonun tamamı; son bölüm varsa onun başına kadar), son (varsayılan 6 sn; bas yoksa ana akışın sonu — ana akış
    sonu kaynak sonuna dayalıysa ana akış kısaltılır). Geçersizse ValueError (proje değişmez). Dönüş: proje."""
    if ad not in ("kanca", "ana", "son"):
        raise ValueError("Bilinmeyen bölüm.")
    D = float(proje["kaynak"]["sure"])
    yeni = copy.deepcopy(proje)
    bl = yeni["bolumler"]
    an, so, kn = bl["ana"], bl["son"], bl["kanca"]
    if ad == "kanca":
        b0 = float(an["bas"] if bas is None else bas)
        b1 = b0 + float(sure if sure is not None else 1.5) if bit is None else float(bit)
        kn["bas"], kn["bit"] = max(0.0, min(b0, D)), max(0.0, min(b1, D))
        ok = kn["bit"] - kn["bas"] > 0.1
    elif ad == "ana":
        b0 = 0.0 if bas is None else float(bas)
        b1 = (so["bas"] if bolum_var_mi(yeni, "son") else D) if bit is None else float(bit)
        an["bas"], an["bit"] = max(0.0, min(b0, D)), max(0.0, min(b1, D))
        an["kesilenler"] = [r for r in an.get("kesilenler") or [] if r[1] > an["bas"] and r[0] < an["bit"]]
        if bolum_var_mi(yeni, "son") and so["bas"] < an["bit"]:
            so["bas"] = an["bit"]
            so["bit"] = max(so["bit"], so["bas"])
        ok = an["bit"] - an["bas"] > 0.1
    else:
        sr = float(sure if sure is not None else 6.0)
        b0 = float(an["bit"] if bas is None else bas)
        if bit is None and b0 > D - 0.5 and bas is None:           # ana akış kaynağın sonuna kadar: sonuna yer aç
            b0 = max(an["bas"] + 0.5, D - sr)
            an["bit"] = round(b0, 3)
            an["kesilenler"] = [[a, min(b, b0)] for a, b in an.get("kesilenler") or [] if a < b0]
        b1 = b0 + sr if bit is None else float(bit)
        so["bas"], so["bit"] = max(0.0, min(b0, D)), max(0.0, min(b1, D))
        so.setdefault("ses_modu", "azalarak")
        ok = so["bit"] - so["bas"] > 0.1
    if not ok:
        raise ValueError("Bölüm için yeterli süre yok (kaynakta bu aralık çok kısa).")
    t, hata, _ = dogrula(yeni)
    if hata:
        raise ValueError("; ".join(hata))
    proje["bolumler"] = t["bolumler"]
    return proje


# ---------------------------------------------------------------- oto plandan ilk proje
def _json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def kaynak_dosyasi(olay_klasoru):
    """(dosya_adi, ofset_sn) — kesit_genis.mp4 varsa o ve kesit zamanı + ofset; yoksa kesit.mp4, 0."""
    from .oto_edit import genis_ofset
    k = Path(olay_klasoru)
    if (k / "kesit_genis.mp4").is_file():
        o = genis_ofset(k)
        if o is not None and o >= -0.5:
            return "kesit_genis.mp4", max(0.0, o)
    return "kesit.mp4", 0.0


def oto_plandan_proje(olay_klasoru):
    """oto_edit.json (oto_edit_uret çıktısı) -> ilk proje (kaynak = kesit_genis.mp4 varsa o, yoksa kesit.mp4; zamanlar kaynak sn).
    oto_edit.json yoksa ya da bozuksa: kesit_durumu/neden_olay/uretim_medya'dan basit bir plan (kanca + ana akış + azalan son).
    Kaynak dosya yoksa FileNotFoundError."""
    from .arac import kesit_bilgisi
    k = Path(olay_klasoru)
    dosya, of = kaynak_dosyasi(k)
    yol = k / dosya
    if not yol.is_file():
        raise FileNotFoundError(f"{dosya} yok")
    b = kesit_bilgisi(yol)
    v = b["video"] or {}
    D = b["sure_sn"]
    p = varsayilan_proje({"dosya": dosya, "sure": D, "genislik": v.get("genislik", 1920), "yukseklik": v.get("yukseklik", 1080), "fps": round(v.get("fps", 30.0), 3)})
    oe = _json(k / "oto_edit.json")
    cl = lambda t: min(max(float(t) + of, 0.0), D)         # kesit saniyesi -> kaynak saniyesi
    if oe.get("durum") == "tamam" and isinstance(oe.get("bolumler"), list) and len(oe["bolumler"]) >= 3:
        kn, ana, so = oe["kanca"], oe.get("tutulan_parcalar") or [], oe["bolumler"][2]
        pen = oe["bolumler"][1].get("kaynak_pencere") or [0.0, ana[-1][1] if ana else D]
        bl = p["bolumler"]
        bl["kanca"] = {"bas": cl(kn["bas"]), "bit": cl(kn["bit"])}
        bl["ana"] = {"bas": cl(pen[0]), "bit": cl(pen[1]), "kesilenler": [[cl(x["kaynak_bas"]), cl(x["kaynak_bit"])] for x in oe.get("kesimler") or []]}
        sure_son = max(0.0, float(so.get("cikti_bit", 0)) - float(so.get("cikti_bas", 0)))
        son_bas = so.get("kesit_bas") if so.get("kesit_bas") is not None else pen[1]       # eski çıktıda tepki tekrarıydı: ana akıştan devam
        bl["son"] = {"bas": cl(son_bas), "bit": min(D, cl(son_bas) + sure_son), "ses_modu": so.get("ses_mod") or "azalarak",
                     "azalma_sn": float(((oe.get("ayar") or {}).get("yorum") or {}).get("azalma_sn", 2.0))}
        ay = oe.get("altyazi") or {}
        harita = zaman_haritasi({"bolumler": bl})
        p["altyazi"]["parcalar"] = []
        for g in ay.get("gruplar") or []:
            ks = ciktidan_kaynaga(harita, g["bas_sn"] + 0.001)
            ke = ciktidan_kaynaga(harita, g["bit_sn"] - 0.001)
            if ks is not None and ke is not None and ke > ks:
                p["altyazi"]["parcalar"].append({"bas": round(ks, 3), "bit": round(ke, 3), "metin": g["metin"]})
        y0 = _yerlesim_altyazi(oe)
        if y0:
            p["altyazi"]["stil"]["konum_y"] = y0
        p["altyazi"]["aktif"] = bool(p["altyazi"]["parcalar"])
        zl = []
        for z in oe.get("zoom") or []:
            ad = z.get("bolum")
            if ad == "kanca":
                a_ = bl["kanca"]["bas"] + z["bas_sn"]; b_ = bl["kanca"]["bas"] + z["bit_sn"]
            elif ad == "olay":
                a_, b_ = _ana_yerel_kaynak(bl, z["bas_sn"], z["bit_sn"])
            else:
                a_ = bl["son"]["bas"] + z["bas_sn"]; b_ = bl["son"]["bas"] + z["bit_sn"]
            if a_ is not None and b_ is not None and b_ - a_ > 0.1:
                zl.append({"bas": round(a_, 3), "bit": round(b_, 3), "oran": z["oran"], "rampa": 0.45})
        p["zoomlar"] = zl
        # yüz kamerası düzeni
        yl = oe.get("yerlesim") or {}
        if yl.get("tur") == "yuz_kamerali" and isinstance(yl.get("yuz_kutusu"), dict):
            kb = yl["yuz_kutusu"]
            p["kirpma"]["mod"] = "ust_alt"
            p["kirpma"]["ust_alt"] = {"kamera": {a_: float(kb[a_]) for a_ in "xywh"}}
        # yorumlar (PNG ölçüleri taslak.yorum_yerlesim ile; çıktı: x merkez, y merkez, "kayarak" gelir)
        p["yorumlar"] = {"sablon_id": None, "ogeler": _oto_yorumlar(k, oe, bl, harita, yl)}
    else:
        _basit_plan(k, p, of, D)
    _zenginlestir(k, p)
    return dogrula(p)[0]


def _zenginlestir(k, p):
    """Oto edit HER ŞEYİ içerir: eksik kalan öğeler (altyazı, kanca yazısı, son yorumlar, boş bölümler) varolan çıktılardan eklenir.
    Hepsi projede ayrı öğedir (altyazi.aktif / yorumlar.aktif / yazilar / bolumler.*): kullanıcı tek tek siler, geri ekler. Veri yoksa atlanır."""
    from . import edit_ai
    for ad in ("kanca", "son"):
        if not bolum_var_mi(p, ad):
            try:
                bolum_ekle(p, ad)
            except ValueError:
                pass
    if not p["altyazi"]["parcalar"]:
        try:
            p["altyazi"]["parcalar"] = edit_ai.altyazi_uret(k, p)
        except edit_ai.VeriYok:
            pass
    p["altyazi"]["aktif"] = bool(p["altyazi"]["parcalar"])
    if not p["yazilar"]:
        try:
            y = edit_ai.kanca_uret(k, p).get("yazi")
            if y and bolum_var_mi(p, "kanca"):
                y = dict(y, bas=p["bolumler"]["kanca"]["bas"], bit=p["bolumler"]["kanca"]["bit"])
                p["yazilar"] = [y]
        except edit_ai.VeriYok:
            pass
    if not p["yorumlar"]["ogeler"] and bolum_var_mi(p, "son"):
        try:
            p["yorumlar"]["ogeler"] = edit_ai.yorum_sec(k, p)
            p["yorumlar"]["aktif"] = True
        except Exception:       # noqa — chat/PNG yok: yorumsuz devam (VeriYok dahil)
            pass
    return p


def _yerlesim_altyazi(oe):
    ay = (oe.get("ayar") or {}).get("yerlesim") or {}
    yl = oe.get("yerlesim") or {}
    if yl.get("tur") == "yuz_kamerali":
        return ay.get("altyazi_ust_kamerali")
    if yl.get("tur") == "yatay_bulanik":
        return ay.get("altyazi_ust_yatay")
    return ay.get("altyazi_ust_dikey")


def _ana_yerel_kaynak(bl, a, b):
    """'olay' bölümü yerel çıktı saniyesi -> kaynak saniyesi aralığı (parçalar üzerinden)."""
    pr = {"bolumler": bl}
    parcalar = ana_parcalar(pr)
    def esle(t):
        o = 0.0
        for x, y in parcalar:
            if t <= o + (y - x) + 1e-6:
                return x + (t - o)
            o += y - x
        return None
    return esle(a), esle(b)


def _oto_yorumlar(k, oe, bl, harita, yl):
    try:
        from .taslak import yorum_yerlesim
        from .oto_edit import VARSAYILAN
    except ImportError:
        return []
    yer = {**VARSAYILAN["yerlesim"], **((oe.get("ayar") or {}).get("yerlesim") or {})}
    kam = yl.get("tur") == "yuz_kamerali"
    ay = {"dikey_yorum_ust": yer["yorum_ust_kamerali"] if kam else yer["yorum_ust_yatay"],
          "dikey_yorum_alt": yer["yorum_alt_kamerali"] if kam else yer["yorum_alt_yatay"],
          "yorum_maks_genislik": yer["yorum_maks_genislik"], "yorum_aralik_px": yer["yorum_aralik_px"]}
    pn = [k / "yorumlar" / y["png"] for y in oe.get("yorumlar") or []]
    pn = [x for x in pn if x.is_file()]
    if not pn:
        return []
    yp = yorum_yerlesim(pn, ay, True)
    son_cikti = son_bas_cikti({"bolumler": bl})
    out = []
    for i, (y, yo) in enumerate(zip(yp, oe.get("yorumlar") or [])):
        out.append({"id": f"y{i + 1}", "metin": "", "png": f"yorumlar/{Path(y['png']).name}", "w": y["w"], "h": y["h"], "x": 540.0, "y": y["y"] + y["h"] / 2,
                    "z": i, "gecikme": max(0.0, float(yo["dusus_sn"]) - son_cikti),
                    "giris": {"tur": "kayarak", "yon": "ust", "mesafe": 45, "sure": 0.25}, "cikis": {"tur": "yok"}, "kalis": None})
    return out


def _basit_plan(k, p, of, D):
    from .kapak import olay_sn_oku
    bl = p["bolumler"]
    hook = _json(k / "neden_olay.json").get("saniye")
    tepki = (_json(k / "uretim_medya.json").get("tepki") or {})
    olay = olay_sn_oku(k)
    merkez = hook if isinstance(hook, (int, float)) else (tepki.get("tepe_sn") if isinstance(tepki.get("tepe_sn"), (int, float)) else olay)
    if merkez is None:
        merkez = max(0.0, (D - of) / 2)
    merkez = min(max(float(merkez) + of, 0.0), D)
    kb = max(0.0, merkez - 0.4)
    bl["kanca"] = {"bas": kb, "bit": min(D, kb + 1.5)}
    ref = olay + of if olay is not None else merkez
    bit = min(D, max(merkez, ref) + 6.0)
    ana_bas = max(0.0, bit - 40.0)
    son_sure = min(6.0, max(0.0, D - bit))
    bl["ana"] = {"bas": ana_bas, "bit": bit, "kesilenler": []}
    bl["son"] = {"bas": bit, "bit": bit + son_sure, "ses_modu": "azalarak", "azalma_sn": 2.0}


# ---------------------------------------------------------------- Özellikler paneli yardımcıları
def bosluk_kesilenleri(olay_klasoru, proje):
    """Ana bölümün sessiz aralıkları (bosluk.py mantığı; kullanıcı kesilenlerinden BAĞIMSIZ, yalnız otomatik olanlar) -> [[bas, bit]] kaynak sn.
    Ayarlar: proje.bolumler.ana.bosluk_ayar {esik_db (None=otomatik), min_sn, pay_sn}. Kaynakta ses yoksa []. Arayüz önizlemesi + render kullanır."""
    from . import bosluk, tepki
    p, _h, _u = dogrula(proje)
    an = p["bolumler"]["ana"]
    ay = an["bosluk_ayar"]
    yol = Path(olay_klasoru) / p["kaynak"]["dosya"]
    adim = 0.1
    try:
        db = tepki.enerji_serisi(yol, adim)
    except Exception:       # noqa — ses yok / çözülemedi
        return []
    i0, i1 = int(an["bas"] / adim), int(an["bit"] / adim) + 1
    yerel = db[i0:i1]
    ses = bosluk.sessiz_araliklar(yerel, adim, None, ay["esik_db"], ay["min_sn"])
    out = []
    for a, b in ses:
        a, b = a + an["bas"] + ay["pay_sn"], b + an["bas"] - ay["pay_sn"]
        a, b = max(a, an["bas"]), min(b, an["bit"])
        if b - a >= 0.3:
            out.append([round(a, 3), round(b, 3)])
    return out


def etkin_proje(olay_klasoru, proje):
    """Render öncesi: bosluk_kes açıksa otomatik sessiz aralıkları kesilenlere ekler (kullanıcınınkiler korunur). Kopya döner."""
    p, _h, _u = dogrula(proje)
    if p["bolumler"]["ana"]["bosluk_kes"]:
        an = p["bolumler"]["ana"]
        an["kesilenler"] = _birlestir_aralik(an["kesilenler"] + bosluk_kesilenleri(olay_klasoru, p))
    return p


def yuz_bul(olay_klasoru, proje=None):
    """Yüz kamerası kutusu önerisi {x,y,w,h,guven} (kaynak piksel) ya da None (bulunamadı / dikey kaynak). [Yüzü bul] düğmesi."""
    from . import yuz_kamera
    from .arac import kesit_bilgisi
    k = Path(olay_klasoru)
    dosya = ((proje or {}).get("kaynak") or {}).get("dosya") or kaynak_dosyasi(k)[0]
    try:
        b = kesit_bilgisi(k / dosya)
        v = b["video"]
        r = yuz_kamera.bul(k / dosya, v["genislik"], v["yukseklik"]) if v else None
    except Exception:       # noqa
        return None
    return {x: r[x] for x in ("x", "y", "w", "h", "guven")} if r else None
