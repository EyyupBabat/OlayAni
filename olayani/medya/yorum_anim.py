"""Yorum animasyonu: TEK KAYNAK hesap. Qt önizleme ve ffmpeg render aynı ifade ağacından beslenir.

Koordinat: 1080x1920 çıktı tuvali, piksel, (x, y) = yorum kutusunun MERKEZİ (ekran dışı serbest). Zaman: yorum bölümünün
(ya da çağıranın seçtiği sıfır noktasının) saniyesi.

  konum(oge, t) -> (x, y, opaklik 0-1, olcek, aci_derece)
  ffmpeg_ifadeleri(oge, T="t", t0=0.0, k=1.0) -> {"x","y","alpha","olcek", "overlay_x","overlay_y", ...}  (ffmpeg ifadeleri)
  hazirla(ogeler) -> "yigin" girişli ögelere itme (önceki yorumları yukarı iter) bilgisini ekleyip kopya döner
  ifade_degerlendir(ifade_str, t) -> sayı (ffmpeg ifadesini Python'da çözer; testlerde ifade == konum doğrulaması için)

Öge (dict): {"id", "metin", "png", "w", "h", "x", "y" (hedef merkez), "olcek": 1.0, "aci": 0, "z": 0,
             "gecikme": sn, "giris": {"tur","sure","yon","mesafe","genlik","aralik"}, "kalis": sn|None,
             "cikis": {"tur": yok|solarak|kayarak|ansizin, "sure", "yon", "mesafe"}}
Giriş türleri: ansizin, isinlanma, kayarak, belirme, sarsintili, ziplama, ekran_disindan (8 yön), yigin.
Yönler (giriş: nereden gelir / çıkış: nereye gider): sag, sol, ust, alt, sag_ust, sol_ust, sag_alt, sol_alt.
Şablonlar: data/yorum_sablonlari/<id>.json (+ kodda gömülü, silinemez 5 şablon).
"""
import copy, json, math, os, re
from pathlib import Path

from .arac import KOK

TUVAL = (1080, 1920)
GIRIS_TURLERI = ("ansizin", "isinlanma", "kayarak", "belirme", "sarsintili", "ziplama", "ekran_disindan", "yigin")
CIKIS_TURLERI = ("yok", "solarak", "kayarak", "ansizin")
YONLER = ("sag", "sol", "ust", "alt", "sag_ust", "sol_ust", "sag_alt", "sol_alt")
_BIRIM = {"sag": (1, 0), "sol": (-1, 0), "ust": (0, -1), "alt": (0, 1), "sag_ust": (1, -1), "sol_ust": (-1, -1), "sag_alt": (1, 1), "sol_alt": (-1, 1)}
VARSAYILAN_SURE = {"ansizin": 0.0, "isinlanma": 0.2, "kayarak": 0.5, "belirme": 0.3, "sarsintili": 0.6, "ziplama": 0.8, "ekran_disindan": 0.4, "yigin": 0.3}


# ---------------------------------------------------------------- ifade ağacı (Python + ffmpeg aynı kaynak)
class N:
    """Küçük ifade ağacı: .deger(t) Python'da, .ff(T) ffmpeg ifadesi olarak hesaplanır."""
    __slots__ = ("op", "a")

    def __init__(self, op, *a):
        self.op, self.a = op, a

    def __add__(s, o): return N("+", s, _n(o))
    def __radd__(s, o): return N("+", _n(o), s)
    def __sub__(s, o): return N("-", s, _n(o))
    def __rsub__(s, o): return N("-", _n(o), s)
    def __mul__(s, o): return N("*", s, _n(o))
    def __rmul__(s, o): return N("*", _n(o), s)
    def __truediv__(s, o): return N("/", s, _n(o))
    def __neg__(s): return N("*", N("c", -1.0), s)

    def sabit_mi(s):
        return s.op == "c"

    def deger(s, t):
        o, a = s.op, s.a
        if o == "c": return a[0]
        if o == "t": return t
        if o == "if": return a[1].deger(t) if a[0].deger(t) else a[2].deger(t)     # yalnız seçilen dal
        v = [x.deger(t) for x in a]
        if o == "+": return v[0] + v[1]
        if o == "-": return v[0] - v[1]
        if o == "*": return v[0] * v[1]
        if o == "/": return v[0] / v[1] if v[1] else 0.0
        if o == "clip": return min(max(v[0], v[1]), v[2])
        if o == "sin": return math.sin(v[0])
        if o == "cos": return math.cos(v[0])
        if o == "abs": return abs(v[0])
        if o == "exp": return math.exp(v[0])
        if o == "pow": return math.pow(v[0], v[1])
        if o == "min": return min(v[0], v[1])
        if o == "max": return max(v[0], v[1])
        if o == "lt": return 1.0 if v[0] < v[1] else 0.0
        if o == "gte": return 1.0 if v[0] >= v[1] else 0.0
        raise ValueError(o)

    def ff(s, T="t"):
        o, a = s.op, s.a
        if o == "c":
            v = a[0]
            r = f"{v:.6g}" if abs(v) >= 1e-6 or v == 0 else f"{v:.3e}"
            return f"({r})" if v < 0 else r
        if o == "t": return T
        sub = [x.ff(T) for x in a]
        if o in "+-*/": return f"({sub[0]}{o}{sub[1]})"
        return f"{o}({','.join(sub)})"


