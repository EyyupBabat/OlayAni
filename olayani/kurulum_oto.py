"""Otomatik kurulum: programın ihtiyaç duyduğu her parçayı denetler, eksikse kendiliğinden indirip kurar (Windows + Linux).

durum() -> [{'kod','ad','aciklama','tamam','tur'}]   (ağsız, hızlı)   tur: 'arac' (kendiliğinden) | 'sistem' (parola sorar) | 'model' (büyük, arka planda)
kur(kod, ilerleme=None) -> {'ok','neden'}            (bloklar; ilerleme(yuzde:int, metin:str))
Araçlar <veri>/araclar klasörüne iner; GitHub'ın verdiği sha256 tutmazsa kurulmaz. Sistem paketi yalnız kullanıcı düğmeye basıp parolasını yazınca kurulur."""
import ctypes.util
import logging
import os
import platform
import re
import shutil
import subprocess
import tarfile
import time

from . import ag, sistem

log = logging.getLogger("kurulum")
BTBN = ("BtbN/FFmpeg-Builds", "tags/latest", r"ffmpeg-master-latest-linux{}-gpl\.tar\.xz")
CLOUDFLARED = ("cloudflare/cloudflared", "latest", r"cloudflared-linux-{}")
# Sihirbazın indirme sırası (kullanıcı kararı): önce yapay zekâ yorumcusu, sonra konuşma tanıma, llama.cpp, (NVIDIA varsa) CUDA, sonra araçlar.
SIRA = ["gemma", "whisper", "llama_cpp", "cuda", "ffmpeg", "ytdlp", "tailscale", "cloudflared", "sistem", "gemma_gorsel"]
MODELLER = {"gemma": ("Yapay zekâ yorumcusu (Gemma)", "gemma"), "whisper": ("Konuşma tanıma modeli (Whisper)", "whisper"),
            "llama_cpp": ("Yapay zekâ çalıştırıcısı (llama.cpp)", "llama_cpp"), "gemma_gorsel": ("Görüntü anlama modeli (Gemma)", "gemma_gorsel")}
AG_DENEME = 10        # ilerleme olmadan üst üste bu kadar ağ hatasından sonra o deneme "başarısız" sayılır (sihirbaz kendisi yeniden dener)


def klasor():
    return sistem.klasor_hazirla(sistem.veri_klasoru() / "araclar")


def _mimari():
    return {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower(), "")


def _kutuphane(ad):
    return bool(ctypes.util.find_library(ad))


def _modul(ad):
    import importlib.util
    try:
        importlib.invalidate_caches()
        return importlib.util.find_spec(ad) is not None
    except (ImportError, ValueError):
        return False


def _os_kimlik():
    d = {}
    try:
        for s in open("/etc/os-release", encoding="utf-8"):
            if "=" in s:
                k, v = s.rstrip("\n").split("=", 1)
                d[k] = v.strip('"')
    except OSError:
        pass
    return f" {d.get('ID', '')} {d.get('ID_LIKE', '')} "


def sistem_paketi_komutu():
    """Eksik sistem kütüphaneleri için dağıtıma göre komut (liste, sudo'suz); bilinmiyorsa []."""
    k = _os_kimlik()
    if " arch " in k or " manjaro " in k or " endeavouros " in k:
        return ["pacman", "-S", "--needed", "--noconfirm", "mpv", "pango"]
    if " debian " in k or " ubuntu " in k:
        return ["apt-get", "install", "-y", "libmpv2", "libpango-1.0-0", "libpangoft2-1.0-0", "libegl1", "libxkbcommon-x11-0"]
    if " fedora " in k or " rhel " in k:
        return ["dnf", "install", "-y", "mpv-libs", "pango", "libxkbcommon-x11"]
    return []


def _sistem_tamam():
    if sistem.WINDOWS:
        return bool(sistem.libmpv_klasoru())
    return _kutuphane("mpv") and _kutuphane("pango-1.0")


