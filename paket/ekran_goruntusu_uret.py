#!/usr/bin/env python3
"""README görsellerini üretir: docs/ekran/ (banner SVG'leri ayrı ve elle yazılır; burada PNG ekran görüntüleri + tanitim.gif).

Çalıştırma:  .venv/bin/python paket/ekran_goruntusu_uret.py [--sadece ana,olay,edit,studyo,youtube,rehber,gif]

Güvenlik: gerçek config.yaml / data / output OKUNMAZ. Geçici kök ~/.cache altında açılır (OLAYANI_KOK), iş bitince silinir.
Ağ yok, 8787 / Kick / data/durum kullanılmaz. Qt süreçleri sırayla (aynı anda en çok 1) çalıştırılır.
Görüntülerdeki adlar (Nova, Atlas...) yalnız bu betikte, geçici sahte veride verilir; programın kodu değişmez."""
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
CIKTI = KOK / "docs" / "ekran"
GUN = "2026-11-23"
GENIS, YUK = 1440, 900
ISIMLER = {"yayinci_a": "nova", "yayinci_c": "atlas", "yayinci_b": "kuzey", "yayinci_f": "derya", "yayinci_e": "mavi", "yayinci_d": "poyraz"}
TAKLIT_ISIM = {"testyayinci": "nova", "ornekyayinci": "atlas", "ucuncuyayinci": "kuzey", "deneyayinci": "derya",
               "Test Yayıncı": "Nova", "Örnek Yayıncı": "Atlas", "Üçüncü Yayıncı": "Kuzey", "Dene Yayıncı": "Derya"}


# ------------------------------------------------------------------ ortak: Qt ortamı
def ortam_kur(taklit):
    """Alt süreçte çağrılır. Geçici kök + izole ayarlar; QApplication + tema döner."""
    g = Path(os.environ["OEU_GECICI"])
    os.environ.update(QT_QPA_PLATFORM="offscreen", OLAYANI_KOK=str(g), XDG_CONFIG_HOME=str(g / "cfg"), OLAYANI_BEKCI="0",
                      OLAYANI_ONIZLEME="0", OLAYANI_GERCEK_ACILIS="0")
    os.environ["OLAYANI_TAKLIT"] = "1" if taklit else "0"
    sys.path.insert(0, str(KOK)); sys.path.insert(0, str(KOK / "tests" / "arayuz"))
    if True:                                           # taklit veri sağlayıcısında genel adlar: kaynak metni bellekte değiştirilip yüklenir (dosya değişmez)
        import importlib.abc, importlib.util
        kaynak = (KOK / "arayuz" / "taklit.py").read_text(encoding="utf-8")
        for a, b in TAKLIT_ISIM.items():
            kaynak = kaynak.replace(a, b)
        class _Y(importlib.abc.MetaPathFinder, importlib.abc.Loader):
            def find_spec(self, ad, yol, hedef=None):
                return importlib.util.spec_from_loader(ad, self) if ad == "arayuz.taklit" else None
            def create_module(self, spec): return None
            def exec_module(self, m): exec(compile(kaynak, "taklit_gorsel", "exec"), m.__dict__)
        sys.meta_path.insert(0, _Y())
    from PySide6.QtWidgets import QApplication
    app = QApplication([]); app.setStyle("Fusion")
    from arayuz.ortak import tema
    tema.baslat(app, izle=False)
    return app, tema


def bekle(app, sn):
    import time
    t = time.time()
    while time.time() - t < sn:
        app.processEvents(); time.sleep(0.01)


def tema_ata(app, tema, mod, sn=0.8):
    tema.mod_ata(mod, kaydet=False, yumusak=False); bekle(app, sn)


