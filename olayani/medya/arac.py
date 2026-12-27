"""ffmpeg/ffprobe yardımcıları, log, ilerleme."""
import json, os, shutil, subprocess, threading, time
from fractions import Fraction
from pathlib import Path

KOK = Path(os.environ.get("OLAYANI_KOK") or Path(__file__).resolve().parents[2]).resolve()
LOG = KOK / "logs" / "medya.log"


class Iptal(Exception):
    """Kullanıcı işi iptal etti (oto_edit_uret(iptal=...))."""


_IPTAL = threading.local()


def iptal_ayarla(iptal):
    """Bu iş parçacığı için iptal ölçütü: threading.Event ya da çağrılabilir (True -> iptal). None -> kapat."""
    _IPTAL.o = iptal


def iptal_mi(o=None):
    o = o if o is not None else getattr(_IPTAL, "o", None)
    if o is None:
        return False
    try:
        return bool(o.is_set() if hasattr(o, "is_set") else o())
    except Exception:
        return False


def iptal_kontrol():
    if iptal_mi():
        raise Iptal()


def _iptal_bekci(p, bitti):
    """İptal istenirse p'nin tüm süreç ağacını sonlandırır (p yeni oturumda başlamış olmalı)."""
    from .. import sistem
    olcut = getattr(_IPTAL, "o", None)      # iş parçacığına özel; bekçi kendi iş parçacığında çalışır

    def calis():
        while not bitti.is_set() and p.poll() is None:
            if iptal_mi(olcut):
                sistem.surec_grubunu_sonlandir(p)
                time.sleep(2)
                if p.poll() is None:
                    sistem.surec_grubunu_sonlandir(p, zorla=True)
                return
            time.sleep(0.2)
    threading.Thread(target=calis, daemon=True).start()


def oturum_ayari():
    """İptal ölçütü varsa alt süreç kendi grubunda başlar (ağaç sonlandırılabilsin); yoksa {} (eski davranış)."""
    if getattr(_IPTAL, "o", None) is None:
        return {}
    from .. import sistem
    return sistem.yeni_oturum_ayari()


def alt_surec_calistir(komut, timeout=None, **kw):
    """subprocess.run(capture_output, text) benzeri; iptal edilebilir. -> (returncode, stdout, stderr). İptalde Iptal fırlatır."""
    p = _popen(komut, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **oturum_ayari(), **kw)
    bitti = threading.Event()
    if getattr(_IPTAL, "o", None) is not None:
        _iptal_bekci(p, bitti)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    finally:
        bitti.set()
        _surec_birak(p)
    iptal_kontrol()
    return p.returncode, out, err


_LOGGER = None
_LOG_KILIT = threading.Lock()


def _logger():
    """medya.log: dönen dosya (3 MB x 4 yedek; dinle.log ile aynı kalıp). Kök değişirse (test) yeniden kurulur."""
    global _LOGGER
    import logging
    from logging.handlers import RotatingFileHandler
    with _LOG_KILIT:
        if _LOGGER is not None and getattr(_LOGGER, "_yol", None) == str(LOG):
            return _LOGGER
        lg = logging.getLogger("olayani.medya.dosya")
        for h in list(lg.handlers):
            lg.removeHandler(h)
            h.close()
        lg.propagate = False
        lg.setLevel(logging.INFO)
        LOG.parent.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(LOG, maxBytes=3_000_000, backupCount=4, encoding="utf-8", delay=True)
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        lg.addHandler(h)
        lg._yol = str(LOG)
        _LOGGER = lg
        return lg


def log(satir):
    try:
        _logger().info(str(satir))
    except Exception:       # noqa — günlük hiçbir zaman işi düşürmez
        pass


# ---------------------------------------------------------------- çocuk süreç güvenliği
_CANLI = set()
_CANLI_KILIT = threading.Lock()
_JOB = None


def _linux_olum_ayari():
    """Üst süreç ölünce çekirdek çocuğa SIGKILL yollar (PR_SET_PDEATHSIG; nice/ionice exec zincirinde korunur)."""
    def hazirla():
        try:
            import ctypes
            ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 9)
        except Exception:       # noqa
            pass
    return {"preexec_fn": hazirla}