def _hiz_yazici(bildir, taban=0, aralik=100):
    """ilerleme(indirilen, toplam, asama) -> bildir(yuzde, '412 MB / 2,5 GB · yaklaşık 6 dk kaldı'). asama 'dogrulaniyor' -> 'Doğrulanıyor…'."""
    ornek = []

    def f(indirilen, toplam, asama="indiriyor"):
        if asama == "dogrulaniyor":
            bildir(taban + aralik, "Doğrulanıyor…")
            return
        y = taban + (aralik * indirilen / toplam if toplam else 0)
        t = time.monotonic()
        ornek.append((t, indirilen))
        while len(ornek) > 2 and t - ornek[0][0] > 20:
            ornek.pop(0)
        m = f"{_mb(indirilen)} / {_mb(toplam)}" if toplam else _mb(indirilen)
        (t0, b0) = ornek[0]
        if toplam and t - t0 > 2 and indirilen > b0:
            m += f" · yaklaşık {_sure((toplam - indirilen) / ((indirilen - b0) / (t - t0)))} kaldı"
        bildir(int(y), m)
    return f


def _mb(b):
    return (f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB").replace(".", ",")


def _sure(sn):
    sn = int(sn)
    if sn >= 3600:
        return f"{sn // 3600} sa {(sn % 3600) // 60} dk"
    return f"{max(1, sn // 60)} dk" if sn >= 90 else f"{max(5, sn)} sn"


def _pip_tamam(kod):
    if sistem.paketli_mi():
        return True
    return all(_modul(m) for m in (("faster_whisper", "ctranslate2") if kod == "whisper" else ("nvidia.cublas", "nvidia.cudnn")))


def durum():
    """SIRA düzeninde liste (indirme sırası). Ağsız, hızlı (NVIDIA kontrolü nvidia-smi çağırır; kart yoksa 'cuda' satırı çıkmaz)."""
    from .analiz import modeller as M
    from .tailscale import kur as ts
    d = {"ffmpeg": {"ad": "Video aracı (ffmpeg)", "aciklama": "Kesitleri hazırlar.", "tamam": bool(sistem.arac_bul("ffmpeg") and sistem.arac_bul("ffprobe")), "tur": "arac"},
         "ytdlp": {"ad": "Yayın indirici (yt-dlp)", "aciklama": "Kesitin videosunu alır.", "tamam": bool(sistem.arac_bul("yt-dlp") or _modul("yt_dlp")), "tur": "arac"},
         "tailscale": {"ad": "Sabit adres programı (Tailscale)", "aciklama": "Kick'in chat'i sana ulaştırması için sabit, sınırsız adres.", "tamam": ts.kurulu_mu(), "tur": "arac"},
         "cloudflared": {"ad": "Yedek bağlantı (cloudflared)", "aciklama": "Sabit adres kurulana kadar kullanılır.", "tamam": bool(sistem.arac_bul("cloudflared")), "tur": "arac"},
         "sistem": {"ad": "Canlı önizleme ve PDF kütüphaneleri", "aciklama": "Canlı görüntü ve rapor için.", "tamam": _sistem_tamam(), "tur": "sistem"}}
    for kod, (ad, _o) in MODELLER.items():
        bayt = sum((b or 0) for _u, _h, b, _s in M.KAYNAKLAR[kod])
        tamam = bool(M.yol(kod)) and (_pip_tamam("whisper") if kod == "whisper" else True)
        d[kod] = {"ad": ad, "aciklama": "~" + _mb(bayt), "tamam": tamam, "tur": "model", "bayt": bayt}
    if not sistem.paketli_mi() and (sistem.cuda_bilgi().get("adet") or 0) > 0:
        d["cuda"] = {"ad": "Ekran kartı hızlandırma (CUDA)", "aciklama": "Konuşma tanımayı hızlandırır (NVIDIA kartın var).", "tamam": _pip_tamam("cuda"), "tur": "model", "bayt": 1_000_000_000}
    return [{"kod": k, **d[k]} for k in SIRA if k in d]


def _github(depo, surum, desen, oturum):
    """-> (ad, adres, boyut, sha256): GitHub sürümündeki dosya. Özeti yoksa RuntimeError (doğrulanamayan dosya kurulmaz)."""
    r = oturum.get(f"https://api.github.com/repos/{depo}/releases/{surum}", timeout=20, headers={"User-Agent": "olayani"})
    r.raise_for_status()
    for a in r.json().get("assets") or []:
        if re.fullmatch(desen, a.get("name") or ""):
            oz = str(a.get("digest") or "")
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", oz):
                raise RuntimeError("dosyanın doğrulama özeti yok")
            return a["name"], a["browser_download_url"], a.get("size"), oz[7:]
    raise RuntimeError("indirilecek dosya bulunamadı")


def _indir(depo, surum, desen, oturum, bildir):
    from .analiz import modeller as M
    bildir(3, "Sürüm aranıyor")
    ad, url, boyut, sha = _github(depo, surum, desen, oturum)
    hedef = klasor() / (ad + ".indirilen")
    bildir(8, "İndiriliyor")
    M.indir(url, hedef, boyut, sha, hiz_bps=50 * 1024 * 1024, oturum=oturum, deneme=5, ag_deneme=AG_DENEME, log=lambda m: bildir(-1, m),
            ilerleme=_hiz_yazici(bildir, 8, 82))
    M._isaret(hedef).unlink(missing_ok=True)
    bildir(90, "Kuruluyor")
    return hedef


def _cloudflared(oturum, bildir):
    p = _indir(CLOUDFLARED[0], CLOUDFLARED[1], CLOUDFLARED[2].format(_mimari()), oturum, bildir)
    p.chmod(0o755)
    os.replace(p, klasor() / "cloudflared")


def _ffmpeg(oturum, bildir):
    p = _indir(BTBN[0], BTBN[1], BTBN[2].format({"amd64": "64", "arm64": "arm64"}[_mimari()]), oturum, bildir)
    try:
        bulunan = set()
        with tarfile.open(p) as t:
            for m in t:
                ad = os.path.basename(m.name)
                if m.isfile() and ad in ("ffmpeg", "ffprobe") and m.name.endswith("/bin/" + ad):
                    gecici = klasor() / (ad + ".yeni")
                    with t.extractfile(m) as k, open(gecici, "wb") as f:
                        shutil.copyfileobj(k, f)
                    gecici.chmod(0o755)
                    os.replace(gecici, klasor() / ad)
                    bulunan.add(ad)
        if bulunan != {"ffmpeg", "ffprobe"}:
            raise RuntimeError("arşivde ffmpeg yok")
    finally:
        p.unlink(missing_ok=True)


def _sistem(bildir):
    komut = sistem_paketi_komutu()
    pk = shutil.which("pkexec")
    if not komut or not pk:
        return {"ok": False, "neden": "Bu dağıtım için kendiliğinden kurulamıyor. Paket yöneticinden mpv ve pango'yu kur."}
    bildir(20, "Parola penceresinde onay ver")
    r = subprocess.run([pk, *komut], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, env=ag_ortami())
    if r.returncode in (126, 127):
        return {"ok": False, "neden": "Onay verilmedi. İstediğinde tekrar deneyebilirsin; program önizleme olmadan da çalışır."}
    return {"ok": r.returncode == 0, "neden": "" if r.returncode == 0 else "Paket kurulamadı: " + (r.stderr or r.stdout)[-160:].strip()}


def ag_ortami():
    from .analiz import modeller as M
    return M.pip_ortami()


def _neden(e):
    """Hatayı kullanıcının anlayacağı Türkçeye çevirir; (neden, yeniden_denenir_mi)."""
    from .analiz import modeller as M
    import requests
    if isinstance(e, M.IndirmeIptal):
        return "Kurulum durduruldu.", False
    if isinstance(e, (requests.RequestException, OSError)) or (isinstance(e, M.IndirmeHatasi) and ("bağlantı" in str(e) or "yavaş" in str(e))):
        return "İnternet koptu ya da çok yavaş. Bağlantını kontrol et; 'Tekrar dene' kaldığı yerden sürdürür.", True
    if isinstance(e, M.IndirmeHatasi) and "sha256" in str(e):
        return "İnen dosya bozuk çıktı; silinip yeniden indirilecek. 'Tekrar dene'ye bas.", True
    return f"Kurulamadı ({type(e).__name__}: {str(e)[:120]}). İnterneti denetleyip 'Tekrar dene'ye bas.", True


def kur(kod, ilerleme=None, oturum=None):
    """-> {'ok','neden','yeniden'(bool: kendiliğinden yeniden denemeye değer),'iptal'(bool)}"""
    bildir = ilerleme or (lambda y, m: None)
    try:
        if kod == "sistem":
            if sistem.WINDOWS:
                return {"ok": False, "neden": "Kurulum dosyası eksik görünüyor; OlayAni-Kurulum dosyasını yeniden çalıştır."}
            r = _sistem(bildir)
        elif kod == "tailscale":
            from . import servis_kurulum
            r = servis_kurulum.tailscale_kur(bildir)
        elif kod in MODELLER or kod == "cuda":
            from .analiz import modeller as M
            ym = lambda m: bildir(-1, str(m)[:90])
            if kod == "cuda":
                bildir(2, "Paketler aranıyor")
                M.pip_kur(ym, paketler=M.PIP_CUDA, ilerleme=lambda i, t, a: bildir(4 + int(92 * i / max(t, 1)), "Doğrulanıyor…" if a == "dogrulaniyor" else "Python parçaları iniyor (yaklaşık 1 GB)"), ag_deneme=AG_DENEME)
                ok = _pip_tamam("cuda")
            else:
                taban = 2
                if kod == "whisper":
                    bildir(2, "Python parçaları aranıyor")
                    M.pip_kur(ym, paketler=M.PIP_WHISPER, ilerleme=lambda i, t, a: bildir(2 + int(8 * i / max(t, 1)), "Python parçaları iniyor"), ag_deneme=AG_DENEME)
                    taban = 10
                bildir(taban, "İndirme başlıyor")
                M.kaynak_indir(MODELLER[kod][1], log=ym, ilerleme=_hiz_yazici(bildir, taban, 99 - taban), ag_deneme=AG_DENEME)
                if kod == "llama_cpp":
                    bildir(99, "Açılıyor")
                    M.llama_ac()
                ok = bool(M.yol(kod)) and (_pip_tamam("whisper") if kod == "whisper" else True)
            r = {"ok": ok, "neden": "" if ok else "İndi ama doğrulanamadı; 'Tekrar dene'ye bas.", "yeniden": not ok}
        elif sistem.WINDOWS:
            return {"ok": False, "neden": "Kurulum dosyası eksik görünüyor; OlayAni-Kurulum dosyasını yeniden çalıştır."}
        elif kod in ("ffmpeg", "cloudflared"):
            if not _mimari():
                raise RuntimeError("bu işlemci için hazır paket yok")
            (_ffmpeg if kod == "ffmpeg" else _cloudflared)(oturum or ag.oturum(), bildir)
            r = {"ok": True, "neden": ""}
        else:
            return {"ok": False, "neden": "Bu parça programla birlikte gelir; programı yeniden kur."}
    except Exception as e:       # noqa
        neden, yeniden = _neden(e)
        log.warning("otomatik kurulum %s: %s: %s", kod, type(e).__name__, e)
        return {"ok": False, "neden": neden, "yeniden": yeniden, "iptal": neden == "Kurulum durduruldu."}
    if r.get("ok"):
        bildir(100, "Hazır")
    return r
