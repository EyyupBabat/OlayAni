#!/usr/bin/env python3
"""Uygulama simgesi: paket/simge/*.svg + *.png + paket/windows/olay-ani.ico. Tek yerden üretilir (rsvg-convert + Pillow).
Fikir: chat balonu + içinde tek sıçrama. Balonun içi, chat hızının bir anda fırladığı 'olay anı'dır; tek renk (vurgu yeşili) koyu zeminde.
Küçük boylarda (≤32 px) çizgi kalınlaşır, kenar boşluğu azalır; silüet 16 px'te de okunur. Çalıştırma: python3 paket/simge_uret.py"""
import subprocess
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SIMGE = KOK / "paket" / "simge"
VURGU, ZEMIN, KENAR = "#14B85F", "#0F0F12", "#2A2A32"
BALON = "M168 96 H344 A76 76 0 0 1 420 172 V276 A76 76 0 0 1 344 352 H252 L176 420 A10 10 0 0 1 159 412 V352 A76 76 0 0 1 92 276 V172 A76 76 0 0 1 168 96 Z"
SICRAMA = "M146 278 H206 L256 158 L306 278 H366"


def svg(kucuk=False):
    olcek = 1.2 if kucuk else 1.0
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
<title>Olay Anı{' (küçük)' if kucuk else ''}</title>
<rect x="4" y="4" width="504" height="504" rx="{100 if kucuk else 116}" fill="{ZEMIN}" stroke="{KENAR}" stroke-width="8"/>
<g transform="translate(256 256) scale({olcek}) translate(-256 -258)">
<path d="{BALON}" fill="{VURGU}"/>
<path d="{SICRAMA}" fill="none" stroke="{ZEMIN}" stroke-width="{46 if kucuk else 34}" stroke-linecap="round" stroke-linejoin="round"/>
</g>
</svg>
"""


if __name__ == "__main__":
    (SIMGE / "olay-ani.svg").write_text(svg(), encoding="utf-8")
    (SIMGE / "olay-ani-kucuk.svg").write_text(svg(True), encoding="utf-8")
    for b in (16, 24, 32, 48, 64, 128, 256, 512):
        kaynak = SIMGE / ("olay-ani-kucuk.svg" if b <= 32 else "olay-ani.svg")
        subprocess.run(["rsvg-convert", "-w", str(b), "-h", str(b), str(kaynak), "-o", str(SIMGE / f"olay-ani-{b}.png")], check=True)
    from PIL import Image
    boy = [16, 24, 32, 48, 64, 128, 256]
    res = [Image.open(SIMGE / f"olay-ani-{b}.png").convert("RGBA") for b in boy]
    res[-1].save(KOK / "paket" / "windows" / "olay-ani.ico", sizes=[(b, b) for b in boy], append_images=res[:-1])
    print("simge tamam")