def _windows_job():
    """KILL_ON_JOB_CLOSE job nesnesi: uygulama ölünce ffmpeg'ler de ölür."""
    global _JOB
    if _JOB is None:
        try:
            import ctypes
            from ctypes import wintypes
            k = ctypes.windll.kernel32
            k.CreateJobObjectW.restype = wintypes.HANDLE

            class _Temel(ctypes.Structure):
                _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", wintypes.DWORD), ("c", ctypes.c_size_t),
                            ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD),
                            ("h", wintypes.DWORD)]

            class _Sinir(ctypes.Structure):
                _fields_ = [("temel", _Temel), ("io", ctypes.c_uint64 * 6), ("i", ctypes.c_size_t), ("j", ctypes.c_size_t),
                            ("k", ctypes.c_size_t), ("l", ctypes.c_size_t)]
            h = k.CreateJobObjectW(None, None)
            b = _Sinir()
            b.temel.flags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k.SetInformationJobObject(h, 9, ctypes.byref(b), ctypes.sizeof(b))
            _JOB = h or False
        except Exception:       # noqa
            _JOB = False
    return _JOB


def _surec_kaydet(p):
    """Windows: süreci job'a bağlar. Her yerde: atexit/finally ile öldürülebilsin diye kaydeder."""
    with _CANLI_KILIT:
        _CANLI.add(p)
    if os.name == "nt":
        try:
            import ctypes
            j = _windows_job()
            if j:
                ctypes.windll.kernel32.AssignProcessToJobObject(j, int(p._handle))
        except Exception:       # noqa
            pass


def _surec_birak(p):
    with _CANLI_KILIT:
        _CANLI.discard(p)


def _hepsini_oldur():
    with _CANLI_KILIT:
        liste = list(_CANLI)
    for p in liste:
        try:
            if p.poll() is None:
                p.kill()
        except Exception:       # noqa
            pass


import atexit
atexit.register(_hepsini_oldur)


def _popen(cmd, **kw):
    """Süreç açar: Linux'ta PDEATHSIG, Windows'ta job nesnesi, her yerde atexit kaydı."""
    if os.name != "nt":
        kw = {**_linux_olum_ayari(), **kw}
    p = subprocess.Popen(cmd, **kw)
    _surec_kaydet(p)
    return p


