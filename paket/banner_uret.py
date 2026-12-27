#!/usr/bin/env python3
"""README başlık görselleri: docs/ekran/banner-koyu.svg ve banner-acik.svg (hareketli, SVG içi CSS; JS/dış kaynak/yazı tipi dosyası yok).
Renkler arayuz/ortak/tema.py belirteçleriyle aynıdır. Çalıştırma: python3 paket/banner_uret.py"""
import math
import random
from pathlib import Path

from simge_uret import BALON, SICRAMA

CIKTI = Path(__file__).resolve().parents[1] / "docs" / "ekran"
W, H = 1280, 320
T = 11.0                                      # döngü süresi (sn)
RENK = {   # (koyu, aydınlık): tema.py ile aynı değerler
    "zemin": ("#0F0F12", "#ECECE8"), "yuzey": ("#1F1F25", "#F5F5F2"), "ayrac": ("#2B2B34", "#D3D3CC"),
    "metin1": ("#EDEDF2", "#1C1D21"), "metin2": ("#ABABB8", "#494B53"), "metin3": ("#9292A0", "#55575F"),
    "vurgu": ("#14B85F", "#0A7A3D"), "kanal": ("#14B85F", "#0A7A3D"),
}
NICK = [("#6F9BD0", "#3E6FA8"), ("#D58AA0", "#A04A66"), ("#62B3A0", "#2D7D6C"), ("#A9BB6A", "#687F22")]
YAZI = "-apple-system, 'Segoe UI Variable Display', 'Segoe UI', Inter, 'Noto Sans', 'DejaVu Sans', Helvetica, Arial, sans-serif"


def egri():
    """Sohbet hızı çizgisi: sakin taban, ani sıçrama, yavaş sönüş. -> (noktalar, tepe indeksi)"""
    r = random.Random(11); x0, x1, adim = 70, 1215, 8; xp = 905; taban = 262
    pts = []; gurultu = 0.0
    for x in range(x0, x1 + 1, adim):
        gurultu = 0.55 * gurultu + r.uniform(-5, 5)
        y = taban - 6 * math.sin(x / 61.0) - 4 * math.sin(x / 23.0) + gurultu
        d = x - xp
        if d >= -18:                                  # sıçrama: hızlı çıkış, yumuşak iniş
            if d < 22: y -= 190 * (max(0.0, (d + 18) / 40)) ** 1.5
            else: y -= 190 * math.exp(-(d - 22) / 70.0) * (0.9 + 0.1 * math.sin(d / 7.0))
        pts.append((x, round(y, 1)))
    tepe = min(range(len(pts)), key=lambda i: pts[i][1])
    return pts, tepe


def uzunluk(pts, bitis):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(bitis))