def yaz(widget, ad, video=()):
    """Pencere görüntüsünü ham PNG olarak geçici klasöre yazar (ölçekleme/optimizasyon üst süreçte).
    video: [(video_widget, kare_png)] — offscreen'de GPU video yüzeyi siyah çıktığı için, o alana aynı videonun gerçek karesi (kesit.mp4'ten) çizilir."""
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtGui import QImage, QPainter
    CIKTI_HAM = Path(os.environ["OEU_HAM"]); CIKTI_HAM.mkdir(parents=True, exist_ok=True)
    img = widget.grab().toImage()
    if video:
        dpr = img.devicePixelRatio() or 1.0; q = QPainter(img)
        for w, kare in video:
            o = w.mapTo(widget, QPoint(0, 0)); r = QRect(o, w.size()); k = QImage(str(kare))
            q.fillRect(r, Qt.black); hedef = k.size().scaled(r.size(), Qt.KeepAspectRatio)
            q.drawImage(QRect(r.x() + (r.width() - hedef.width()) // 2, r.y() + (r.height() - hedef.height()) // 2, hedef.width(), hedef.height()), k)
        q.end()
    assert img.save(str(CIKTI_HAM / f"{ad}.png")), ad
    print("ham", ad, img.width(), img.height(), flush=True)


# ------------------------------------------------------------------ sahte video karesi (oyun sahnesi + yayıncı kamerası)
def _kare(i, n, W=1280, H=720):
    from PIL import Image, ImageDraw
    t = i / n; an = 0.5                                     # an: olay 'patlama' anı (kesit ortası)
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
    for y in range(H):                                       # gün batımı gökyüzü
        k = y / H; d.line([(0, y), (W, y)], fill=(int(30 + 190 * k ** 1.6), int(24 + 80 * k), int(70 + 60 * (1 - k)) ))
    gx = 880 - 120 * t; d.ellipse([gx - 90, 250, gx + 90, 430], fill=(255, 196, 120))   # güneş
    for kat, (renk, taban, gen) in enumerate(((( 60, 46, 98), 470, 110), ((40, 32, 78), 520, 70), ((26, 22, 58), 570, 40))):
        pts = [(0, H)] + [(x, taban - gen * (0.5 + 0.5 * math.sin(x / (170 - 30 * kat) + kat * 2 + t * (1 + kat)))) for x in range(0, W + 20, 20)] + [(W, H)]
        d.polygon(pts, fill=renk)
    d.polygon([(0, 620), (W, 620), (W, H), (0, H)], fill=(22, 20, 36))                 # yol
    for k in range(8):                                       # şerit çizgileri: perspektif, akıyor
        z = ((k / 8 + t * 2) % 1.0); y = 620 + 100 * z ** 1.5; w = 6 + 40 * z ** 1.5; x = W / 2 + (z * 40) - 20
        d.polygon([(x - w, y), (x + w, y), (x + w * 1.2, y + 14 + 24 * z), (x - w * 1.2, y + 14 + 24 * z)], fill=(232, 196, 104))
    cx = 640 + 40 * math.sin(t * 6); cy = 560                                           # araç
    d.rounded_rectangle([cx - 90, cy - 30, cx + 90, cy + 40], 18, fill=(214, 60, 79)); d.rounded_rectangle([cx - 56, cy - 62, cx + 56, cy - 14], 16, fill=(150, 36, 58))
    d.rectangle([cx - 46, cy - 54, cx + 46, cy - 20], fill=(130, 170, 210)); d.ellipse([cx - 76, cy + 18, cx - 36, cy + 58], fill=(20, 20, 28)); d.ellipse([cx + 36, cy + 18, cx + 76, cy + 58], fill=(20, 20, 28))
    d.ellipse([cx - 84, cy - 4, cx - 66, cy + 10], fill=(255, 240, 190)); d.ellipse([cx + 66, cy - 4, cx + 84, cy + 10], fill=(255, 240, 190))
    f = (t - an) / 0.18                                       # patlama: kısa parlama + kıvılcımlar
    if 0 <= f < 1.4:
        r = 40 + 380 * min(f, 1) ** 0.6; a = max(0.0, 1 - f / 1.4)
        ov = Image.new("RGB", (W, H), (255, 190, 90)); mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).ellipse([860 - r, 330 - r * 0.7, 860 + r, 330 + r * 0.7], fill=int(230 * a))
        im.paste(ov, (0, 0), mask); d = ImageDraw.Draw(im)
        rnd = random.Random(5)
        for _ in range(40):
            ang = rnd.random() * 6.28; rr = r * (0.5 + rnd.random()); d.ellipse([860 + rr * math.cos(ang) - 5, 330 + rr * 0.7 * math.sin(ang) - 5, 860 + rr * math.cos(ang) + 5, 330 + rr * 0.7 * math.sin(ang) + 5], fill=(255, 238, 180))
    d.rounded_rectangle([330, 30, 630, 58], 10, fill=(0, 0, 0)); d.rounded_rectangle([334, 34, 334 + int(292 * (0.9 if t < an else 0.55)), 54], 8, fill=(112, 214, 140))   # HUD can
    d.ellipse([1110, 30, 1246, 166], fill=(14, 14, 24), outline=(240, 240, 240), width=3); d.polygon([(1178, 60), (1166, 112), (1190, 112)], fill=(232, 196, 104))   # mini harita
    # yayıncı kamerası (sol alt): sade çizgisel yüz
    bx, by, bw, bh = 34, 30, 270, 210
    d.rounded_rectangle([bx, by, bx + bw, by + bh], 16, fill=(58, 52, 92), outline=(255, 255, 255), width=3)
    hx, hy = bx + bw // 2, by + 112; sar = 6 if abs(t - an) < 0.12 else 0
    d.ellipse([hx - 52 + sar, hy - 56, hx + 52 + sar, hy + 52], fill=(236, 190, 156)); d.pieslice([hx - 56 + sar, hy - 66, hx + 56 + sar, hy + 20], 180, 360, fill=(46, 34, 30))
    open_ = abs(t - an) < 0.22 or t > an; ey = hy - 8 - (6 if open_ else 0)
    for ex in (-20, 20):
        d.ellipse([hx + ex - (8 if open_ else 6) + sar, ey - (9 if open_ else 6), hx + ex + (8 if open_ else 6) + sar, ey + (9 if open_ else 6)], fill=(255, 255, 255)); d.ellipse([hx + ex - 3 + sar, ey - 3, hx + ex + 3 + sar, ey + 3], fill=(30, 30, 40))
    d.ellipse([hx - 14 + sar, hy + 22, hx + 14 + sar, hy + (44 if open_ else 30)], fill=(120, 40, 50))
    d.arc([hx - 66 + sar, hy - 70, hx + 66 + sar, hy + 40], 195, 345, fill=(30, 30, 38), width=7); d.rounded_rectangle([hx - 70 + sar, hy - 12, hx - 56 + sar, hy + 22], 6, fill=(30, 30, 38)); d.rounded_rectangle([hx + 56 + sar, hy - 12, hx + 70 + sar, hy + 22], 6, fill=(30, 30, 38))   # kulaklık
    return im


def video_uret(yol, sn=12, fps=12, genis=1280, yuk=720):
    n = sn * fps
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-",
           "-f", "lavfi", "-i", f"aevalsrc=0.10*sin(2*PI*170*t)*(0.6+0.4*sin(2*PI*2.3*t))+0.7*exp(-pow(t-{sn/2+0.4}\\,2)*2.5)*sin(2*PI*410*t)*sin(2*PI*9*t):s=44100:d={sn}",
           "-vf", f"scale={genis}:{yuk}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", str(yol)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    import io
    for i in range(n):
        b = io.BytesIO(); _kare(i, n).save(b, "PNG"); p.stdin.write(b.getvalue())
    p.stdin.close(); assert p.wait() == 0
    return yol


# ------------------------------------------------------------------ sahte kök (gerçek servis, sahte veri)
YORUMLAR = [("kerem_34", "#4DA3FF", "OHAAAAA"), ("ayse.k", "#FF6B6B", "SJSJSJSJ"), ("mehmet61", "#53FC18", "bu ne abi 😂"), ("zeynep_tr", "#C77DFF", "yok artık"),
            ("tuna_k", "#FFD166", "KEKW KEKW"), ("deniz90", "#2EC4B6", "geri sar geri sar"), ("bi_izleyici", "#FF9F43", "inanamıyorum"), ("ahmet.s", "#4DA3FF", "efsane")]


def yorum_png(yol, nick, renk, metin):
    from PIL import Image, ImageDraw, ImageFont
    f1 = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 34) if Path("/usr/share/fonts/noto/NotoSans-Bold.ttf").exists() else ImageFont.load_default(34)
    f2 = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Regular.ttf", 34) if Path("/usr/share/fonts/noto/NotoSans-Regular.ttf").exists() else ImageFont.load_default(34)
    metin = "".join(c for c in metin if ord(c) < 0x2000)
    w1 = int(f1.getlength(nick + ": ")); w2 = int(f2.getlength(metin)); im = Image.new("RGBA", (w1 + w2 + 48, 64), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, im.width - 1, 63], 16, fill=(18, 20, 24, 215)); d.text((24, 10), nick + ": ", font=f1, fill=renk); d.text((24 + w1, 10), metin, font=f2, fill=(240, 240, 240)); im.save(yol)


