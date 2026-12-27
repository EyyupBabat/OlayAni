"""Edit render: edit/proje.json (edit_proje) -> mp4. ffmpeg tek süreç, düşük öncelik, iptal edilebilir, ffprobe doğrulamalı.

  render(olay_klasoru, proje, cikti_yolu, ilerleme=None, iptal=None, onizleme=False) -> dict
      durum: tamam | hata | iptal   (ilerleme(adim:str, yuzde:int))
      onizleme=True -> 540x960, libx264 ultrafast CRF 30 (hızlı/düşük kalite); False -> NVENC (yoksa libx264 CRF 17 veryfast)
  yorum_png_hazirla(olay_klasoru, oge) -> oge   metin/nick değiştiyse yeni PNG üretir, w/h'yi PNG'ye göre günceller (Qt önizleme de çağırır)
  ass_uret(proje, hedef, k=1.0) -> yol           altyazı + yazı katmanları ASS dosyası (çıktı zamanında)
  filtre_kur(...)                                  (iç) filter_complex metni; testte bileşenleri doğrudan denenebilir
Her yorum PNG'si yorum_anim.ffmpeg_ifadeleri ile konumlanır: Qt önizleme (yorum_anim.konum) ile aynı hesap.
"""
import hashlib, os, threading, time
from pathlib import Path

from . import edit_proje as ep, yorum_anim as ya
from .arac import Iptal, KOK, ffmpeg_calistir, iptal_ayarla, iptal_kontrol, kesit_bilgisi, kodla_calistir, log, mp4_mu_gecerli, video_kodlayici
from .oto_edit import zoom_ifade

_KILIT = threading.Lock()      # tek render
EN_COK_YORUM = 24              # bir render'da aynı anda en çok yorum PNG girdisi (bellek)
PNG_MAKS_GEN = 960
MIN_PARCA_SN = 0.1             # bundan kısa kaynak parçası render'a girmez


# ---------------------------------------------------------------- yorum PNG
def _png_boyut(p):
    from PIL import Image
    with Image.open(p) as im:
        return im.size


def yorum_png_hazirla(olay_klasoru, oge, k_oran=1.0):
    """Ögede 'metin' doluysa (kullanıcı değiştirmiş olabilir) Kick görünümlü yeni PNG üretir (edit/yorum_png/ önbelleği),
    yoksa mevcut 'png' (olay klasörüne göre göreli) kullanılır. w/h = PNG'nin çıktı tuvalindeki boyutu (en çok 960 px genişlik).
    -> oge kopyası + '_png_yol' (mutlak yol ya da None)."""
    o = ya.normallestir(oge)
    for a in ("nick", "nick_renk", "png", "metin"):
        if a in oge:
            o[a] = oge[a]
    klasor = Path(olay_klasoru)
    metin = str(o.get("metin") or "").strip()
    yol = None
    if metin:
        h = hashlib.sha1(f"{metin}|{o.get('nick', '')}|{o.get('nick_renk', '')}".encode("utf-8")).hexdigest()[:16]
        yol = klasor / "edit" / "yorum_png" / f"{h}.png"
        if not yol.is_file():
            try:
                from ..uretim import gorsel
                im = gorsel.render({"icerik": metin, "rozetler": [], "renk": o.get("nick_renk")}, str(o.get("nick") or "izleyici"))
                yol.parent.mkdir(parents=True, exist_ok=True)
                g = yol.with_suffix(".gecici.png")
                im.save(g, "PNG")
                os.replace(g, yol)
            except Exception as e:          # noqa
                log(f"yorum_png_hazirla: {e}")
                yol = None
    elif isinstance(o.get("png"), str) and o["png"]:
        p = (klasor / o["png"]).resolve()
        if klasor.resolve() in p.parents and p.is_file():
            yol = p
    o["_png_yol"] = str(yol) if yol else None
    if yol:
        try:
            w, h = _png_boyut(yol)
            kk = min(1.0, PNG_MAKS_GEN / w)
            if metin or not oge.get("w"):
                o["w"], o["h"] = round(w * kk, 1), round(h * kk, 1)
        except Exception:                   # noqa
            pass
    return o