def _n(x):
    return x if isinstance(x, N) else N("c", float(x))


def _f(op, *a):
    return N(op, *[_n(x) for x in a])


T_ = N("t")


def clip(x, lo, hi): return _f("clip", x, lo, hi)
def lt(a, b): return _f("lt", a, b)
def gte(a, b): return _f("gte", a, b)
def jos(c, a, b): return _f("if", c, a, b)
def sin(x): return _f("sin", x)
def cos(x): return _f("cos", x)
def mut(x): return _f("abs", x)
def us(x, n): return _f("pow", x, n)
def ustel(x): return _f("exp", x)


def ilerleme(a, d):
    """0..1 ilerleme: t=a'da 0, a+d'de 1."""
    return clip((T_ - a) / max(d, 1e-3), 0.0, 1.0)


def yumusak(u): return u * u * (3.0 - 2.0 * u)
def cikis3(u): return 1.0 - us(1.0 - u, 3)
def giris3(u): return u * u * u
def geri(u): return 1.0 + 2.70158 * us(u - 1.0, 3) + 1.70158 * us(u - 1.0, 2)


# ---------------------------------------------------------------- öge normalleştirme
def _sayi(v, varsayilan):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else float(varsayilan)


def normallestir(oge):
    """Eksik alanları doldurur, bilinmeyen türleri güvenli varsayılana çeker. Yeni dict döner."""
    o = copy.deepcopy(oge)
    o["w"], o["h"] = max(2.0, _sayi(o.get("w"), 800)), max(2.0, _sayi(o.get("h"), 120))
    o["x"], o["y"] = _sayi(o.get("x"), TUVAL[0] / 2), _sayi(o.get("y"), TUVAL[1] * 0.6)
    o["olcek"], o["aci"], o["z"] = max(0.05, _sayi(o.get("olcek"), 1.0)), _sayi(o.get("aci"), 0.0), int(_sayi(o.get("z"), 0))
    o["gecikme"] = max(0.0, _sayi(o.get("gecikme"), 0.0))
    g = dict(o.get("giris") or {})
    if g.get("tur") not in GIRIS_TURLERI:
        g["tur"] = "belirme"
    g["sure"] = max(0.0, _sayi(g.get("sure"), VARSAYILAN_SURE[g["tur"]]))
    if g["tur"] == "ansizin":
        g["sure"] = 0.0
    if g["tur"] in ("ekran_disindan", "kayarak") and g.get("yon") not in YONLER:
        g["yon"] = "sag" if g["tur"] == "ekran_disindan" else "sol"
    c = dict(o.get("cikis") or {})
    if c.get("tur") not in CIKIS_TURLERI:
        c["tur"] = "yok"
    c["sure"] = max(0.0, _sayi(c.get("sure"), 0.3 if c["tur"] != "ansizin" else 0.0))
    if c["tur"] == "kayarak" and c.get("yon") not in YONLER:
        c["yon"] = "sol"
    kal = o.get("kalis")
    o["kalis"] = None if kal is None else max(0.0, _sayi(kal, 1.5))
    if c["tur"] != "yok" and o["kalis"] is None:
        o["kalis"] = 1.5
    o["giris"], o["cikis"] = g, c
    return o


