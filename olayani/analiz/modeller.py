"""Yerel model/araç kurulumu: kaldığı yerden devam eden (HTTP Range), hız sınırlı, kesit indirirken duraklayan indirici.
Hedef: data/modeller/ (git dışı). İki kez çalıştırınca hiçbir şey yeniden inmez (.tamam işareti, ağ yok).
Proxy: olayani.ag.proxy_adresi() (config.yaml ag:). Düşük öncelik: düşük öncelik (dusuk_oncelik)."""
import hashlib
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

from .. import ag, sistem
from ..kick_api import KOK, ayar_oku

log_ = logging.getLogger("modeller")
HF = "https://huggingface.co"
LLAMA_SURUM = "b12738"
_LLAMA_TABAN = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_SURUM}/"
LLAMA_WIN = (_LLAMA_TABAN + f"llama-{LLAMA_SURUM}-bin-win-vulkan-x64.zip", 39109411,
             "63db8a875d2e15114255061e4d758a27d706ef8c1449f9780d9f52495cd52405")
LLAMA_LINUX = (_LLAMA_TABAN + f"llama-{LLAMA_SURUM}-bin-ubuntu-vulkan-x64.tar.gz", 37116706,
               "9f1903a47cad278ed1d52c601ce781ac75dcbea3a85de2fa1453561f6449e082")
LLAMA_URL = (LLAMA_WIN if sys.platform.startswith("win") else LLAMA_LINUX)[0]
LLAMA_ARSIV_UZANTI = ".zip" if sys.platform.startswith("win") else ".tar.gz"

