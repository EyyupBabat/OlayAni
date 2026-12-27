"""Kurulum sihirbazı görsellerini üretir (Inno Setup: WizardImageFile / WizardSmallImageFile, koyu + aydınlık, her DPI boyutu).

Kullanım:  .venv/bin/python paket/windows/gorsel_uret.py      (çıktı: paket/windows/gorsel/*.png — depoya konur, CI'da yeniden üretmek gerekmez)
Renkler arayuz/ortak/tema.py belirteçleriyle aynı; dil docs/ekran/banner-koyu.svg ile aynı (kırmızı nokta + "Olay Anı" + chat hızı sıçraması).
Boyutlar: Inno Setup 6.6+ belgesindeki 100%..250% DPI görsel alanları (büyük 202x386 .. 551x1055, küçük 58 .. 159).
"""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

CIKTI = Path(__file__).resolve().parent / "gorsel"
BUYUK = [(202, 386), (269, 515), (336, 643), (403, 772), (430, 824), (498, 953), (551, 1055)]
KUCUK = [58, 77, 97, 116, 124, 143, 159]
S = 6   # ana görsel 202x386 birimin 6 katı; sonra her boyuta küçültülür

TEMA = {   # arayuz/ortak/tema.py: (koyu, aydınlık)
    "koyu": dict(z1="#0F0F12", z2="#16161A", ayrac="#2B2B34", metin="#EDEDF2", metin2="#ABABB8", metin3="#9292A0",
                 vurgu="#14B85F", kart="#1F1F25", kanal="#14B85F"),
    "acik": dict(z1="#F5F5F2", z2="#ECECE8", ayrac="#D3D3CC", metin="#1C1D21", metin2="#494B53", metin3="#55575F",
                 vurgu="#0A7A3D", kart="#FAFAF8", kanal="#0A7A3D"),
}
FONTLAR = ["/usr/share/fonts/noto/NotoSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"]
FONTLAR_N = ["/usr/share/fonts/noto/NotoSans-Regular.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf"]
FONTLAR_S = ["/usr/share/fonts/noto/NotoSans-SemiBold.ttf"] + FONTLAR


def font(liste, boyut):
    for y in liste:
        if Path(y).exists():
            return ImageFont.truetype(y, int(boyut * S))
    raise SystemExit("Noto Sans / DejaVu Sans yazı tipi bulunamadı")