def _disari(oge, yon):
    """Kutuyu tamamen tuval dışına çıkaran (dx, dy) kayma (merkez hedefe göre)."""
    W, H = TUVAL
    ux, uy = _BIRIM[yon]
    dx = dy = 0.0
    if ux > 0: dx = W + oge["w"] / 2 + 12 - oge["x"]
    if ux < 0: dx = -oge["w"] / 2 - 12 - oge["x"]
    if uy > 0: dy = H + oge["h"] / 2 + 12 - oge["y"]
    if uy < 0: dy = -oge["h"] / 2 - 12 - oge["y"]
    return dx, dy


def bitis_sn(oge):
    """Ögenin ekranda göründüğü son an (kalıcıysa None)."""
    o = normallestir(oge)
    if o["cikis"]["tur"] == "yok":
        return None
    return o["gecikme"] + o["giris"]["sure"] + o["kalis"] + o["cikis"]["sure"]


def hazirla(ogeler):
    """'yigin' girişli ögeler için itme listesi ekler (her yeni yığın ögesi öncekileri kendi yüksekliği kadar yukarı iter).
    Kopya döner, normalleştirir, z sırasına göre DEĞİL giriş sırasına göre bırakır."""
    out = [normallestir(o) for o in ogeler]
    yigin = sorted([o for o in out if o["giris"]["tur"] == "yigin"], key=lambda o: o["gecikme"])
    for o in out:
        o["_itme"] = []
    for j, yeni in enumerate(yigin):
        for eski in yigin[:j]:
            eski["_itme"].append([yeni["gecikme"], -(yeni["h"] * yeni["olcek"] + _sayi(yeni["giris"].get("aralik"), 0.0)), 0.25])
    return out


# ---------------------------------------------------------------- ifade üretimi
def ifadeler(oge):
    """-> {'x','y','alpha','olcek'} N düğümleri (+ 'aci' sayı, 'gorunur': (bas, son|None))."""
    o = normallestir(oge)
    g0, gi, ci = o["gecikme"], o["giris"], o["cikis"]
    gs, tur = gi["sure"], gi["tur"]
    u = ilerleme(g0, gs) if gs > 0 else gte(T_, g0)
    dx = dy = N("c", 0.0)
    alpha = N("c", 1.0)
    olcek = N("c", o["olcek"])
    if tur == "isinlanma":
        olcek = o["olcek"] * (0.15 + 0.85 * geri(u))
        alpha = clip(u * 6.0, 0.0, 1.0)
    elif tur == "kayarak":
        ux, uy = _BIRIM[gi["yon"]]
        mesafe = _sayi(gi.get("mesafe"), 260.0)
        e = 1.0 - cikis3(u)
        dx, dy = ux * mesafe * e, uy * mesafe * e       # yon = nereden geldiği (sol: soldan, negatif dx -> 0)
        alpha = clip(u * 3.0, 0.0, 1.0)
    elif tur == "belirme":
        alpha = yumusak(u)
    elif tur == "sarsintili":
        A = _sayi(gi.get("genlik"), 22.0)
        sol = us(1.0 - u, 2)
        dx = A * sol * sin((T_ - g0) * 70.0)
        dy = A * 0.6 * sol * cos((T_ - g0) * 83.0)
        alpha = clip(u * 8.0, 0.0, 1.0)
    elif tur == "ziplama":
        A = _sayi(gi.get("mesafe"), 420.0)
        dy = -A * (1.0 - u) * mut(cos(u * (2.5 * math.pi)))
        alpha = clip(u * 8.0, 0.0, 1.0)
    elif tur == "ekran_disindan":
        sx, sy = _disari(o, gi["yon"])
        e = 1.0 - cikis3(u)
        dx, dy = sx * e, sy * e
    elif tur == "yigin":
        dy = o["h"] * o["olcek"] * 0.6 * (1.0 - cikis3(u))
        alpha = yumusak(u)
    # çıkış
    t_cik = g0 + gs + (o["kalis"] if o["kalis"] is not None else 0.0)
    son = None
    if ci["tur"] != "yok":
        son = t_cik + ci["sure"]
        if ci["tur"] == "ansizin" or ci["sure"] <= 0:
            alpha = alpha * lt(T_, t_cik)
        else:
            uc = ilerleme(t_cik, ci["sure"])
            if ci["tur"] == "solarak":
                alpha = alpha * (1.0 - yumusak(uc))
            else:   # kayarak
                sx, sy = _disari(o, ci["yon"])
                mesafe = ci.get("mesafe")
                if isinstance(mesafe, (int, float)) and not isinstance(mesafe, bool):
                    ux, uy = _BIRIM[ci["yon"]]
                    sx, sy = ux * float(mesafe), uy * float(mesafe)
                e = giris3(uc)
                dx, dy = dx + sx * e, dy + sy * e
                alpha = alpha * lt(T_, son)
    # yığın itmesi
    for tk, dyk, sk in o.get("_itme") or []:
        dy = dy + dyk * yumusak(ilerleme(tk, sk))
    alpha = alpha * gte(T_, g0)
    return {"x": o["x"] + dx, "y": o["y"] + dy, "alpha": alpha, "olcek": olcek, "aci": o["aci"], "gorunur": (g0, son)}