# ad -> [(url, hedef_göreli, boyut|None, sha256|None)]
_WH = "deepdml/faster-whisper-large-v3-turbo-ct2"
KAYNAKLAR = {
    "whisper": [(f"{HF}/{_WH}/resolve/main/{ad}", f"whisper-large-v3-turbo/{ad}", b, s) for ad, b, s in [
        ("config.json", 2263, None), ("preprocessor_config.json", 340, None), ("tokenizer.json", 2710337, None),
        ("vocabulary.json", 1068114, None),
        ("model.bin", 1617884929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da")]],
    "gemma": [(f"{HF}/bartowski/google_gemma-3-4b-it-GGUF/resolve/main/google_gemma-3-4b-it-Q4_K_M.gguf",
               "gemma-3-4b-it/google_gemma-3-4b-it-Q4_K_M.gguf", 2489758112,
               "4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94")],
    "gemma_gorsel": [(f"{HF}/ggml-org/gemma-3-4b-it-GGUF/resolve/main/mmproj-model-f16.gguf",
                      "gemma-3-4b-it/mmproj-model-f16.gguf", 851251104,
                      "8c0fb064b019a6972856aaae2c7e4792858af3ca4561be2dbf649123ba6c40cb")],
    "llama_cpp": [((LLAMA_WIN if sys.platform.startswith("win") else LLAMA_LINUX)[0], f"llama.cpp/llama-{LLAMA_SURUM}-vulkan{LLAMA_ARSIV_UZANTI}",
                   (LLAMA_WIN if sys.platform.startswith("win") else LLAMA_LINUX)[1], (LLAMA_WIN if sys.platform.startswith("win") else LLAMA_LINUX)[2])],
}
PIP_WHISPER = ["faster-whisper"]
PIP_CUDA = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12"]
PIP_PAKETLER = PIP_WHISPER + PIP_CUDA
VARSAYILAN = {"dizin": "data/modeller", "indirme_hiz_kbs": 600, "kesitte_duraklat": True}


class IndirmeHatasi(Exception):
    pass


class IndirmeIptal(IndirmeHatasi):
    """Kullanıcı kurulumu durdurdu; yarım dosya (.part) kalır, sonraki açılışta kaldığı yerden sürer."""


_iptal = threading.Event()


def iptal_et():
    """Süren bütün indirmeleri (en geç ~1 sn içinde) durdurur."""
    _iptal.set()


def iptal_sifirla():
    _iptal.clear()


def _iptal_kontrol():
    if _iptal.is_set():
        raise IndirmeIptal("İndirme durduruldu.")


def _bekle(sn):
    """sn kadar bekler; iptal gelirse hemen çıkar."""
    bitis = time.monotonic() + sn
    while time.monotonic() < bitis:
        _iptal_kontrol()
        time.sleep(min(1.0, max(0.0, bitis - time.monotonic())))


def ayar():
    a = dict(VARSAYILAN)
    try:
        a.update((ayar_oku().get("analiz") or {}).get("modeller") or {})
    except Exception:
        pass
    return a


def dizin():
    d = Path(ayar()["dizin"])
    return d if d.is_absolute() else KOK / d


def dusuk_oncelik():
    """Bu süreci düşük öncelikli (nice 19 + disk idle; Windows BELOW_NORMAL) yapar."""
    from .. import sistem
    sistem.surec_dusur(19)


def kesit_indiriyor_mu():
    """Kesit motorunda aktif indirme var mı (motor durum dosyası; okunamazsa False)."""
    try:
        from ..kesit.api import motor_durumu
        a = motor_durumu().aktif_is or {}
        return a.get("tur") == "kesit" and bool(a)
    except Exception:
        return False


def _oturum():
    s = requests.Session()
    s.trust_env = False
    p = ag.proxy_adresi()
    if p:
        s.proxies = {"http": p, "https": p}
    return s


def sha256_dosya(yol, blok=1 << 20):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        while b := f.read(blok):
            h.update(b)
            time.sleep(0)   # düşük öncelikli süreç; ayrıca bekleme gerekmez
    return h.hexdigest()


def _isaret(hedef):
    return Path(str(hedef) + ".tamam")


def tamam_mi(hedef, boyut=None):
    hedef = Path(hedef)
    try:
        d = json.loads(_isaret(hedef).read_text())
        return hedef.stat().st_size == d["boyut"] and (boyut is None or d["boyut"] == boyut)
    except (OSError, ValueError, KeyError):
        return False


def indir(url, hedef, boyut=None, sha256=None, hiz_bps=None, duraklat=None, log=lambda m: None, deneme=60, oturum=None, ilerleme=None, ag_deneme=None):
    """Kaldığı yerden indirir. -> 'atlandi' (zaten tamdı) | 'indi'. duraklat() True iken bağlantı kapatılıp beklenir, sonra Range ile sürer.
    ilerleme(indirilen, toplam, asama) asama: 'indiriyor' | 'dogrulaniyor' (en çok ~2,5 kez/sn). ag_deneme: ilerleme olmadan üst üste bu kadar ağ hatasında
    IndirmeHatasi (artan bekleme 3-6-12-24-30 sn; None = bağlantı gelene dek sürer). iptal_et() çağrılırsa IndirmeIptal."""
    hedef = Path(hedef)
    if tamam_mi(hedef, boyut):
        return "atlandi"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    part = Path(str(hedef) + ".part")
    hiz = hiz_bps or ayar()["indirme_hiz_kbs"] * 1024
    toplam = boyut
    hata = None
    n = -1
    temiz_dongu = 0                       # hatasız ama bitmeyen turlar (ağ hataları sayılmaz: bağlantı gelene dek sürer)
    ardisik = 0                           # ilerleme olmadan üst üste ağ hatası
    son_bildir = 0.0
    while True:
        _iptal_kontrol()
        n += 1
        if temiz_dongu > deneme:
            raise IndirmeHatasi(f"{hedef.name}: indirme tamamlanamadı ({hata})")
        s = oturum or _oturum()           # her denemede ağ çıkışı yeniden seçilir (olayani.ag)
        ofset = part.stat().st_size if part.exists() else 0
        if toplam and ofset > toplam:                                  # bozuk artık: baştan
            part.unlink()
            ofset = 0
        if not (toplam and ofset == toplam):
            while duraklat and duraklat():
                _bekle(3)
            try:
                with s.get(url, headers={"Range": f"bytes={ofset}-"} if ofset else {}, stream=True, timeout=(30, 60)) as r:
                    if r.status_code == 416:                           # istenen başlangıç dosya sonunu aşıyor
                        if toplam is None:
                            part.unlink(missing_ok=True)
                            continue
                    else:
                        r.raise_for_status()
                        if ofset and r.status_code == 200:             # sunucu Range'i yok saydı: baştan
                            ofset = 0
                        cr = r.headers.get("Content-Range", "")
                        if "/" in cr and cr.rsplit("/", 1)[1].isdigit():
                            toplam = int(cr.rsplit("/", 1)[1])
                        elif r.status_code == 200 and r.headers.get("Content-Length", "").isdigit():
                            toplam = int(r.headers["Content-Length"])
                        t0, gonderilen, son_kontrol = time.monotonic(), 0, time.monotonic()
                        with open(part, "r+b" if ofset and part.exists() else "wb") as f:
                            f.seek(ofset)
                            f.truncate(ofset)
                            for parca in r.iter_content(65536):
                                f.write(parca)
                                gonderilen += len(parca)
                                ardisik = 0
                                if _iptal.is_set():
                                    raise IndirmeIptal("İndirme durduruldu.")
                                if ilerleme and time.monotonic() - son_bildir > 0.4:
                                    son_bildir = time.monotonic()
                                    ilerleme(ofset + gonderilen, toplam or 0, "indiriyor")
                                bekle = gonderilen / hiz - (time.monotonic() - t0)
                                if bekle > 0:
                                    time.sleep(bekle)
                                if duraklat and time.monotonic() - son_kontrol > 2:
                                    son_kontrol = time.monotonic()
                                    if duraklat():
                                        log(f"duraklatıldı (kesit indiriliyor): {hedef.name} @ {f.tell()}")
                                        break
            except (requests.RequestException, OSError) as e:
                hata = e
                ardisik += 1
                ag.tazele()
                bekle = min(30, 3 * 2 ** (ardisik - 1))
                log_.warning("indirme bağlantı hatası %s (%s) deneme %s/%s: %s", hedef.name, type(e).__name__, ardisik, ag_deneme or "-", str(e)[:160])
                if ag_deneme and ardisik > ag_deneme:
                    raise IndirmeHatasi(f"{hedef.name}: internet bağlantısı koptu, {ag_deneme} denemede de bağlanılamadı ({type(e).__name__})") from e
                log(f"Bağlantı koptu; {bekle} sn sonra kaldığı yerden sürecek" + (f" ({ardisik}/{ag_deneme})" if ag_deneme else ""))
                _bekle(bekle)
                continue
        temiz_dongu += 1
        if toplam and part.exists() and part.stat().st_size == toplam:
            break
    if boyut and part.stat().st_size != boyut:
        part.unlink()
        raise IndirmeHatasi(f"{hedef.name}: boyut uyuşmuyor ({boyut} bekleniyordu)")
    if ilerleme:
        ilerleme(part.stat().st_size, part.stat().st_size, "dogrulaniyor")
    sha = sha256_dosya(part) if sha256 else None
    if sha256 and sha != sha256:
        part.unlink()
        log_.warning("sha256 uyuşmuyor: %s", hedef.name)
        raise IndirmeHatasi(f"{hedef.name}: sha256 uyuşmuyor")
    part.replace(hedef)
    _isaret(hedef).write_text(json.dumps({"boyut": hedef.stat().st_size, "sha256": sha, "zaman": time.time()}))
    return "indi"


def kaynak_indir(ad, log=print, ilerleme=None, **kw):
    """KAYNAKLAR[ad] dosyalarını data/modeller altına indirir. -> {dosya: 'indi'|'atlandi'}
    ilerleme(indirilen, toplam, asama): öğenin bütün dosyaları üzerinden toplam bayt."""
    d = dizin()
    dur = kw.pop("duraklat", None) or (kesit_indiriyor_mu if ayar()["kesitte_duraklat"] else None)
    ogeler = KAYNAKLAR[ad]
    toplam = sum(b or 0 for _u, _r, b, _s in ogeler)
    sonuc, taban = {}, 0
    for url, rel, b, s in ogeler:
        cb = (lambda i, t, a, taban=taban: ilerleme(taban + i, max(toplam, taban + (t or 0)), a)) if ilerleme else None
        sonuc[rel] = indir(url, d / rel, b, s, duraklat=dur, log=log, ilerleme=cb, **kw)
        taban += b or ((d / rel).stat().st_size if (d / rel).exists() else 0)
    return sonuc


GEMMA_DOSYALARI = {"gemma3": ("gemma-3-4b-it", "google_gemma-3-4b-it-Q4_K_M.gguf", "mmproj-model-f16.gguf"),
                   "gemma4": ("gemma-4-e4b-it-qat", "gemma-4-E4B_q4_0-it.gguf", "gemma-4-E4B-it-mmproj.gguf")}


def gemma_modeli():
    """config analiz.llm.model: gemma3 (varsayılan) | gemma4."""
    try:
        from ..kick_api import ayar_oku
        m = str(((ayar_oku().get("analiz") or {}).get("llm") or {}).get("model") or "gemma3").lower()
    except Exception:
        m = "gemma3"
    return m if m in GEMMA_DOSYALARI else "gemma3"


def yol(ad, model=None):
    """Hazır modelin yolu: whisper -> klasör; gemma -> .gguf; llama_cpp -> llama-cli/llama-server klasörü. Yoksa None."""
    d = dizin()
    if ad == "whisper":
        p = d / "whisper-large-v3-turbo"
        return p if tamam_mi(p / "model.bin") else None
    if ad == "gemma":
        m = model or gemma_modeli()
        p = d / GEMMA_DOSYALARI[m][0] / GEMMA_DOSYALARI[m][1]
        return p if (p.is_file() if m == "gemma4" else tamam_mi(p)) else None
    if ad == "gemma_gorsel":
        m = model or gemma_modeli()
        p = d / GEMMA_DOSYALARI[m][0] / GEMMA_DOSYALARI[m][2]
        return p if (p.is_file() if m == "gemma4" else tamam_mi(p)) else None
    if ad == "llama_cpp":
        for p in (d / "llama.cpp" / "bin").glob("**/llama-server.exe" if sys.platform.startswith("win") else "**/llama-server"):
            return p.parent
        return None


def _zip_guvenli_ac(arsiv, hedef):
    """Yol kaçağı denetimli zip açma: mutlak yol, '..' ya da sürücü harfi içeren üye varsa hiçbir şey açılmaz."""
    import zipfile
    hedef = Path(hedef).resolve()
    with zipfile.ZipFile(arsiv) as z:
        for ad in z.namelist():
            if ad.startswith(("/", "\\")) or ".." in Path(ad.replace("\\", "/")).parts or (len(ad) > 1 and ad[1] == ":"):
                raise IndirmeHatasi("Arşiv güvenli değil (yol kaçağı).")
            if hedef not in (hedef / ad).resolve().parents and (hedef / ad).resolve() != hedef:
                raise IndirmeHatasi("Arşiv güvenli değil (yol kaçağı).")
        z.extractall(hedef)


def llama_ac():
    """llama.cpp arşivi (Linux tar.gz / Windows zip) -> data/modeller/llama.cpp/bin (bir kez)."""
    d = dizin() / "llama.cpp"
    arsiv = d / f"llama-{LLAMA_SURUM}-vulkan{LLAMA_ARSIV_UZANTI}"
    hedef = d / "bin"
    if yol("llama_cpp") or not arsiv.exists():
        return
    hedef.mkdir(exist_ok=True)
    if arsiv.suffix == ".zip":
        _zip_guvenli_ac(arsiv, hedef)
    else:
        subprocess.run(["tar", "-xzf", str(arsiv), "-C", str(hedef)], check=True)


def pip_ortami():
    """pip/alt süreçler için ortam: eski proxy değişkenleri temizlenir, seçili çıkış (olayani.ag) varsa eklenir."""
    env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")}
    p = ag.proxy_adresi()
    if p:
        env["https_proxy"] = env["http_proxy"] = p
    return env


def pip_kur(log=print, paketler=None, ilerleme=None, ag_deneme=None):
    """paketler (varsayılan PIP_PAKETLER) .venv'e: tekerlekler önce kendi indiricimizle (devam+hız sınırı), sonra pip --no-index. Kuruluysa atlar.
    ilerleme(indirilen, toplam, asama): tekerlek sayısı üzerinden 0-1000 ölçeği."""
    if sistem.paketli_mi():                 # Windows exe: paketler exe'nin içinde, pip yok
        return "atlandi"
    paketler = list(paketler or PIP_PAKETLER)
    py = sys.executable
    moduller = {"faster-whisper": "faster_whisper, ctranslate2", "nvidia-cublas-cu12": "nvidia.cublas", "nvidia-cudnn-cu12": "nvidia.cudnn"}
    kontrol = subprocess.run([py, "-c", "import " + ", ".join(moduller[p] for p in paketler)], capture_output=True)
    if kontrol.returncode == 0:
        return "atlandi"
    tk = dizin() / "tekerlekler"
    tk.mkdir(parents=True, exist_ok=True)
    rapor = tk / ("rapor.json" if paketler == PIP_PAKETLER else "rapor_" + hashlib.sha1(" ".join(paketler).encode()).hexdigest()[:8] + ".json")
    env = pip_ortami()
    if not rapor.exists():
        _iptal_kontrol()
        try:
            r = subprocess.run([py, "-m", "pip", "install", "--dry-run", "--quiet", "--report", str(rapor), "--only-binary=:all:", *paketler],
                               env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired as e:
            raise IndirmeHatasi("Python paket listesi 5 dakikada alınamadı (internet çok yavaş ya da kopuk)") from e
        if not rapor.exists():
            raise IndirmeHatasi("pip çözümlemesi başarısız: " + r.stderr[-300:])
    duraklat = kesit_indiriyor_mu if ayar()["kesitte_duraklat"] else None
    liste = json.loads(rapor.read_text())["install"]
    for i_, i in enumerate(liste):
        di = i["download_info"]
        cb = (lambda g, t, a, i_=i_: ilerleme(int(1000 * (i_ + (g / t if t else 0)) / len(liste)), 1000, a)) if ilerleme else None
        indir(di["url"], tk / di["url"].rsplit("/", 1)[1], None, di["archive_info"]["hashes"]["sha256"], duraklat=duraklat, log=log, ilerleme=cb, ag_deneme=ag_deneme)
    _iptal_kontrol()
    r = subprocess.run([py, "-m", "pip", "install", "--quiet", "--no-index", "--find-links", str(tk), *paketler], env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise IndirmeHatasi("pip kurulumu başarısız: " + r.stderr[-300:])
    import importlib
    importlib.invalidate_caches()
    return "kuruldu"


def hepsini_kur(log=print, pip=True, ogeler=("llama_cpp", "whisper", "gemma", "gemma_gorsel")):
    dusuk_oncelik()
    sonuc = {}
    if pip:
        sonuc["pip"] = pip_kur(log)
    for ad in ogeler:
        sonuc[ad] = kaynak_indir(ad, log=log)
    llama_ac()
    return sonuc


def durum():
    """-> {'pip': bool, 'whisper': bool, 'gemma': bool, 'llama_cpp': bool, 'dizin': str} (ağ yok)."""
    if sistem.paketli_mi():
        import importlib.util
        k = all(importlib.util.find_spec(a) for a in ("faster_whisper", "ctranslate2"))
    else:
        k = subprocess.run([sys.executable, "-c", "import faster_whisper, ctranslate2"], capture_output=True).returncode == 0
    return {"pip": k, "whisper": bool(yol("whisper")), "gemma": bool(yol("gemma")), "gemma_gorsel": bool(yol("gemma_gorsel")), "llama_cpp": bool(yol("llama_cpp")),
            "dizin": str(dizin())}