def sahte_kok_kur(g):
    """g altında: config.yaml + sahte chat + 1 zengin olay (video, kapak, yorumlar, neden_olay) + sahte yayın bilgisi. Dönüş: olay klasörü."""
    sys.path.insert(0, str(KOK / "tests" / "arayuz"))
    from sahte_chat import sahte_chat_uret, sahte_etiket_ve_yayin
    from sahte_cikti import sahte_cikti_uret
    metin = (KOK / "paket" / "config.varsayilan.yaml").read_text(encoding="utf-8")
    assert "yayincilar: []" in metin
    (g / "config.yaml").write_text(metin.replace("yayincilar: []\n", "yayincilar:\n" + "".join(f"  - {a}\n" for a in ISIMLER.values()), 1), encoding="utf-8")
    sahte_chat_uret(g); sahte_etiket_ve_yayin(g)
    for eski, yeni in ISIMLER.items():                      # genel adlar: klasör + içerik
        if (g / "data/chat_logs" / eski).exists():
            (g / "data/chat_logs" / eski).rename(g / "data/chat_logs" / yeni)
    for yol in list((g / "data").rglob("*.json*")):
        s = yol.read_text(encoding="utf-8")
        for eski, yeni in ISIMLER.items(): s = s.replace(eski, yeni)
        s = s.replace("[emote:37226:KEKW]", "KEKW"); yol.write_text(s, encoding="utf-8")
    gun = sahte_cikti_uret(g, yayinci="nova", adet=5)
    ana = sorted(p for p in gun.iterdir() if p.is_dir())[2]        # #003 (puan 5): vitrin olayı
    meta = json.loads((ana / "meta.json").read_text(encoding="utf-8"))
    meta.update(guc_puani=11.4, pencere_mesaj_sayisi=1840,
                en_cok_yazilanlar=[{"mesaj": m, "adet": a} for m, a in (("OHAAAAA", 214), ("sjsjsjsj", 167), ("KEKW", 121), ("yok artık", 88), ("geri sar", 54), ("😂😂😂", 49), ("bu ne abi", 31), ("efsane", 22))])
    (ana / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    video_uret(ana / "kesit_genis.mp4", 12); shutil.copy2(ana / "kesit_genis.mp4", ana / "kesit.mp4")
    from PIL import Image
    sp = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", "6.2", "-i", str(ana / "kesit.mp4"), "-frames:v", "1", str(ana / "kapak.png")]); assert sp.returncode == 0
    Image.open(ana / "kapak.png").convert("RGB").save(ana / "kapak.jpg"); (ana / "kapak.png").unlink()
    for i, (n_, r_, m_) in enumerate(YORUMLAR, 1): yorum_png(ana / "yorumlar" / f"{i:02d}.png", n_, r_, m_)
    (ana / "kesit_durumu.json").write_text(json.dumps({"pencere": {"genis": {"once_sn": 6.0}, "kesit": {"once_sn": 6.0}}}), encoding="utf-8")
    (ana / "neden_olay.json").write_text(json.dumps({
        "puan": 86, "sinyal_puani": 79, "llm_puani": 91, "videoluk": True, "saniye": 6.4,
        "gerekce": "Yayıncı beklenmedik patlamaya sesli tepki verdi; chat on saniye içinde normalin 11 katına çıktı ve çoğu izleyici aynı tepkiyi yazdı.",
        "sinyal_gerekcesi": "Chat hızı 11,4 kat, yayıncı sesi zirvede, çok kişi aynı tepkiyi yazdı.",
        "kanca": "Bu patlamayı kimse beklemiyordu.", "bilesen": {}, "konusma_var": True, "llm_kullanildi": True, "sure": 12.0, "chat_var": True}, ensure_ascii=False), encoding="utf-8")
    (ana / "hook.txt").write_text("Bu patlamayı kimse beklemiyordu.", encoding="utf-8")
    (ana / "transkript.txt").write_text("[00:05] Tamam tamam geçiyorum buradan, yavaş yavaş...\n[00:06] Ne oldu ya! Ne patladı öyle!", encoding="utf-8")
    return ana


# ------------------------------------------------------------------ aşamalar (alt süreç)
def a_ana():
    app, tema = ortam_kur(True)
    from arayuz.depo import Depo
    from arayuz.pencere import AnaPencere
    d = Depo(taklit=True); p = AnaPencere(d); p.resize(GENIS, YUK); p.show(); bekle(app, 3)
    p._baglanti_oku = lambda: None; p._bag = {"saglayici": "posta", "sabit_mi": True}; bekle(app, 3)     # "Sabit adres" (bağlantı kartında sağlayıcı adı görünmesin)
    for mod in ("koyu", "acik"):
        tema_ata(app, tema, mod); yaz(p, f"ana-{mod}")
    d.durdur_yoklama(); os._exit(0)


def _gercek_pencere(app, tema):
    from arayuz.depo import Depo
    from arayuz.pencere import AnaPencere
    import olayani.servis as sv
    sv.bugun = lambda: GUN
    from arayuz.taklit import TaklitServis
    sv.durum_oku = TaklitServis().durum_oku              # üst çubuk/yan menüde "Dinliyor" görünsün (gerçek dinleyici yok, yalnız sahte durum)
    d = Depo(sv=sv, taklit=False); p = AnaPencere(d); p.resize(GENIS, YUK); p.show()
    t0 = __import__("time").time()
    while __import__("time").time() - t0 < 30 and not (d.olaylar):
        bekle(app, 0.2)
    bekle(app, 1.5)
    return d, p


def _ana_olay(g):
    ana = sorted((g / "output" / GUN).iterdir())[2]
    return ana


def a_olay():
    g = Path(os.environ["OEU_GECICI"]); ana = sahte_kok_kur(g)
    app, tema = ortam_kur(False)
    d, p = _gercek_pencere(app, tema)
    olay = next(o for o in d.olaylar if o.no == int(ana.name[:3]))
    p.resize(GENIS, 1230); p.olay_ac(olay); bekle(app, 5)
    s = p.sayfa("olay_detay"); ob = s.oynatici
    try: ob.oynat.setPosition(6200)
    except Exception: pass
    bekle(app, 1.5); tema_ata(app, tema, "koyu", 1.0)
    yaz(p, "olay-detay", video=[(ob.video, ana / "kapak.jpg")])
    d.durdur_yoklama(); os._exit(0)


def a_edit():
    g = Path(os.environ["OEU_GECICI"]); ana = sahte_kok_kur(g)
    app, tema = ortam_kur(False)
    from arayuz.edit.edit_penceresi import EditPenceresi
    p = EditPenceresi(ana, tam_ekran=False); p.resize(GENIS, YUK); p.show(); bekle(app, 6)
    from PySide6.QtWidgets import QPushButton
    for b in p.findChildren(QPushButton):                       # ilk açılış ipucu kutusu kapansın
        if b.text() == "Anladım": b.click()
    p.serit.kamera_sw.setChecked(True); bekle(app, 2); tema_ata(app, tema, "koyu", 1.0)
    for ad, ms in (("gif-edit-1", 2.5), ("gif-edit-2", 5.4), ("edit-konsolu", 6.4), ("gif-edit-4", 9.5)):      # oynatma çizgisi ilerler (gif için ardışık kareler)
        p.onizleme.git(ms); bekle(app, 1.6); yaz(p, ad)
    os._exit(0)


def a_studyo():
    g = Path(os.environ["OEU_GECICI"]); ana = sahte_kok_kur(g)
    app, tema = ortam_kur(False)
    from arayuz.yorum_studyo import StudyoPenceresi
    p = StudyoPenceresi(str(ana)); p.resize(GENIS, YUK); p.goster() if hasattr(p, "goster") else p.show(); p.resize(GENIS, YUK); bekle(app, 3)
    p.model.sec(p.model.ogeler[2]["id"]); bekle(app, 1.5)
    yaz(p, "yorum-studyosu")
    os._exit(0)


def a_youtube():
    g = Path(os.environ["OEU_GECICI"]); ana = sahte_kok_kur(g)
    app, tema = ortam_kur(False)
    from arayuz import depo_youtube as Y
    from PIL import ImageEnhance
    kd = g / "kapaklar"; kd.mkdir()
    for i in range(12):                                     # 9:16 kapaklar: sahnenin farklı anları + farklı kırpma
        im = _kare(int(12 * (0.08 + 0.07 * i)), 144); W, H = im.size
        x = int((W - H * 9 / 16) * (0.15 + 0.7 * ((i * 0.37) % 1))); k = im.crop((x, 0, x + int(H * 9 / 16), H)).resize((360, 640))
        ImageEnhance.Brightness(k).enhance(0.85 + 0.04 * (i % 5)).save(kd / f"v{i}.jpg")
    Y.kapak_yolu = lambda v: str(kd / f"{v['id']}.jpg") if (kd / f"{v['id']}.jpg").exists() else None
    basliklar = ["Patlamaya yayıncının tepkisi", "Chat bir anda çıldırdı", "Kimsenin beklemediği an", "Yayını bir saniyede durdurdu", "Bu hamleye inanamadılar",
                 "Gece yarısı şaşırtan olay", "Son saniyede gelen şans", "Herkes aynı anda yazdı", "Sessizlikten sonra çığlık", "Bu kareyi kaçırma", "Tek hamlede ters köşe", "Chat ve yayıncı şoka girdi"]
    vl = []
    for i, b in enumerate(basliklar):
        (kd / f"vid{i}.jpg").write_bytes((kd / f"v{i}.jpg").read_bytes())
        vl.append({"id": f"vid{i}", "baslik": b, "tur": "short", "gizlilik": "private" if i in (0, 1) else ("unlisted" if i == 4 else "public"),
                   "izlenme": [0, 0, 18400, 5230, 0, 920, 12750, 64100, 2310, 880, 4120, 15600][i], "tarih": f"2026-12-0{1 + i % 8}T10:00:00Z", "sure": 31 + i})
    veri = {"durum": {"bagli": True, "durum": "bagli", "taklit": False, "kanal_adi": "Örnek Kanal", "kalan_gun": None}, "perf": None, "kota": {"kullanilan": 1600, "sinir": 10000}, "kuyruk": [], "sinirlar": None,
            "kanal": {"ad": "Örnek Kanal", "handle": "@ornekkanal", "abone": 12480, "video_sayisi": len(vl), "izlenme": 186500, "kanal_id": "UCx"},
            "videolar": {"liste": vl, "bayat": False}, "listeler": {"liste": [{"id": "pl1", "baslik": "En iyi anlar", "video_sayisi": 6, "kucuk_resim_url": "", "videolar": vl[:6]}], "bayat": False}}
    Y.ekran_oku = lambda yenile=False: veri
    d, p = _gercek_pencere(app, tema)
    p.gezin("youtube"); bekle(app, 3); s = p.sayfa("youtube"); s.kanal.sayfa_sec(2); bekle(app, 2.5)
    tema_ata(app, tema, "koyu", 1.0); yaz(p, "youtube-kanal")
    d.durdur_yoklama(); os._exit(0)


def a_rehber():
    g = Path(os.environ["OEU_GECICI"]); shutil.copy2(KOK / "paket" / "config.varsayilan.yaml", g / "config.yaml")
    app, tema = ortam_kur(True)
    from arayuz import sihirbaz as S
    d = S.SihirbazDiyalogu(None, adim=5, taklit=True); d.resize(1100, 760); d.show(); bekle(app, 1)
    tema_ata(app, tema, "acik", 1.0)
    yaz(d, "kick-rehberi")
    os._exit(0)


ASAMALAR = {"ana": a_ana, "olay": a_olay, "edit": a_edit, "studyo": a_studyo, "youtube": a_youtube, "rehber": a_rehber}


# ------------------------------------------------------------------ son işlem: ölçekle + optimize + gif
def png_optimize(kaynak, hedef, genislik=1200, en_cok_kb=450):
    from PIL import Image
    im = Image.open(kaynak).convert("RGB")
    im = im.resize((genislik, round(im.height * genislik / im.width)), Image.LANCZOS)
    im.save(hedef, optimize=True)                                   # önce gerçek renk (kayıpsız); büyükse palete indir
    if hedef.stat().st_size <= en_cok_kb * 1024:
        return 24
    for renk in (256, 192, 128, 96, 64):
        q = im.quantize(colors=renk, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
        q.save(hedef, optimize=True)
        if hedef.stat().st_size <= en_cok_kb * 1024:
            return renk
    return 0


def gif_uret(ham, hedef, genislik=1040, yuk=650):
    """Sahneler: (dosya, bekleme sn). Her sahte kare aynı tuvale (genislik x yuk) sığdırılır, kenarlar kendi kenar rengiyle dolar; sahneler arası xfade."""
    from PIL import Image
    sahneler = [("ana-koyu", 2.4, "fade"), ("ana-acik", 2.4, "smoothleft"), ("olay-detay", 2.8, "fade"), ("gif-edit-1", 1.0, "smoothleft"), ("gif-edit-2", 1.0, "fade"),
                ("edit-konsolu", 1.0, "fade"), ("gif-edit-4", 1.6, "fade"), ("yorum-studyosu", 2.4, "smoothleft"), ("youtube-kanal", 2.4, "fade"), ("kick-rehberi", 2.4, "smoothleft")]
    gec = Path(tempfile.mkdtemp(prefix="olayani_gif_", dir=os.path.expanduser("~/.cache")))
    try:
        dosyalar = []
        for ad, _b, _t in sahneler:
            im = Image.open(ham / f"{ad}.png").convert("RGB")
            if im.height > im.width * yuk / genislik * 1.05 and im.width / im.height < 1.5:
                im = im.crop((0, 0, im.width, round(im.width * yuk / genislik)))              # uzun sayfa: üst kısım
            k = min(genislik / im.width, yuk / im.height); yeni = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            tuval = Image.new("RGB", (genislik, yuk), yeni.getpixel((2, yeni.height - 3))); tuval.paste(yeni, ((genislik - yeni.width) // 2, (yuk - yeni.height) // 2))
            y = gec / f"{ad}.png"; tuval.save(y); dosyalar.append(y)
        T = 0.4; fps = 10; girdi = []; zincir = []; son = "[0:v]"; t_acc = 0.0
        for i, ((_ad, bek, _tr), y) in enumerate(zip(sahneler, dosyalar)):
            girdi += ["-loop", "1", "-framerate", str(fps), "-t", f"{bek + 2 * T:.2f}", "-i", str(y)]
        for i in range(1, len(sahneler)):
            t_acc += sahneler[i - 1][1] + T
            zincir.append(f"{son}[{i}:v]xfade=transition={sahneler[i][2]}:duration={T}:offset={t_acc:.2f}[v{i}]"); son = f"[v{i}]"
        fg = ";".join(zincir) + f";{son}split[a][b];[a]palettegen=stats_mode=diff:max_colors=256[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle[o]"
        r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *girdi, "-filter_complex", fg, "-map", "[o]", "-r", str(fps), "-loop", "0", str(hedef)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-500:]
    finally:
        shutil.rmtree(gec, ignore_errors=True)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--alt":
        ASAMALAR[sys.argv[2]](); return
    secilen = (sys.argv[sys.argv.index("--sadece") + 1].split(",") if "--sadece" in sys.argv else list(ASAMALAR))
    asama = [a for a in secilen if a in ASAMALAR]
    g = Path(tempfile.mkdtemp(prefix="olayani_ekran_", dir=os.path.expanduser("~/.cache")))
    try:
        for a in asama:
            gg = g / a; (gg / "cfg").mkdir(parents=True)
            if a in ("ana", "rehber"): shutil.copy2(KOK / "paket" / "config.varsayilan.yaml", gg / "config.yaml")
            env = dict(os.environ, OEU_GECICI=str(gg), OEU_HAM=str(g / "ham"))
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--alt", a], env=env, cwd=str(KOK), timeout=600)
            print(a, "rc", r.returncode, flush=True)
        ham = g / "ham"
        if "--ham-sakla" in sys.argv and ham.exists(): shutil.copytree(ham, Path(os.path.expanduser("~/.cache/olayani_ekran_ham")), dirs_exist_ok=True)
        CIKTI.mkdir(parents=True, exist_ok=True)
        for y in sorted(ham.glob("*.png")):
            if y.stem.startswith("gif-"): continue
            print(y.stem, "->", png_optimize(y, CIKTI / f"{y.stem}.png"), "renk", (CIKTI / f"{y.stem}.png").stat().st_size // 1024, "KB", flush=True)
        if "gif" in secilen or "--sadece" not in sys.argv:
            yedek = Path(os.path.expanduser("~/.cache/olayani_ekran_ham"))                  # --sadece ile eksik kalan ham kareler önceki --ham-sakla çıktısından
            for y in (yedek.glob("*.png") if yedek.exists() else []):
                if not (ham / y.name).exists(): shutil.copy2(y, ham / y.name)
            gif_uret(ham, CIKTI / "tanitim.gif"); print("tanitim.gif", (CIKTI / "tanitim.gif").stat().st_size // 1024, "KB", flush=True)
    finally:
        shutil.rmtree(g, ignore_errors=True)


if __name__ == "__main__":
    main()