def konum(oge, t):
    """(x, y, opaklik, olcek, aci) — x,y merkez, 1080x1920 piksel. Yığın için önce hazirla(ogeler) ile hazırlanmış öge verin."""
    e = ifadeler(oge)
    t = float(t)
    return (e["x"].deger(t), e["y"].deger(t), min(1.0, max(0.0, e["alpha"].deger(t))), e["olcek"].deger(t), e["aci"])


def konum_listesi(ogeler, t):
    """Tüm ögeler için (id/sıra, konum) — yığın etkisi dahil, z sırasına göre (küçük z altta)."""
    h = hazirla(ogeler)
    return [(o.get("id", i), konum(o, t)) for i, o in sorted(enumerate(h), key=lambda p: (p[1]["z"], p[0]))]


# ---------------------------------------------------------------- ffmpeg
def _parcali(fn, t0, t1, adim=1 / 60):
    """fn(t) için t0..t1 arası parçalı-doğrusal örnekleme ifadesi (dengeli if ağacı; dışında uç değerler)."""
    n = max(2, int(math.ceil((t1 - t0) / adim)) + 1)
    ts = [t0 + (t1 - t0) * i / (n - 1) for i in range(n)]
    vs = [fn(t) for t in ts]

    def kur(i, j):
        if j - i == 1:
            a, b = vs[i], vs[j]
            if abs(b - a) < 1e-9:
                return f"{a:.4f}"
            return f"({a:.4f}+({b - a:.4f})*(t-({ts[i]:.4f}))/{ts[j] - ts[i]:.5f})"
        m = (i + j) // 2
        return f"if(lt(t,{ts[m]:.4f}),{kur(i, m)},{kur(m, j)})"
    return f"if(lt(t,{t0:.4f}),{vs[0]:.4f},if(gte(t,{t1:.4f}),{vs[-1]:.4f},{kur(0, n - 1)}))"


def _zaman_degistir(ifade, T, t0):
    """'t' degişkenini (T - t0) ile değiştir (yalnız ifade içi tam-sözcük t)."""
    yeni = f"({T}-{t0:.4f})" if t0 else T
    if yeni == "t":
        return ifade
    return re.sub(r"(?<![A-Za-z_0-9.])t(?![A-Za-z_0-9(])", yeni, ifade)


def ifade_degerlendir(ifade, t, T="t"):
    """ffmpeg ifadesini (bu modülün ürettiği alt küme) Python'da çözer. Testlerde konum() ile karşılaştırmak içindir."""
    s = re.sub(r"(?<![A-Za-z_0-9.])" + re.escape(T) + r"(?![A-Za-z_0-9(])", f"({float(t)!r})", ifade)
    s = re.sub(r"\bif\(", "_if(", s)
    ns = {"_if": lambda c, a, b: a if c else b, "lt": lambda a, b: 1.0 if a < b else 0.0, "gte": lambda a, b: 1.0 if a >= b else 0.0,
          "clip": lambda x, lo, hi: min(max(x, lo), hi), "sin": math.sin, "cos": math.cos, "abs": abs, "exp": math.exp, "pow": math.pow,
          "min": min, "max": max}
    # if() her iki dalı hesaplar; bölme sıfır güvenli sayılar kullanıldığından sorun çıkmaz
    return float(eval(s, {"__builtins__": {}}, ns))     # noqa: S307 — yalnız kendi ürettiğimiz ifade