def rgb(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def karis(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(4))


def yazi(d, xy, metin, f, renk, aralik=0.0):
    x, y = xy[0] * S, xy[1] * S
    for ch in metin:
        d.text((x, y), ch, font=f, fill=renk)
        x += f.getlength(ch) + aralik * S


def gradyan(w, h, ust, alt):
    im = Image.new("RGBA", (w, h))
    px = ImageDraw.Draw(im)
    for y in range(h):
        px.line([(0, y), (w, y)], fill=karis(ust, alt, y / max(h - 1, 1)))
    return im


def katman(kat, fn):
    """şeffaf katmana çiz (alfa karışsın diye), döndür"""
    k = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    fn(ImageDraw.Draw(k))
    return k


def nokta(kat, cx, cy, r, renk, halka=0.0, hale=None):
    """parlayan nokta: yumuşak hale + (isteğe bağlı) ince halka + dolu çekirdek"""
    if hale:
        for i in range(24, 0, -1):
            a = int(hale * (1 - i / 24) ** 2 * 0.5)
            rr = r * (1 + i * 0.28)
            kat.alpha_composite(katman(kat, lambda d: d.ellipse([(cx - rr) * S, (cy - rr) * S, (cx + rr) * S, (cy + rr) * S], fill=renk[:3] + (max(1, a // 6),))))
    if halka:
        rr = r * halka
        kat.alpha_composite(katman(kat, lambda d: d.ellipse([(cx - rr) * S, (cy - rr) * S, (cx + rr) * S, (cy + rr) * S], outline=renk[:3] + (150,), width=int(1.2 * S))))
    d = ImageDraw.Draw(kat)
    d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=renk)


def dizi(w, taban_y, tepe_x, tepe_y, x0=-6):
    """chat hızı eğrisi: sakin gürültü, sonra tepe_x'te sıçrama (rastgele ama sabit tohumlu)"""
    rnd = random.Random(7)
    pts = []
    x = x0
    while x <= w + 6:
        y = taban_y + rnd.uniform(-5, 5) + 3 * math.sin(x / 9)
        g = math.exp(-((x - tepe_x) / 15.0) ** 2)        # sıçrama tepesi
        g2 = 0.28 * math.exp(-((x - tepe_x - 27) / 14.0) ** 2)  # inerken ikinci küçük dalga
        y = y - (taban_y - tepe_y) * (g + g2) + (rnd.uniform(-2, 2) * g)
        pts.append((x, y))
        x += 4
    return pts


def egri(kat, pts, renk, kalin, alan_alt=None, solma=True):
    if alan_alt:
        kat.alpha_composite(katman(kat, lambda ad: ad.polygon([(x * S, y * S) for x, y in pts] + [(pts[-1][0] * S, alan_alt * S), (pts[0][0] * S, alan_alt * S)], fill=renk[:3] + (46,))))
    cizgi = Image.new("RGBA", kat.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(cizgi)
    n = len(pts)
    for i in range(n - 1):
        t = i / (n - 1)
        a = int(255 * (min(1, 0.12 + t * 1.5) if solma else 1))
        d.line([(pts[i][0] * S, pts[i][1] * S), (pts[i + 1][0] * S, pts[i + 1][1] * S)], fill=renk[:3] + (a,), width=int(kalin * S), joint="curve")
        r = kalin * S / 2
        d.ellipse([pts[i + 1][0] * S - r, pts[i + 1][1] * S - r, pts[i + 1][0] * S + r, pts[i + 1][1] * S + r], fill=renk[:3] + (a,))
    kat.alpha_composite(cizgi)


def balon(kat, x, y, metin, c, f, nokta_renk):
    d = ImageDraw.Draw(kat)
    w = f.getlength(metin) / S + 28
    d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + 19) * S], radius=9.5 * S, fill=rgb(c["kart"]), outline=rgb(c["ayrac"]), width=int(0.8 * S))
    d.ellipse([(x + 8) * S, (y + 9.5 - 3) * S, (x + 14) * S, (y + 9.5 + 3) * S], fill=nokta_renk)
    d.text(((x + 19) * S, (y + 9.6) * S), metin, font=f, fill=rgb(c["metin"]), anchor="lm")


def logo(kat, x, y, g, renk, oyuk):
    """Balon + sıçrama silüeti (paket/simge_uret.py çizimi), g birim genişlikte."""
    k = g * S / 328
    n = lambda a, b: ((a - 92) * k + x * S, (b - 96) * k + y * S)
    d = ImageDraw.Draw(kat)
    d.rounded_rectangle([n(92, 96), n(420, 352)], radius=76 * k, fill=renk)
    d.polygon([n(159, 300), n(159, 420), n(176, 420), n(256, 346)], fill=renk)
    pts = [n(150, 278), n(206, 278), n(256, 160), n(306, 278), n(362, 278)]
    d.line(pts, fill=oyuk, width=max(1, int(40 * k)), joint="curve")
    for a, b in pts:
        d.ellipse([a - 20 * k, b - 20 * k, a + 20 * k, b + 20 * k], fill=oyuk)


def buyuk_ana(mod):
    c = TEMA[mod]
    W, H = 202, 386
    im = gradyan(W * S, H * S, rgb(c["z1"]), rgb(c["z2"]))
    d = ImageDraw.Draw(im)
    im.alpha_composite(katman(im, lambda k: [k.line([(0, gy * S), (W * S, gy * S)], fill=rgb(c["ayrac"], 110), width=S // 2) for gy in range(60, H, 56)]))
    d = ImageDraw.Draw(im)
    # üst: logo
    logo(im, 20, 38, 24, rgb(c["kanal"]), rgb(c["z1"]))
    yazi(d, (51, 33), "Olay Anı", font(FONTLAR, 25), rgb(c["metin"]), aralik=-0.6)
    yazi(d, (20, 80), "KICK CHAT · OTOMATİK KESİT", font(FONTLAR_S, 6.6), rgb(c["metin3"]), aralik=1.1)
    # orta: balonlar
    f = font(FONTLAR_S, 8.4)
    balon(im, 74, 168, "OHAAAA", c, f, rgb("#6F9BD0" if mod == "koyu" else "#3E6FA8"))
    balon(im, 30, 196, "KEKW", c, f, rgb("#62B3A0" if mod == "koyu" else "#2D7D6C"))
    # alt: chat hızı sıçraması
    tepe_x, taban, tepe_y = 150, 318, 226
    pts = dizi(W, taban, tepe_x, tepe_y)
    im.alpha_composite(katman(im, lambda k: k.line([(20 * S, 270 * S), (W * S, 270 * S)], fill=rgb(c["metin3"], 120), width=int(0.9 * S))))  # normalin 3 katı çizgisi
    d = ImageDraw.Draw(im)
    yazi(d, (20, 256), "normalin 3 katı", font(FONTLAR_N, 6.8), rgb(c["metin3"]), aralik=0.2)
    egri(im, pts, rgb(c["vurgu"]), 2.0, alan_alt=346)
    ty = min(pts, key=lambda p: p[1])
    nokta(im, ty[0], ty[1], 3.6, rgb(c["vurgu"]), halka=2.4, hale=190)
    d = ImageDraw.Draw(im)
    d.ellipse([(ty[0] - 3.6) * S, (ty[1] - 3.6) * S, (ty[0] + 3.6) * S, (ty[1] + 3.6) * S], fill=rgb(c["vurgu"]), outline=rgb(c["z1"]), width=int(1.2 * S))
    # alt söz
    yazi(d, (20, 352), "Chat patladığı an,", font(FONTLAR_N, 9.2), rgb(c["metin2"]))
    yazi(d, (20, 365), "Short'un hazır.", font(FONTLAR_N, 9.2), rgb(c["metin2"]))
    return im


def kucuk_ana(mod):
    """58x58 alan: şeffaf zemin; logo silüeti"""
    c = TEMA[mod]
    N = 58
    im = Image.new("RGBA", (N * S, N * S), (0, 0, 0, 0))
    logo(im, 4, 7, 50, rgb(c["kanal"]), rgb(c["z1"]))
    return im


def kaydet(ana, ad, boyutlar):
    for bw, bh in boyutlar:
        ana.resize((bw, bh), Image.LANCZOS).save(CIKTI / f"{ad}_{bw}.png", optimize=True)


def main():
    CIKTI.mkdir(exist_ok=True)
    for mod in ("koyu", "acik"):
        kaydet(buyuk_ana(mod), f"buyuk_{mod}", BUYUK)
        kaydet(kucuk_ana(mod), f"kucuk_{mod}", [(n, n) for n in KUCUK])
    print("üretildi:", len(list(CIKTI.glob("*.png"))), "dosya ->", CIKTI)


if __name__ == "__main__":
    main()