def uret(i):
    c = {k: v[i] for k, v in RENK.items()}
    pts, tepe = egri(); xp, yp = pts[tepe]
    f = uzunluk(pts, tepe) / uzunluk(pts, len(pts) - 1)           # tepe noktasına çizgi bu oranda ulaşınca nabız atar
    t0, cizim = 0.5, 5.4                                           # çizim başlangıcı / süresi (sn)
    tp = t0 + cizim * f                                            # nabız anı
    pct = lambda s: f"{100 * s / T:.2f}%"
    yol = "M" + " L".join(f"{x},{y}" for x, y in pts)
    alan = yol + f" L{pts[-1][0]},300 L{pts[0][0]},300 Z"
    kf = []
    kf.append(f"@keyframes ciz{{0%{{stroke-dashoffset:1;opacity:1}}{pct(t0)}{{stroke-dashoffset:1;opacity:1;animation-timing-function:linear}}{pct(t0 + cizim)}{{stroke-dashoffset:0;opacity:1}}"
              f"{pct(9.0)}{{stroke-dashoffset:0;opacity:1}}{pct(10.2)}{{stroke-dashoffset:0;opacity:0}}100%{{stroke-dashoffset:1;opacity:0}}}}")
    kf.append(f"@keyframes alan{{0%,{pct(tp)}{{opacity:0}}{pct(tp + 1.2)}{{opacity:1}}{pct(9.0)}{{opacity:1}}{pct(10.2)}{{opacity:0}}100%{{opacity:0}}}}")
    kf.append(f"@keyframes nokta{{0%,{pct(tp - 0.05)}{{opacity:0;transform:scale(.3)}}{pct(tp + 0.35)}{{opacity:1;transform:scale(1.25)}}{pct(tp + 0.9)}{{opacity:1;transform:scale(1)}}{pct(9.0)}{{opacity:1;transform:scale(1)}}{pct(10.2)}{{opacity:0}}100%{{opacity:0}}}}")
    for k, (gec, sure) in enumerate(((0.0, 2.2), (0.9, 2.2))):      # iki yumuşak halka
        a, b = tp + gec, tp + gec + sure
        kf.append(f"@keyframes halka{k}{{0%,{pct(a)}{{opacity:0;transform:scale(.25)}}{pct(a + 0.12)}{{opacity:.55}}{pct(b)}{{opacity:0;transform:scale(1)}}100%{{opacity:0;transform:scale(1)}}}}")
    kf.append(f"@keyframes isik{{0%,{pct(tp - 0.1)}{{opacity:0}}{pct(tp + 0.5)}{{opacity:1}}{pct(tp + 2.6)}{{opacity:.35}}{pct(9.0)}{{opacity:.35}}{pct(10.2)}{{opacity:0}}100%{{opacity:0}}}}")
    kf.append(f"@keyframes logo{{0%,{pct(tp - 0.05)}{{transform:scale(1)}}{pct(tp + 0.2)}{{transform:scale(1.12)}}{pct(tp + 1.1)}{{transform:scale(1)}}100%{{transform:scale(1)}}}}")
    balonlar = [("OHAAAA", 0, (1005, 206), 0.45), ("sjsjsjsj", 1, (1100, 160), 0.95), ("KEKW", 2, (1012, 116), 1.45), ("yok artık", 3, (1090, 76), 1.95)]   # metin, nick rengi, konum, gecikme
    bsvg = []
    for k, (metin, nr, (bx, by), gec) in enumerate(balonlar):
        a, sure = tp + 0.25 + gec, 3.0
        wb = 44 + 9.2 * len(metin)
        kf.append(f"@keyframes b{k}{{0%,{pct(a)}{{opacity:0;transform:translateY(14px)}}{pct(a + 0.5)}{{opacity:1;transform:translateY(0)}}{pct(a + sure - 0.9)}{{opacity:1}}{pct(a + sure)}{{opacity:0;transform:translateY(-44px)}}100%{{opacity:0;transform:translateY(-44px)}}}}")
        bsvg.append(f'<g class="b b{k}" transform="translate({bx:.0f} {by})"><g class="bi"><rect width="{wb:.0f}" height="30" rx="15" fill="{c["yuzey"]}" stroke="{c["ayrac"]}"/>'
                    f'<circle cx="16" cy="15" r="5" fill="{NICK[nr][i]}"/><text x="29" y="20" class="bt">{metin}</text></g></g>')
    anim = ".{n}{{animation:{k} {t}s infinite}}"
    css = "\n".join(kf) + f"""
.cizgi{{animation:ciz {T}s infinite}} .alan{{animation:alan {T}s infinite}} .nokta{{animation:nokta {T}s infinite}} .halka{{transform-box:fill-box;transform-origin:center}}
.h0{{animation:halka0 {T}s infinite}} .h1{{animation:halka1 {T}s infinite}} .isik{{animation:isik {T}s infinite}} .logo{{animation:logo {T}s infinite}}
.nokta,.logo{{transform-box:fill-box;transform-origin:center}} .bi{{}} .b{{}} """ + "".join(f".bi{{}}.b{k} .bi{{animation:b{k} {T}s infinite}}" for k in range(len(balonlar))) + f"""
.bt{{font:600 14px {YAZI};fill:{c["metin1"]}}}
@media (prefers-reduced-motion:reduce){{.cizgi,.alan,.nokta,.h0,.h1,.isik,.logo,.bi{{animation:none!important}} .h0,.h1{{opacity:0}} .bi{{opacity:0}} .b0 .bi,.b2 .bi{{opacity:1!important}}}}"""
    grid = "".join(f'<line x1="0" x2="{W}" y1="{y}" y2="{y}" stroke="{c["ayrac"]}" stroke-opacity=".35"/>' for y in (60, 120, 180, 240, 300))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">