def ffmpeg_ifadeleri(oge, T="t", t0=0.0, k=1.0, ornekle=None, en_uzun=2500):
    """Render ifadeleri. T = ffmpeg'deki zaman değişkeni adı (overlay/scale: t, geq: T), t0 = çağıranın sıfır noktasının ffmpeg zamanı
    (ifade zamanı = T - t0), k = tuval ölçeği (önizleme 0.5). Dönüş:
      x, y         : MERKEZ (k ile ölçekli piksel)      overlay_x, overlay_y: overlay filtresine ('w','h' = ölçeklenmiş kutu)
      alpha        : 0-1 ifade (None = hep 1)           olcek: ifade ya da None (sabit 1)    olcek_deger: sabit değer
      aralik       : (ilk_gorunur, son_gorunur|None) ffmpeg zaman   yontem: 'ifade'|'ornek'
    ornekle: None (uzunsa otomatik) | True | False. Parçalı-doğrusal örnekleme ifadeleri 'ifade' yerine kullanılır."""
    e = ifadeler(oge)
    g0, son = e["gorunur"]
    ham = {ad: e[ad].ff("t") for ad in ("x", "y", "alpha", "olcek")}
    uzun = any(len(v) > en_uzun for v in ham.values())
    yontem = "ornek" if (ornekle or (ornekle is None and uzun)) else "ifade"
    out = {}
    for ad in ("x", "y", "alpha", "olcek"):
        dugum = e[ad]
        if dugum.sabit_mi():
            ifade = f"{dugum.a[0]:.4f}"
        elif yontem == "ornek":
            bitis = (son if son is not None else g0 + 3.0) + 0.1
            if son is None:     # kalıcı: giriş bitince sabit
                bitis = g0 + oge_giris_sonu(oge) + 0.1
            ifade = _parcali(lambda t, d=dugum: d.deger(t), max(0.0, g0 - 0.05), max(bitis, g0 + 0.2))
        else:
            ifade = ham[ad]
        out[ad] = ifade
    out["x"] = _kat(out["x"], k)
    out["y"] = _kat(out["y"], k)
    for ad in ("x", "y", "alpha", "olcek"):
        out[ad] = _zaman_degistir(out[ad], T, t0)
    out["overlay_x"], out["overlay_y"] = f"({out['x']})-w/2", f"({out['y']})-h/2"
    out["olcek_deger"] = e["olcek"].a[0] if e["olcek"].sabit_mi() else None
    if out["olcek_deger"] is not None:
        out["olcek"] = None
    # alpha: görünür aralıkta hep 1 ise gerek yok
    out["alpha_sabit"] = e["alpha"].a[0] if e["alpha"].sabit_mi() else None
    out["aralik"] = (g0 + t0, None if son is None else son + t0)
    out["aci"] = e["aci"]
    out["yontem"] = yontem
    return out


def _kat(ifade, k):
    return ifade if abs(k - 1.0) < 1e-9 else f"(({ifade})*{k:.5f})"


def oge_giris_sonu(oge):
    o = normallestir(oge)
    return o["giris"]["sure"] + 0.25


# ---------------------------------------------------------------- şablonlar
SABLON_SURUM = 1


def _slot(x, y, giris, cikis=None, bas=0.0, kalis=None, olcek=1.0, aci=0.0, z=0):
    return {"x": x, "y": y, "giris": giris, "cikis": cikis or {"tur": "yok"}, "bas": bas, "kalis": kalis, "olcek": olcek, "aci": aci, "z": z}


