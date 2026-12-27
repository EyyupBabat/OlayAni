#!/usr/bin/env python3
"""README için tema geçiş GIF'i: docs/ekran/tema-gecis.gif (gerçek Ana Ekran, sahte veri; koyu->açık, bekleme, açık->koyu).

Çalıştırma:  .venv/bin/python paket/tema_gif_uret.py
Güvenlik: gerçek config/data/output kullanılmaz; geçici kök ~/.cache altında açılır ve silinir. Ağ yok. Tek Qt süreci."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ekran_goruntusu_uret as E

HEDEF = E.KOK / "docs" / "ekran" / "tema-gecis.gif"
FPS = 25; ADIM_MS = 1000 // FPS
BEKLE_BASTA, BEKLE_ORTA, BEKLE_SON = 14, 20, 14        # kare sayısı (0,55 / 0,8 / 0,55 sn)


def alt():
    app, tema = E.ortam_kur(True)
    from arayuz.depo import Depo
    from arayuz.pencere import AnaPencere
    from arayuz.ortak import tema_gecis as G
    d = Depo(taklit=True); p = AnaPencere(d); p.resize(E.GENIS, E.YUK); p.resize(1280, 800); p.show(); E.bekle(app, 3)
    p._baglanti_oku = lambda: None; p._bag = {"saglayici": "posta", "sabit_mi": True}; E.bekle(app, 3)
    G.azaltilmis_hareket = lambda: False
    kare = Path(os.environ["OEU_HAM"]); kare.mkdir(parents=True, exist_ok=True)
    sira = [0]

    def kaydet():
        p.grab().save(str(kare / f"k{sira[0]:04d}.png")); sira[0] += 1

    def gecis(hedef):
        tema.mod_ata(hedef, kaydet=False)                 # efekti başlatır
        an = G._yon.an
        if an is None: kaydet(); return
        an.pause(); t = 0
        while G.aktif():
            an.setCurrentTime(t); app.processEvents()
            if not G.aktif(): break
            kaydet(); t += ADIM_MS
        E.bekle(app, 0.3)

    E.tema_ata(app, tema, "koyu")
    for _ in range(BEKLE_BASTA): kaydet()
    gecis("acik")
    for _ in range(BEKLE_ORTA): kaydet()
    gecis("koyu")
    for _ in range(BEKLE_SON): kaydet()
    d.durdur_yoklama(); os._exit(0)


def main():
    if "--alt" in sys.argv:
        alt(); return
    g = Path(tempfile.mkdtemp(prefix="olayani_tema_gif_", dir=os.path.expanduser("~/.cache")))
    try:
        (g / "cfg").mkdir(); shutil.copy2(E.KOK / "paket" / "config.varsayilan.yaml", g / "config.yaml")
        env = dict(os.environ, OEU_GECICI=str(g), OEU_HAM=str(g / "ham"))
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--alt"], env=env, cwd=str(E.KOK), timeout=600)
        assert r.returncode == 0 or (g / "ham").exists(), "kareler alınamadı"
        ham = g / "ham"; HEDEF.parent.mkdir(parents=True, exist_ok=True)
        pal = g / "pal.png"; girdi = ["-framerate", str(FPS), "-i", str(ham / "k%04d.png")]
        vf = "scale=960:-1:flags=lanczos"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *girdi, "-vf", f"{vf},palettegen=max_colors=128:stats_mode=diff", str(pal)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *girdi, "-i", str(pal), "-lavfi",
                        f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", str(HEDEF)], check=True)
        print(HEDEF, HEDEF.stat().st_size // 1024, "KB,", len(list(ham.glob("k*.png"))), "kare")
    finally:
        shutil.rmtree(g, ignore_errors=True)


if __name__ == "__main__":
    main()