def _aci_png(yol, aci, hedef_klasor):
    """Sabit açılı yorum için PNG'yi önceden döndürür (kutu büyür). -> (yol, w, h)."""
    from PIL import Image
    h = hashlib.sha1(f"{yol}|{aci}|{os.path.getmtime(yol)}".encode()).hexdigest()[:12]
    hedef = Path(hedef_klasor) / f"aci_{h}.png"
    with Image.open(yol) as im:
        r = im.convert("RGBA").rotate(aci, expand=True, resample=Image.BICUBIC)
        if not hedef.is_file():
            Path(hedef_klasor).mkdir(parents=True, exist_ok=True)
            r.save(hedef, "PNG")
        return str(hedef), r.size[0], r.size[1]


# ---------------------------------------------------------------- ASS (altyazı + yazı katmanları)
def _ass_renk(r, alfa=0):
    r = (r or "#FFFFFF").lstrip("#")
    a = alfa
    if len(r) == 8:
        a = 255 - int(r[6:8], 16)
        r = r[:6]
    return f"&H{a:02X}{r[4:6]}{r[2:4]}{r[0:2]}".upper()


def _ass_sure(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _ass_kacis(m):
    return m.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def ass_uret(proje, hedef, k=1.0):
    """Çıktı zamanlı ASS: altyazı parçaları (kaynak zamanından eşlenir) + yazı katmanları. k = tuval ölçeği. -> yol ya da None (hiç satır yoksa)."""
    harita = ep.zaman_haritasi(proje)
    st = proje["altyazi"]["stil"]
    G, Y = int(round(1080 * k)), int(round(1920 * k))
    boyut = st["boyut"] * k
    kutu = st.get("arka_kutu")
    satir = []
    if proje["altyazi"]["aktif"]:
        for q in proje["altyazi"]["parcalar"]:
            for a, b in ep.kaynaktan_ciktilar(harita, q["bas"], q["bit"]):
                metin = _ass_kacis(q["metin"])
                efekt = ""
                if st["vurgu"] == "pop":
                    efekt = "{\\fscx70\\fscy70\\t(0,140,\\fscx100\\fscy100)}"
                elif st["vurgu"] == "kelime_kelime":
                    kel = metin.split()
                    if kel:
                        cs = max(1, int(round((b - a) * 100 / len(kel))))
                        metin = " ".join(f"{{\\k{cs}}}{w}" for w in kel)
                satir.append(f"Dialogue: 0,{_ass_sure(a)},{_ass_sure(b)},Altyazi,,0,0,0,,{efekt}{metin}")
    for q in proje["yazilar"]:
        for a, b in ep.kaynaktan_ciktilar(harita, q["bas"], q["bit"]):
            satir.append(f"Dialogue: 1,{_ass_sure(a)},{_ass_sure(b)},Yazi,,0,0,0,,{{\\an5\\pos({q['x'] * k:.0f},{q['y'] * k:.0f})"
                         f"\\fs{q['boyut'] * k:.0f}\\1c{_ass_renk(q['renk'])}}}{_ass_kacis(q['metin'])}")
    if not satir:
        return None
    border, back = (3, _ass_renk(kutu)) if kutu else (1, "&H80000000")
    outline = (6 * k) if kutu else st["kenar_kalinlik"] * k
    ust = st["konum_y"] * k
    baslik = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {G}\nPlayResY: {Y}\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
              "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
              "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
              f"Style: Altyazi,{st['yazi_tipi']},{boyut:.0f},{_ass_renk(st['renk'])},{'&HFF000000' if st['vurgu'] == 'kelime_kelime' else _ass_renk(st['renk'])},"
              f"{_ass_renk(st['kenar_renk'])},{back},-1,0,0,0,100,100,0,0,{border},{outline:.1f},{1.5 * k:.1f},8,{90 * k:.0f},{90 * k:.0f},{ust:.0f},1\n"
              f"Style: Yazi,{st['yazi_tipi']},{72 * k:.0f},&H00FFFFFF,&H00FFFFFF,{_ass_renk(st['kenar_renk'])},&H80000000,-1,0,0,0,100,100,0,0,1,{3.2 * k:.1f},{1.5 * k:.1f},5,0,0,0,1\n\n"
              "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    Path(hedef).parent.mkdir(parents=True, exist_ok=True)
    Path(hedef).write_text(baslik + "\n".join(satir) + "\n", encoding="utf-8")
    return str(hedef)


def _ff_yol(p):
    """Filtre içinde dosya yolu (Windows sürücü iki noktası ve ters eğik çizgi kaçışı)."""
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


# ---------------------------------------------------------------- kare düzeni (kırpma)
def _lin(kareler, alan, T):
    """Anahtar karelerden doğrusal ara değer ffmpeg ifadesi (T: kaynak zamanı ifadesi)."""
    if len(kareler) == 1:
        return f"{kareler[0][alan]:.5f}"
    e = f"{kareler[-1][alan]:.5f}"
    for a, b in reversed(list(zip(kareler, kareler[1:]))):
        dt = max(1e-3, b["t"] - a["t"])
        e = f"if(lt({T},{b['t']:.4f}),{a[alan]:.5f}+({b[alan]:.5f}-{a[alan]:.5f})*({T}-{a['t']:.4f})/{dt:.4f},{e})"
    return f"if(lt({T},{kareler[0]['t']:.4f}),{kareler[0][alan]:.5f},{e})"


def _sabit_mi(kareler):
    return all(abs(q[a] - kareler[0][a]) < 1e-6 for q in kareler for a in ("cx", "cy", "olcek"))


def _oyun_zinciri(f, proje, giris, ad, b0, d, W, H, ow, oh, fl, zl, kamera_kutu):
    """Oyun dilimi: [giris] -> [ad] ow x oh (cover: dilimi tamamen doldurur, siyah bant yok). Kamera varsa sabit oyun kutusu (kullanıcının ya da
    kameranın karşı yanı), yoksa kirpma.kareler (hareketli kadraj + zoom)."""
    r = ow / oh
    box = ep.oyun_kaynak_kutusu(proje, W, H, kamera_kutu)
    if box:
        zex = zoom_ifade([(a - b0, b - b0, A, rr) for a, b, A, rr in zl])
        if zl:
            f.append(f"[{giris}]crop={box['w']}:{box['h']}:{box['x']}:{box['y']},scale=w='trunc({ow}*{zex}/2)*2':h='trunc({oh}*{zex}/2)*2':eval=frame:"
                     f"flags={fl},crop={ow}:{oh},setsar=1[{ad}]")
        else:
            f.append(f"[{giris}]crop={box['w']}:{box['h']}:{box['x']}:{box['y']},scale={ow}:{oh}:flags={fl},setsar=1[{ad}]")
        return
    kareler = proje["kirpma"]["kareler"]
    H0 = H if W >= H * r else W / r
    W0 = H0 * r
    H0, W0 = int(H0) // 2 * 2, int(W0) // 2 * 2
    if _sabit_mi(kareler) and not zl:
        x, y, w, h = ep.kirpma_kutusu(proje, b0, W, H, r)
        f.append(f"[{giris}]crop={w}:{h}:{x}:{y},scale={ow}:{oh}:flags={fl},setsar=1[{ad}]")
        return
    OL = f"max(1,({_lin(kareler, 'olcek', f'(t+{b0:.4f})')})*{zoom_ifade(zl, f'(t+{b0:.4f})')})"
    T = f"(t+{b0:.4f})"
    CX, CY = _lin(kareler, "cx", T), _lin(kareler, "cy", T)
    xs = f"clip(({CX})*{W}-{W0}/2,0,{W - W0})"
    S = f"({oh}*({OL})/{H0})"
    bw, bh = f"({W0}/({OL}))", f"({H0}/({OL}))"
    bx = f"clip(({CX})*{W}-{bw}/2,0,{W}-{bw})"
    by = f"clip(({CY})*{H}-{bh}/2,0,{H}-{bh})"
    f.append(f"[{giris}]crop=w={W0}:h={H}:x='{xs}':y=0,"
             f"scale=w='max({ow},trunc({W0}*{S}/2)*2)':h='max({oh},trunc({H}*{S}/2)*2)':eval=frame:flags={fl},"      # tek sayı yuvarlaması şeridi çıktıdan dar bırakmasın (crop 'too big')
             f"crop=w={ow}:h={oh}:x='({bx}-{xs})*{S}':y='({by})*{S}',setsar=1[{ad}]")


def _icerik_zinciri(f, giris, ad, kutu, ow, oh, tur, yer):
    """Kamera / chat dilimi: kaynaktan kutu kırpılır, oranı korunarak dilime sığar; arkası aynı karenin bulanık/karartılmış hali."""
    cw, ch, cx, cy = ep.dilim_icerik(tur, kutu["w"], kutu["h"], oh, ow)
    w4, h4 = max(2, ow // 4 // 2 * 2), max(2, oh // 4 // 2 * 2)
    f.append(f"[{giris}]split=2[{ad}b][{ad}c]")
    f.append(f"[{ad}b]scale={w4}:{h4}:force_original_aspect_ratio=increase,crop={w4}:{h4},gblur=sigma={yer['arka_plan_bulaniklik']},"
             f"eq=brightness={yer['arka_plan_parlaklik']},scale={ow}:{oh}:flags=bicubic,setsar=1[{ad}bg]")
    f.append(f"[{ad}c]crop={kutu['w']}:{kutu['h']}:{kutu['x']}:{kutu['y']},scale={cw}:{ch}:flags=lanczos,setsar=1[{ad}ic]")
    f.append(f"[{ad}bg][{ad}ic]overlay={cx}:{cy},setsar=1[{ad}]")


def _kare_zinciri(proje, giris, ad, b0, d, W, H, G, Y, hq, ctx):
    """Parça girişi [giris] (parça-yerel zaman) -> [ad] G x Y yuv420p. Dilimler ep.yerlesim_dilimleri'nden (önizleme ile aynı)."""
    f = ctx["f"]
    fl = "lanczos" if hq else "bicubic"
    zl = [(z["bas"], z["bit"], z["oran"], z["rampa"]) for z in proje["zoomlar"] if z["bit"] > b0 and z["bas"] < b0 + d]
    dil = ep.dilim_pikselleri(proje)
    kam = ctx.get("kamera")
    if len(dil) == 1:
        _oyun_zinciri(f, proje, giris, f"{ad}o", b0, d, W, H, G, Y, fl, zl, None)
        f.append(f"[{ad}o]format=yuv420p,setsar=1[{ad}]")
        return
    yer = ep.yerlesim(proje)
    n = len(dil)
    f.append(f"[{giris}]split={n}" + "".join(f"[{ad}s{i}]" for i in range(n)))
    cikis = []
    for i, (tur, y0, y1) in enumerate(dil):
        h = y1 - y0
        if tur == "oyun":
            _oyun_zinciri(f, proje, f"{ad}s{i}", f"{ad}d{i}", b0, d, W, H, 1080, h, fl, zl, kam)
        elif tur == "kamera":
            _icerik_zinciri(f, f"{ad}s{i}", f"{ad}d{i}", kam, 1080, h, "kamera", yer)
        else:
            _icerik_zinciri(f, f"{ad}s{i}", f"{ad}d{i}", ctx["chat"], 1080, h, "chat", yer)
        cikis.append(f"[{ad}d{i}]")
    son = "".join(cikis) + f"vstack=inputs={n},format=yuv420p"
    f.append(son + (f",scale={G}:{Y}:flags={fl}" if G != 1080 else "") + f",setsar=1[{ad}]")


# ---------------------------------------------------------------- filtre
def filtre_kur(proje, harita, W, H, fps, ses_var, G, Y, hq, yorumlar, ass_yolu, ctx_ek=None):
    """-> (filter_complex metni, harita etiketleri). Girdiler: 0..P-1 kaynak parçaları, sonra yorum PNG'leri.
    yorumlar: [{'oge': normalleşmiş+hazirla, 'png': yol, 'w','h' (ölçekli piksel), 'girdi': n}]"""
    k = G / 1080.0
    ctx = {"f": [], "kamera": (ctx_ek or {}).get("kamera"), "chat": (ctx_ek or {}).get("chat")}
    f = ctx["f"]
    eps = 0.0
    g = proje["ses"]["giris_fade_sn"]
    g_ara = 0.02
    P = len(harita)
    for i, (ob, oe, kb, ke, ad) in enumerate(harita):
        d = oe - ob
        f.append(f"[{i}:v]setpts=PTS-STARTPTS,fps={fps},trim=duration={d:.4f},setpts=PTS-STARTPTS[p{i}]")
        _kare_zinciri(proje, f"p{i}", f"V{i}", kb, d, W, H, G, Y, hq, ctx)
        if ses_var:
            fmt = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
            f.append(f"[{i}:a]{fmt},asetpts=PTS-STARTPTS,apad=whole_dur={d:.4f},atrim=duration={d:.4f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={g_ara},afade=t=out:st={max(0, d - g_ara):.4f}:d={g_ara}[A{i}]")
    if ses_var:
        f.append("".join(f"[V{i}][A{i}]" for i in range(P)) + f"concat=n={P}:v=1:a=1[cv][ca]")
    else:
        f.append("".join(f"[V{i}]" for i in range(P)) + f"concat=n={P}:v=1:a=0[cv]")
    # yorumlar: son bölüm başlangıcı çıktı sıfır noktası
    t0 = ep.son_bas_cikti(proje)
    cur = "cv"
    for j, y in enumerate(yorumlar):
        o = y["oge"]
        e = ya.ffmpeg_ifadeleri(o, T="t", t0=t0, k=k)
        eg = ya.ffmpeg_ifadeleri(o, T="T", t0=t0, k=k)
        bas, son = e["aralik"]
        etiket = f"c{j}"
        zincir = f"[{y['girdi']}:v]format=rgba,scale={y['w']}:{y['h']}:flags=bicubic,setpts=PTS-STARTPTS+{max(0.0, bas - 0.05):.4f}/TB"
        if e["olcek"]:
            zincir += f",scale=w='max(2,trunc({y['w']}*({e['olcek']})/2)*2)':h='max(2,trunc({y['h']}*({e['olcek']})/2)*2)':eval=frame:flags=bicubic"
        elif e["olcek_deger"] and abs(e["olcek_deger"] - 1.0) > 1e-3:
            zincir += f",scale={int(y['w'] * e['olcek_deger'] // 2 * 2)}:{int(y['h'] * e['olcek_deger'] // 2 * 2)}:flags=bicubic"
        if e["alpha_sabit"] is None:
            zincir += f",geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip({eg['alpha']},0,1)'"
        f.append(zincir + f"[{etiket}]")
        bitis = son if son is not None else 1e6
        f.append(f"[{cur}][{etiket}]overlay=x='{e['overlay_x']}':y='{e['overlay_y']}':eof_action=pass:"
                 f"enable='between(t,{bas:.4f},{bitis:.4f})':format=auto[m{j}]")
        cur = f"m{j}"
    if ass_yolu:
        f.append(f"[{cur}]ass='{_ff_yol(ass_yolu)}'[vout]")
    else:
        f.append(f"[{cur}]null[vout]")
    # ses: seviye + son azalma / girişçıkış
    if ses_var:
        T = harita[-1][1]
        so = proje["bolumler"]["son"]
        zincir = ["anull"]
        db = proje["ses"]["seviye_db"]
        if abs(db) > 0.01:
            zincir.append(f"volume={db:.2f}dB")
        if g > 0.001:
            zincir.append(f"afade=t=in:d={g:.3f}")
        son_sure = so["bit"] - so["bas"]
        az = min(so["azalma_sn"], son_sure) if so["ses_modu"] == "azalarak" else 0.0
        if az > 0.05:
            hedef = so.get("azalma_hedef_db", -60.0)
            if hedef <= -59.9:
                zincir.append(f"afade=t=out:st={max(0, T - az):.3f}:d={az:.3f}:curve=tri")
            else:       # hafif kısma: azalma_sn'de hedef dB'ye iner, orada kalır
                zincir.append(f"volume='1-(1-{10 ** (hedef / 20):.5f})*clip((t-{max(0, T - az):.3f})/{az:.3f},0,1)':eval=frame")
        elif proje["ses"]["cikis_fade_sn"] > 0.001:
            c = proje["ses"]["cikis_fade_sn"]
            zincir.append(f"afade=t=out:st={max(0, T - c):.3f}:d={c:.3f}")
        f.append("[ca]" + ",".join(zincir) + "[aout]")
    return ";".join(f)


# ---------------------------------------------------------------- servis
def render(olay_klasoru, proje, cikti_yolu, ilerleme=None, iptal=None, onizleme=False):
    """Projeyi render eder -> {'durum','dosya','sure_sn','boyut_bayt','dogrulama','islem_sn','kodlayici','hatalar','uyarilar'}. Fırlatmaz.
    iptal: threading.Event ya da çağrılabilir. Çıktı önce <cikti>.gecici.mp4'e yazılır, doğrulanınca yerine geçer."""
    with _KILIT:
        iptal_ayarla(iptal)
        try:
            return _render(Path(olay_klasoru), proje, Path(cikti_yolu), ilerleme, onizleme)
        finally:
            iptal_ayarla(None)


def _render(klasor, proje, cikti, ilerleme, onizleme):
    t_basla = time.time()
    s = {"durum": "hata", "dosya": None, "hatalar": [], "uyarilar": []}

    def bildir(adim, yuzde):
        if ilerleme:
            try:
                ilerleme(adim, int(yuzde))
            except Exception:       # noqa
                pass

    def bitir(durum):
        s["durum"] = durum
        s["islem_sn"] = round(time.time() - t_basla, 1)
        bildir({"hata": "hata", "iptal": "iptal"}.get(durum, "bitti"), 100)
        log(f"edit_render {klasor.name}: {durum} {s['islem_sn']}s {s['hatalar']}")
        return s

    gecici = cikti.with_name(cikti.stem + ".gecici.mp4")
    asslar, gecici_klasor = [], klasor / "edit" / "_render"
    try:
        bildir("basliyor", 0)
        iptal_kontrol()
        p, hata, uyari = ep.dogrula(proje)
        s["uyarilar"] += uyari
        if hata:
            s["hatalar"] += hata
            return bitir("hata")
        if p["bolumler"]["ana"]["bosluk_kes"]:
            bildir("bosluk", 2)
            p = ep.etkin_proje(klasor, p)
        kaynak = klasor / p["kaynak"]["dosya"]
        if not kaynak.is_file():
            s["hatalar"].append(f"{p['kaynak']['dosya']} yok")
            return bitir("hata")
        b = kesit_bilgisi(kaynak)
        v = b["video"]
        if not v:
            raise RuntimeError("kaynakta görüntü akışı yok")
        W, H = v["genislik"], v["yukseklik"]
        D = b["sure_sn"]
        harita = ep.zaman_haritasi(p)
        if not harita:
            s["hatalar"].append("Videoda süre yok.")
            return bitir("hata")
        fps_kaynak = max(1.0, float(v.get("fps") or 30.0))
        en_kisa = max(MIN_PARCA_SN, 3.0 / fps_kaynak)          # birkaç kareden kısa parça ffmpeg'i çökertir/kilitler: hiç üretilmez
        atilan = [x for x in harita if min(x[3], D) - max(0.0, x[2]) < en_kisa]
        if atilan:
            s["uyarilar"].append(f"{len(atilan)} çok kısa parça (<{en_kisa:.2f} sn) atlandı: " + ", ".join(x[4] for x in atilan))
        harita = [(ob, oe, max(0.0, kb), min(ke, D), ad) for ob, oe, kb, ke, ad in harita if min(ke, D) - max(0.0, kb) >= en_kisa]
        if not harita:
            s["hatalar"].append("Videoda süre kalmadı: bölümler geçersiz ya da çok kısa (kaynağın dışında).")
            return bitir("hata")
        # parçaların çıktı süresini kaynak süresine göre yeniden diz (kaynak kısaysa kırpılmış olabilir)
        yeni, o = [], 0.0
        for _ob, _oe, kb, ke, ad in harita:
            yeni.append((round(o, 4), round(o + ke - kb, 4), kb, ke, ad)); o += ke - kb
        harita = yeni
        T = harita[-1][1]
        if abs(T - ep.toplam_sure(p)) > 0.05:
            s["uyarilar"].append(f"süre kaynağa göre kırpıldı ({ep.toplam_sure(p):.1f} -> {T:.1f} sn)")
        ses_var = bool(b["ses"])
        ci = p["cikti"]
        if onizleme:
            G, Y = 540, 960
        else:
            G, Y = ci["genislik"], ci["yukseklik"]
        if abs(G / Y - 9 / 16) > 0.01:
            s["uyarilar"].append("çıktı oranı 9:16 değil; kırpma 9:16 kutuyla yapılır, çıktı bozulabilir")
        fps_s = v["fps_kesir"]
        if onizleme:
            fps_s = "30" if v["fps"] > 31 else v["fps_kesir"]
        elif ci.get("fps"):
            fps_s = f"{ci['fps']:g}"
        hq = not onizleme
        ctx_ek = {}
        if ep.kamera_aktif(p):
            from .yuz_kamera import kutu_coz
            try:
                ctx_ek["kamera"] = kutu_coz(p["kirpma"]["ust_alt"]["kamera"], W, H)
            except (ValueError, KeyError, TypeError) as e:
                s["uyarilar"].append(f"yüz kamerası kutusu geçersiz ({e}); tek kutu kırpma kullanıldı")
                p["kirpma"]["mod"] = "tek"
        if ep.yerlesim_sec(p)["chat"]:
            ctx_ek["chat"] = ep.chat_kutusu(p, W, H)
            if not ctx_ek["chat"]:
                s["uyarilar"].append("chat kutusu geçersiz; chat dilimi atlandı")
                p["kirpma"]["yerlesim"]["chat"] = False
                p["kirpma"]["chat"] = None
        # yorum PNG'leri
        bildir("hazirlik", 3)
        yorumlar = []
        ogeler = ya.hazirla(p["yorumlar"]["ogeler"]) if p["yorumlar"]["aktif"] else []
        k = G / 1080.0
        for oge in sorted(ogeler, key=lambda z: (z["z"], z["gecikme"]))[:EN_COK_YORUM]:
            o2 = yorum_png_hazirla(klasor, oge)
            o2["_itme"] = oge.get("_itme", [])
            yol = o2.get("_png_yol")
            if not yol:
                s["uyarilar"].append(f"yorum {oge.get('id')}: PNG yok, atlandı")
                continue
            w, h = o2["w"], o2["h"]
            if abs(o2["aci"]) > 0.01:
                yol, rw, rh = _aci_png(yol, o2["aci"], gecici_klasor)
                w, h = w * rw / max(1, _png_boyut(o2["_png_yol"])[0]), h * rh / max(1, _png_boyut(o2["_png_yol"])[1])
                o2["w"], o2["h"] = w, h
            yorumlar.append({"oge": o2, "png": yol, "w": max(2, int(round(w * k / 2) * 2)), "h": max(2, int(round(h * k / 2) * 2))})
        # ASS
        ass = ass_uret(p, gecici_klasor / "edit.ass", k)
        if ass:
            asslar.append(ass)
        iptal_kontrol()
        # girdiler
        P = len(harita)
        girdi = []
        for ob, oe, kb, ke, ad in harita:
            girdi += ["-threads", "2", "-ss", f"{kb:.4f}", "-t", f"{ke - kb + 0.1:.4f}", "-f", "mov", "-i", str(kaynak)]
        for j, y in enumerate(yorumlar):
            oge = y["oge"]
            bas, son = ya.ffmpeg_ifadeleri(oge, t0=ep.son_bas_cikti(p))["aralik"]
            sure = (min(son, T) if son is not None else T) - max(0.0, bas - 0.05) + 0.2
            girdi += ["-loop", "1", "-framerate", fps_s, "-t", f"{max(0.3, sure):.3f}", "-i", y["png"]]
            y["girdi"] = P + j
        fc = filtre_kur(p, harita, W, H, fps_s, ses_var, G, Y, hq, yorumlar, ass, ctx_ek)

        def komut(nv):
            c = girdi + ["-filter_complex_threads", "2", "-filter_complex", fc, "-map", "[vout]"]
            if ses_var:
                c += ["-map", "[aout]"]
            if onizleme:
                c += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-threads", "2"]
            else:
                c += video_kodlayici(17, "veryfast", nv)
            c += ["-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
            if ses_var:
                c += ["-c:a", "aac", "-b:a", "128k" if onizleme else "256k", "-ar", "48000"]
            return c + ["-t", f"{T:.3f}", "-movflags", "+faststart", "-f", "mp4", str(gecici)]

        cikti.parent.mkdir(parents=True, exist_ok=True)
        bildir("kodlama", 8)
        yuzde = lambda y: bildir("kodlama", 8 + y * 0.9)
        if onizleme:
            ffmpeg_calistir(komut(False), "edit_onizleme", T, yuzde)
            s["kodlayici"] = "libx264 (önizleme)"
        else:
            kodla_calistir(komut, "edit_render", T, yuzde)
            s["kodlayici"] = "nvenc" if "nvenc" in " ".join(video_kodlayici(1, "veryfast", True)) else "libx264"
        bildir("dogrulama", 99)
        if not mp4_mu_gecerli(gecici):
            raise RuntimeError("üretilen video doğrulanamadı")
        out = kesit_bilgisi(gecici)
        ov = out["video"]
        dog = {"genislik": ov["genislik"], "yukseklik": ov["yukseklik"], "fps": round(ov["fps"], 3), "sure_sn": out["sure_sn"],
               "ses": out["ses"]["codec"] if out["ses"] else None}
        if (ov["genislik"], ov["yukseklik"]) != (G, Y) or abs(out["sure_sn"] - T) > 0.8 or bool(out["ses"]) != ses_var:
            raise RuntimeError(f"doğrulama: beklenmeyen çıktı {dog} (beklenen {G}x{Y}, {T:.1f} sn)")
        os.replace(gecici, cikti)
        s.update({"durum": "tamam", "dosya": str(cikti), "sure_sn": out["sure_sn"], "boyut_bayt": cikti.stat().st_size, "dogrulama": dog})
        return bitir("tamam")
    except Iptal:
        return bitir("iptal")
    except Exception as e:      # noqa
        s["hatalar"].append(str(e)[:400])
        return bitir("hata")
    finally:
        gecici.unlink(missing_ok=True)
        for a in asslar:
            Path(a).unlink(missing_ok=True)
        for a in gecici_klasor.glob("aci_*.png"):
            a.unlink(missing_ok=True)
        try:
            gecici_klasor.rmdir()
        except OSError:
            pass