def _hazir():
    h = {}
    konumlar = [(0.30, 0.38), (0.70, 0.46), (0.32, 0.54), (0.68, 0.62), (0.34, 0.70), (0.66, 0.78), (0.5, 0.33), (0.5, 0.86)]
    h["belir_kaybol"] = {"ad": "Belirip kaybolma", "aciklama": "Yorumlar belirli yerlerde belirir, bir süre durur, kaybolur.",
                         "slotlar": [_slot(x, y, {"tur": "belirme", "sure": 0.3}, {"tur": "solarak", "sure": 0.3}, bas=i / 9, kalis=1.6, z=i)
                                     for i, (x, y) in enumerate(konumlar)]}
    yonler = ["sag", "sol", "ust", "alt", "sag_ust", "sol_alt", "sol_ust", "sag_alt"]
    h["her_yonden"] = {"ad": "Her yönden", "aciklama": "Yorumlar 8 yönden hızlıca uçarak gelir, yerinde kalır.",
                       "slotlar": [_slot(x, y, {"tur": "ekran_disindan", "yon": yn, "sure": 0.35}, bas=i / 9, z=i)
                                   for i, ((x, y), yn) in enumerate(zip(konumlar, yonler))]}
    h["yigin"] = {"ad": "Yığın", "aciklama": "Yorumlar alttan gelir, öncekileri boşluksuz yukarı iter.",
                  "slotlar": [_slot(0.5, 0.80, {"tur": "yigin", "sure": 0.3}, bas=i / 9, z=i) for i in range(8)]}
    h["sarsintili"] = {"ad": "Sarsıntılı", "aciklama": "Yorumlar titreyerek belirir.",
                       "slotlar": [_slot(x, y, {"tur": "sarsintili", "sure": 0.6, "genlik": 24}, bas=i / 9, z=i) for i, (x, y) in enumerate(konumlar)]}
    h["isinlanma"] = {"ad": "Işınlanma", "aciklama": "Yorumlar ansızın pop diye ışınlanır.",
                      "slotlar": [_slot(x, y, {"tur": "isinlanma", "sure": 0.2}, bas=i / 9, z=i) for i, (x, y) in enumerate(konumlar)]}
    for i, s in h.items():
        s["id"], s["surum"], s["gomulu"] = i, SABLON_SURUM, True
    return h


HAZIR = _hazir()


def sablon_klasoru(klasor=None):
    """Şablon klasörü: argüman > OLAYANI_YORUM_SABLON_KLASORU > config.yaml edit.yorum_sablon_klasoru > <kök>/data/yorum_sablonlari."""
    if klasor:
        return Path(klasor)
    if os.environ.get("OLAYANI_YORUM_SABLON_KLASORU"):
        return Path(os.environ["OLAYANI_YORUM_SABLON_KLASORU"])
    try:
        import yaml
        with open(KOK / "config.yaml", encoding="utf-8") as f:
            y = ((yaml.safe_load(f) or {}).get("edit") or {}).get("yorum_sablon_klasoru")
        if y:
            p = Path(str(y)).expanduser()
            return p if p.is_absolute() else KOK / p
    except Exception:        # noqa
        pass
    return KOK / "data" / "yorum_sablonlari"


_ID = re.compile(r"[^a-z0-9_-]+")


def id_temizle(ad):
    s = _ID.sub("_", str(ad).strip().lower().replace("ı", "i").replace("ş", "s").replace("ğ", "g").replace("ü", "u").replace("ö", "o").replace("ç", "c")).strip("_")
    return s[:48] or "sablon"


def _slot_temiz(s):
    n = normallestir({"x": 0, "y": 0, **{k: v for k, v in s.items() if k not in ("bas",)}})
    return {"x": s.get("x", 0.5), "y": s.get("y", 0.6), "giris": n["giris"], "cikis": n["cikis"], "bas": min(1.0, max(0.0, _sayi(s.get("bas"), 0.0))),
            "kalis": n["kalis"], "olcek": n["olcek"], "aci": n["aci"], "z": n["z"]}


def sablon_dogrula(s):
    """-> temiz şablon dict (slotlarda x,y 0-1 oran; giris/cikis normalleştirilmiş). Geçersizse ValueError."""
    if not isinstance(s, dict) or not isinstance(s.get("slotlar"), list) or not s["slotlar"]:
        raise ValueError("Şablonda en az bir slot olmalı.")
    if len(s["slotlar"]) > 64:
        raise ValueError("Şablonda en çok 64 slot olabilir.")
    return {"id": id_temizle(s.get("id") or s.get("ad") or "sablon"), "ad": str(s.get("ad") or s.get("id") or "Şablon")[:60],
            "aciklama": str(s.get("aciklama") or "")[:300], "surum": SABLON_SURUM, "gomulu": False,
            "slotlar": [_slot_temiz(x) for x in s["slotlar"] if isinstance(x, dict)]}


def _yol(id_, klasor):
    return sablon_klasoru(klasor) / f"{id_temizle(id_)}.json"