def ffprobe_json(yol):
    r = calistir(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_format", "-show_streams", "-of", "json", str(yol)])
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe hata: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def _fps(s):
    for k in ("avg_frame_rate", "r_frame_rate"):
        try:
            f = Fraction(s.get(k) or "0")
            if f > 0:
                return f
        except (ValueError, ZeroDivisionError):
            pass
    return Fraction(30)


def guvenli_dosya_mi(yol):
    """Sembolik bağ veya düzenli dosya olmayanı reddeder."""
    p = Path(yol)
    if p.is_symlink():
        raise RuntimeError(f"{p.name} sembolik bağ; güvenlik için reddedildi")
    if not p.is_file():
        raise RuntimeError(f"{p.name} düzenli dosya değil")
    return True


def kesit_bilgisi(yol):
    """ffprobe: süre, çözünürlük, fps, codec'ler."""
    guvenli_dosya_mi(yol)
    j = ffprobe_json(yol)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    sure = float(j["format"].get("duration") or (v or {}).get("duration") or 0)
    b = {"yol": str(yol), "sure_sn": round(sure, 3), "boyut_bayt": int(j["format"].get("size") or 0),
         "kapsayici": j["format"].get("format_name"), "video": None, "ses": None}
    if v:
        f = _fps(v)
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(sd["rotation"])
        gen, yuk = int(v["width"]), int(v["height"])
        if abs(rot) % 180 == 90:
            gen, yuk = yuk, gen
        b["video"] = {"codec": v.get("codec_name"), "genislik": gen, "yukseklik": yuk,
                      "fps": float(f), "fps_kesir": f"{f.numerator}/{f.denominator}",
                      "dikey": yuk > gen, "pix_fmt": v.get("pix_fmt"),
                      "bit_hizi": int(v.get("bit_rate") or 0)}
    if a:
        b["ses"] = {"codec": a.get("codec_name"), "kanal": int(a.get("channels") or 0),
                    "ornekleme": int(a.get("sample_rate") or 0), "bit_hizi": int(a.get("bit_rate") or 0)}
    return b


def mp4_mu_gecerli(yol, min_sure=0.2):
    """ffprobe ile okunabilir mi + tüm akışlar çözülebiliyor mu (hızlı bütünlük)."""
    try:
        p = Path(yol)
        if not p.is_file() or p.stat().st_size < 1000:
            return False
        b = kesit_bilgisi(p)
        if not b["video"] or b["sure_sn"] < min_sure:
            return False
        r = calistir(["ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-threads", "2", "-i", str(p), "-f", "null", "-"], timeout=300)
        return r.returncode == 0 and not r.stderr.strip()
    except Exception:
        return False


RSS_LIMIT_MB = int(os.environ.get("OLAYANI_MEDYA_RSS_MB", "1536"))   # medya ffmpeg süreci başına bellek tavanı
DURDUR_BOS_MB = int(os.environ.get("OLAYANI_MEDYA_DURDUR_MB", "500"))    # bilgisayarda bu kadar boş bellek kalınca ffmpeg durdurulur, sonra yeniden denenir
_ONCE = None


def _bellek_tukendi():
    from .. import sistem
    b = sistem.bos_bellek_mb()
    return b is not None and b < DURDUR_BOS_MB


def oncelik_oneki():
    """Düşük öncelik komut öneki (Linux: nice 15 + disk idle, varsa; Windows: [] — creationflags ayrı)."""
    global _ONCE
    if _ONCE is None:
        from .. import sistem
        _ONCE = sistem.agir_is_oneki(15)        # bellek biterse çekirdek önce bunu kapatır, masaüstünü değil
    return list(_ONCE)


def _rss_mb(pid):
    """Sürecin ve çocuklarının RSS toplamı (MB)."""
    from .. import sistem
    return sistem.surec_rss_mb(pid, cocuklarla=True)


class Sonuc:
    def __init__(self, returncode, stdout, stderr, bellek=False):
        self.returncode, self.stdout, self.stderr, self.bellek = returncode, stdout, stderr, bellek


VARSAYILAN_SURE_SN = int(os.environ.get("OLAYANI_MEDYA_SURE_SN", "900"))     # calistir() için üst süre (kısa ffprobe/ffmpeg işleri)
DURAKLAMA_SN = int(os.environ.get("OLAYANI_MEDYA_DURAKLAMA_SN", "240"))   # ffmpeg_calistir: ilerleme bu kadar durursa öldür
UST_SURE_SN = int(os.environ.get("OLAYANI_MEDYA_UST_SURE_SN", "5400"))     # ffmpeg_calistir mutlak üst sınır


def calistir(komut, timeout=None, rss_mb=None, ikili=False):
    """Düşük öncelikli, bellek izlemeli subprocess.run benzeri (ffmpeg/ffprobe). RSS tavanı aşılırsa süreç öldürülür
    (sonuc.bellek=True, returncode=-9). Süre aşımı (varsayılan VARSAYILAN_SURE_SN) -> subprocess.TimeoutExpired."""
    limit = rss_mb or RSS_LIMIT_MB
    if timeout is None:
        timeout = VARSAYILAN_SURE_SN
    ad = os.path.basename(str(komut[0]))
    cmd = oncelik_oneki() + [str(x) for x in komut]
    p = _popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **({} if ikili else {"text": True, "errors": "replace"}))
    out, err, durum = [], [], {"bellek": False, "dur": False}

    def izle():
        while not durum["dur"] and p.poll() is None:
            r = _rss_mb(p.pid)
            if r > limit or _bellek_tukendi():
                durum["bellek"] = True
                p.kill()
                neden = f"RSS {r:.0f} MB > {limit} MB" if r > limit else f"bilgisayarda boş bellek < {DURDUR_BOS_MB} MB (süreç {r:.0f} MB)"
                log(f"hata: bellek — {ad} {neden}, öldürüldü")
                return
            time.sleep(0.4)
    ths = [threading.Thread(target=izle, daemon=True),
           threading.Thread(target=lambda: out.append(p.stdout.read()), daemon=True),
           threading.Thread(target=lambda: err.append(p.stderr.read()), daemon=True)]
    for t in ths:
        t.start()
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        durum["dur"] = True
        _surec_birak(p)
        log(f"hata: süre aşımı ({timeout} sn) — {ad} öldürüldü")
        raise
    except BaseException:
        p.kill()
        durum["dur"] = True
        _surec_birak(p)
        raise
    for t in ths[1:]:
        t.join(3)
    durum["dur"] = True
    if durum["bellek"]:
        ths[0].join(3)          # öldürme nedeni, sonuç dönmeden günlüğe yazılmış olsun
    _surec_birak(p)
    return Sonuc(p.returncode, (b"" if ikili else "").join(out), (b"" if ikili else "").join(err), durum["bellek"])


_NVENC = None


def nvenc_var_mi():
    """h264_nvenc kodlayıcı derlenmiş ve gerçekten açılabiliyor mu (bir kez denenir)."""
    global _NVENC
    if _NVENC is None and os.environ.get("OLAYANI_NVENC") == "0":
        _NVENC = False
    if _NVENC is None:
        try:
            r = calistir(["ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2",
                          "-frames:v", "3", "-c:v", "h264_nvenc", "-f", "null", "-"], timeout=30, rss_mb=3000)
            _NVENC = r.returncode == 0
        except Exception:
            _NVENC = False
        log(f"nvenc {'kullanılabilir' if _NVENC else 'YOK, libx264'}")
    return _NVENC