<title id="t">Olay Anı</title><desc id="d">Kick chat'i patladığı an, Short'un hazır.</desc>
<defs>
<linearGradient id="zem" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c["zemin"]}"/><stop offset="1" stop-color="{c["yuzey"] if i == 0 else c["zemin"]}"/></linearGradient>
<linearGradient id="cs" gradientUnits="userSpaceOnUse" x1="{pts[0][0]}" x2="{pts[-1][0]}" y1="0" y2="0"><stop offset="0" stop-color="{c["vurgu"]}" stop-opacity=".12"/><stop offset=".45" stop-color="{c["vurgu"]}" stop-opacity=".55"/><stop offset=".78" stop-color="{c["vurgu"]}"/><stop offset="1" stop-color="{c["vurgu"]}"/></linearGradient>
<linearGradient id="al" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c["vurgu"]}" stop-opacity="{.20 if i == 0 else .16}"/><stop offset="1" stop-color="{c["vurgu"]}" stop-opacity="0"/></linearGradient>
<linearGradient id="soldan" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".05" stop-color="#fff"/><stop offset=".95" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<mask id="kenar"><rect width="{W}" height="{H}" fill="url(#soldan)"/></mask>
<radialGradient id="par"><stop offset="0" stop-color="{c["vurgu"]}" stop-opacity=".55"/><stop offset="1" stop-color="{c["vurgu"]}" stop-opacity="0"/></radialGradient>
<style>
{css}
</style>
</defs>
<rect width="{W}" height="{H}" rx="20" fill="url(#zem)"/>
<g mask="url(#kenar)">
{grid}
<line x1="560" x2="1215" y1="204" y2="204" stroke="{c["metin3"]}" stroke-opacity=".5" stroke-dasharray="3 7" stroke-linecap="round"/>
<text x="572" y="196" style="font:500 12px {YAZI};letter-spacing:.4px;fill:{c["metin3"]}">normalin 3 katı</text>
<path class="alan" d="{alan}" fill="url(#al)"/>
<path class="cizgi" d="{yol}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="0" fill="none" stroke="url(#cs)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
<circle class="isik" cx="{xp}" cy="{yp}" r="64" fill="url(#par)"/>
<circle class="halka h0" cx="{xp}" cy="{yp}" r="64" fill="none" stroke="{c["vurgu"]}" stroke-width="1.5" opacity="0"/>
<circle class="halka h1" cx="{xp}" cy="{yp}" r="64" fill="none" stroke="{c["vurgu"]}" stroke-width="1.5" opacity="0"/>
<circle class="nokta" cx="{xp}" cy="{yp}" r="6" fill="{c["vurgu"]}" stroke="{c["zemin"]}" stroke-width="3"/>
{"".join(bsvg)}
</g>
<g transform="translate(74 116) scale(.155) translate(-84 -88)"><g class="logo"><path d="{BALON}" fill="{c["kanal"]}"/><path d="{SICRAMA}" fill="none" stroke="{c["zemin"]}" stroke-width="38" stroke-linecap="round" stroke-linejoin="round"/></g></g>
<text x="82" y="98" style="font:600 13px {YAZI};letter-spacing:2.6px;fill:{c["metin3"]}">KICK CHAT · OTOMATİK KESİT</text>
<text x="142" y="172" style="font:650 68px {YAZI};letter-spacing:-1.5px;fill:{c["metin1"]}">Olay Anı</text>
<text x="82" y="222" style="font:400 25px {YAZI};fill:{c["metin2"]}">Kick chat'i patladığı an, Short'un hazır.</text>
</svg>
"""


if __name__ == "__main__":
    CIKTI.mkdir(parents=True, exist_ok=True)
    for i, ad in enumerate(("koyu", "acik")):
        (CIKTI / f"banner-{ad}.svg").write_text(uret(i), encoding="utf-8")
        print(ad, (CIKTI / f"banner-{ad}.svg").stat().st_size, "bayt")