def listele(klasor=None):
    """[{'id','ad','aciklama','gomulu','slot_sayisi'}] — önce gömülüler, sonra kullanıcınınkiler (ada göre)."""
    out = [{"id": i, "ad": s["ad"], "aciklama": s["aciklama"], "gomulu": True, "slot_sayisi": len(s["slotlar"])} for i, s in HAZIR.items()]
    k = sablon_klasoru(klasor)
    kul = []
    if k.is_dir():
        for p in sorted(k.glob("*.json")):
            try:
                s = sablon_dogrula(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
            if p.stem in HAZIR:
                continue
            kul.append({"id": p.stem, "ad": s["ad"], "aciklama": s["aciklama"], "gomulu": False, "slot_sayisi": len(s["slotlar"])})
    return out + sorted(kul, key=lambda d: d["ad"].lower())


def yukle(id_, klasor=None):
    """Şablonu döner (gömülü ya da dosyadan). Yoksa KeyError."""
    if id_ in HAZIR:
        return copy.deepcopy(HAZIR[id_])
    p = _yol(id_, klasor)
    try:
        s = sablon_dogrula(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:
        raise KeyError(f"Şablon bulunamadı: {id_}") from e
    s["id"] = p.stem
    return s


def kaydet(sablon, klasor=None):
    """Kullanıcı şablonunu kaydeder (id yoksa addan türetilir). Gömülü kimliğe yazılmaz (ValueError). -> kaydedilen id."""
    s = sablon_dogrula(sablon)
    if s["id"] in HAZIR:
        raise ValueError("Hazır şablonun üzerine yazılamaz; önce çoğaltın.")
    p = _yol(s["id"], klasor)
    p.parent.mkdir(parents=True, exist_ok=True)
    g = p.with_suffix(".json.gecici")
    g.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(g, p)
    return s["id"]


def cogalt(id_, yeni_ad=None, klasor=None):
    """Şablonun kopyasını yeni kimlikle kaydeder. -> yeni id."""
    s = yukle(id_, klasor)
    ad = (yeni_ad or f"{s['ad']} kopya")[:60]
    mevcut = {d["id"] for d in listele(klasor)}
    taban = id_temizle(ad)
    yeni, n = taban, 2
    while yeni in mevcut or yeni in HAZIR:
        yeni, n = f"{taban}_{n}", n + 1
    s.update({"id": yeni, "ad": ad, "gomulu": False})
    return kaydet(s, klasor)


def sil(id_, klasor=None):
    """Kullanıcı şablonunu siler. Gömülü şablon silinemez (ValueError). -> True/False (dosya vardı mı)."""
    if id_ in HAZIR:
        raise ValueError("Hazır şablon silinemez.")
    p = _yol(id_, klasor)
    if p.is_file():
        p.unlink()
        return True
    return False


def sablondan_ogeler(sablon, metinler, bolum_sure=8.0, tuval=TUVAL, boyutlar=None, ilk_sn=0.3):
    """Şablon slotlarını yorum metinleriyle doldurur -> öge listesi (tuval pikseli).
    metinler: [str | {'metin','png','w','h'}]; boyutlar: [(w,h)] ya da None (varsayılan 820x110). Slot sayısından çok yorum
    varsa slotlar baştan kullanılır (zaman bolum_sure'ye yayılır). Zaman: gecikme = ilk_sn + bas*(bolum_sure-ilk_sn-1.2)."""
    s = sablon if isinstance(sablon, dict) else yukle(sablon)
    slotlar = s["slotlar"]
    n = len(metinler)
    yay = max(0.1, bolum_sure - ilk_sn - 1.2)
    out = []
    for i, m in enumerate(metinler):
        sl = slotlar[i % len(slotlar)]
        bas = sl["bas"] if i < len(slotlar) else i / max(1, n)
        d = m if isinstance(m, dict) else {"metin": str(m)}
        w, h = (boyutlar[i] if boyutlar and i < len(boyutlar) else (d.get("w", 820), d.get("h", 110)))
        out.append(normallestir({"id": d.get("id", f"y{i + 1}"), "metin": d.get("metin", ""), "png": d.get("png"), "w": w, "h": h,
                                 "x": sl["x"] * tuval[0], "y": sl["y"] * tuval[1], "olcek": sl.get("olcek", 1.0), "aci": sl.get("aci", 0.0),
                                 "z": sl.get("z", i), "gecikme": ilk_sn + bas * yay, "giris": copy.deepcopy(sl["giris"]),
                                 "cikis": copy.deepcopy(sl["cikis"]), "kalis": sl.get("kalis")}))
    return out