def video_kodlayici(crf=17, preset="veryfast", nvenc=True):
    """Kodlama argümanları. NVENC varsa görsel kayıpsıza yakın; yoksa libx264 CRF."""
    if nvenc and nvenc_var_mi():
        return ["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", str(min(19, int(crf) + 2)), "-b:v", "0",
                "-spatial-aq", "1", "-profile:v", "high", "-threads", "2"]
    return ["-c:v", "libx264", "-crf", str(crf), "-preset", preset, "-threads", "4"]


def kodla_calistir(yap, ad, sure=None, ilerle=None):
    """yap(nvenc: bool) -> ffmpeg_calistir args. NVENC patlarsa bir kez libx264'e düşer."""
    if nvenc_var_mi():
        try:
            return ffmpeg_calistir(yap(True), ad, sure, ilerle)
        except RuntimeError as e:
            if "bellek" in str(e):
                raise
            log(f"[{ad}] NVENC başarısız, libx264'e düşülüyor: {e}")
    return ffmpeg_calistir(yap(False), ad, sure, ilerle)


def ffmpeg_calistir(args, ad, toplam_sn=None, ilerle=None):
    """ffmpeg'i çalıştırır; çıktıyı logs/medya.log'a yazar. ilerle(yuzde 0-100)."""
    girdi = []
    for x in args:  # her giriş için yalnızca yerel dosya protokolü
        if x == "-i":
            girdi += ["-protocol_whitelist", "file"]
        girdi.append(str(x))
    komut = oncelik_oneki() + ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"] + girdi
    log(f"[{ad}] " + " ".join(komut))
    t0 = time.time()
    p = _popen(komut, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", bufsize=1, **oturum_ayari())
    durum = {"bellek": False, "dur": False, "tepe": 0.0, "takildi": None, "ilerleme": time.time(), "son": None}
    iptal_bitti = threading.Event()
    if getattr(_IPTAL, "o", None) is not None:
        _iptal_bekci(p, iptal_bitti)

    def izle():
        while not durum["dur"] and p.poll() is None:
            r = _rss_mb(p.pid)
            durum["tepe"] = max(durum["tepe"], r)
            if r > RSS_LIMIT_MB or _bellek_tukendi():
                durum["bellek"] = True
                p.kill()
                return
            gecen = time.time() - t0
            if gecen > UST_SURE_SN or time.time() - durum["ilerleme"] > DURAKLAMA_SN:
                durum["takildi"] = f"{gecen:.0f} sn (son ilerleme {time.time() - durum['ilerleme']:.0f} sn önce)"
                p.kill()
                return
            time.sleep(0.3)
    threading.Thread(target=izle, daemon=True).start()
    hata = []
    th = threading.Thread(target=lambda: hata.extend(p.stderr.readlines()), daemon=True)
    th.start()
    for satir in p.stdout:
        if satir.startswith(("out_time_us=", "frame=")):
            if satir != durum["son"]:
                durum["ilerleme"] = time.time()      # ilerleme sürüyor
            durum["son"] = satir
        elif satir.startswith("progress=end"):
            durum["ilerleme"] = time.time()
        if satir.startswith("out_time_us=") and toplam_sn and ilerle:
            try:
                ilerle(min(99, int(int(satir.split("=")[1]) / 1e6 / toplam_sn * 100)))
            except ValueError:
                pass
    p.wait()
    durum["dur"] = True
    _surec_birak(p)
    iptal_bitti.set()
    th.join(2)
    iptal_kontrol()
    if hata:
        log(f"[{ad}] ffmpeg: " + " | ".join(h.strip() for h in hata[-15:]))
    log(f"[{ad}] bitti kod={p.returncode} {time.time()-t0:.1f}s tepe_rss={durum['tepe']:.0f}MB")
    if durum["takildi"]:
        log(f"[{ad}] hata: takıldı/süre aşımı, öldürüldü — {durum['takildi']}")
        raise RuntimeError(f"hata: takıldı ({ad}) ffmpeg {durum['takildi']} sonra öldürüldü")
    if durum["bellek"]:
        log(f"[{ad}] hata: bellek (RSS > {RSS_LIMIT_MB} MB ya da boş bellek < {DURDUR_BOS_MB} MB, öldürüldü)")
        raise RuntimeError(f"hata: bellek ({ad}) yetersiz")
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg ({ad}) hata kodu {p.returncode}: " + " ".join(h.strip() for h in hata[-3:])[:300])
