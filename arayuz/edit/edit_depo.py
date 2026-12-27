"""Edit Konsolu veri katmanı: proje modeli sarmalayıcı (oku/kaydet/taslak), geri al/yinele, arka plan işleri
(kare şeridi, ses dalgası, render). Arayüz bu sınıf dışında diske ve ffmpeg'e dokunmaz.

Proje değiştirme yolları:
  uygula(ad, fn, anahtar=None)  fn(proje) projeyi yerinde değiştirir -> tek geri alınabilir adım (anahtar aynıysa art arda yazma birleşir)
  surukle_basla() -> anlık görüntü; gecici(fn) canlı değiştirir (adım eklemez); surukle_bitir(ad, goruntu) -> tek adım
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from array import array
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QImage

from arayuz.edit.komutlar import KomutYigini
from arayuz.ortak import tema as T
from arayuz.ortak.ikon import piksel
from olayani.medya import edit_proje as ep

log = logging.getLogger("olayani.arayuz.edit")
IKON_KLASORU = Path(__file__).with_name("ikonlar")
from olayani import sistem as _sis

ASAGI = _sis.dusuk_oncelik_oneki(15)          # Linux nice+ionice; Windows [] (bayrak: _BAYRAK)
_BAYRAK = _sis.dusuk_oncelik_bayragi()        # Windows BELOW_NORMAL+NO_WINDOW; Linux 0


def _ff(ad="ffmpeg"):
    return _sis.arac_bul(ad) or ad
OTOMATIK_KAYIT_SN = 30
KARE_ADIMLARI = (0.5, 1.0, 2.0, 5.0)
KARE_YUKSEKLIK = 72


def ik(ad, boyut=18, renk=None):
    """Önce Edit Konsolunun kendi ikonları, yoksa ortak ikon seti."""
    from PySide6.QtGui import QIcon
    renk = renk or T.tok('metin1')
    yol = IKON_KLASORU / f"{ad}.svg"
    if yol.is_file():
        return QIcon(_kendi(yol, boyut, renk))
    from arayuz.ortak.ikon import ikon
    return ikon(ad, boyut, renk)


def ik_piksel(ad, boyut=18, renk=None):
    renk = renk or T.tok('metin1')
    yol = IKON_KLASORU / f"{ad}.svg"
    return _kendi(yol, boyut, renk) if yol.is_file() else piksel(ad, boyut, renk)


_kendi_onbellek = {}


def _kendi(yol, boyut, renk):
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    a = (str(yol), boyut, renk)
    if a in _kendi_onbellek:
        return _kendi_onbellek[a]
    s = QGuiApplication.primaryScreen()
    dpr = s.devicePixelRatio() if s else 1.0
    r = QSvgRenderer(QByteArray(Path(yol).read_text().replace("currentColor", renk).encode()))
    pm = QPixmap(int(boyut * dpr), int(boyut * dpr))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    _kendi_onbellek[a] = pm
    return pm


def sure_yaz(sn, ondalik=False):
    sn = max(0.0, float(sn))
    d, s = divmod(sn, 60)
    return f"{int(d)}:{s:04.1f}" if ondalik else f"{int(d)}:{int(s):02d}"


def olay_adi(klasor):
    """'001_ornekyayinci_00-48-12_puan8' -> '#001 ornekyayinci'."""
    p = Path(klasor).name.split("_")
    return f"#{p[0]} {p[1]}" if len(p) >= 2 and p[0].isdigit() else Path(klasor).name


def tarih_no(klasor):
    k = Path(klasor)
    m = re.match(r"(\d+)", k.name)
    return k.parent.name, (int(m.group(1)) if m else 0)


# ---------------------------------------------------------------- arka plan işçileri
class _Kuyruk(QThread):
    """Tek iş parçacığı, düşük öncelikli ffmpeg işleri sırayla."""
    bitti = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._isler = []
        self._kilit = threading.Lock()
        self._dur = False
        self._uyan = threading.Event()

    def ekle(self, is_, once=False, basa=False):
        with self._kilit:
            if once:
                self._isler = [i for i in self._isler if i[0] != is_[0]]
            self._isler.insert(0, is_) if basa else self._isler.append(is_)
        self._uyan.set()
        if not self.isRunning():
            self.start()

    def iptal_et(self):
        self._dur = True
        self._uyan.set()

    def run(self):
        while not self._dur:
            with self._kilit:
                is_ = self._isler.pop(0) if self._isler else None
            if is_ is None:
                if not self._uyan.wait(2.0):
                    return
                self._uyan.clear()
                continue
            try:
                is_[1](*is_[2:])
            except Exception as e:      # noqa — arka plan işi arayüzü düşürmez
                log.warning("edit arka plan işi: %s", e)
            self.bitti.emit()


class _RenderIsi(QThread):
    ilerleme = Signal(str, int)
    bitti = Signal(dict)

    def __init__(self, klasor, proje, cikti, onizleme, parent=None):
        super().__init__(parent)
        self._a = (klasor, proje, cikti, onizleme)
        self.iptal = threading.Event()

    def run(self):
        from olayani.medya import edit_render
        klasor, proje, cikti, onizleme = self._a
        try:
            sonuc = edit_render.render(klasor, proje, cikti, ilerleme=lambda a, y: self.ilerleme.emit(a, y), iptal=self.iptal, onizleme=onizleme)
        except Exception as e:          # noqa
            sonuc = {"durum": "hata", "dosya": None, "hatalar": [str(e)], "uyarilar": []}
        self.bitti.emit(sonuc)


# ---------------------------------------------------------------- depo
class EditDepo(QObject):
    degisti = Signal()                   # proje değişti (her yol)
    kirli_degisti = Signal(bool)
    kareler_hazir = Signal()
    dalga_hazir = Signal()
    render_ilerledi = Signal(str, int)
    render_bitti = Signal(dict, str)     # (sonuç, "onizleme" | "son")
    kaydedildi = Signal(str)             # "" = iyi, doluysa hata metni

    def __init__(self, klasor, parent=None):
        super().__init__(parent)
        self.klasor = Path(klasor)
        self.proje = None
        self.kayitli = None
        self.durum = "yukleniyor"        # tamam | kaynak_yok | bozuk
        self.hata = ""
        self.taslak_bulundu = False
        self.yigin = KomutYigini(self)
        self.yigin.cleanChanged.connect(self._temiz_degisti)
        self.dalga = []                  # 0-1 tepe değerleri, DALGA_ADIM sn aralıkla
        self.dalga_adim = 0.05
        self._kuyruk = _Kuyruk(self)
        self._kuyruk.bitti.connect(self._kuyruk_bitti)
        self._render = None
        self._otokayit = QTimer(self)
        self._otokayit.setInterval(OTOMATIK_KAYIT_SN * 1000)
        self._otokayit.timeout.connect(self.taslak_yaz)
        self.bosluklar, self._bosluk_a = [], None
        self._png_bekleyen, self._png_donen = [], []
        self._kare_istek = set()
        self._kare_bekleyen = False

    @Slot(bool)
    def _temiz_degisti(self, temiz):
        try:
            self.kirli_degisti.emit(not temiz)
        except RuntimeError:         # depo silinirken yığın sinyali geç gelebilir
            pass

    # ----- yol yardımcıları
    @property
    def edit_klasoru(self):
        return self.klasor / "edit"

    @property
    def kaynak_yolu(self):
        return self.klasor / self.proje["kaynak"]["dosya"] if self.proje else None

    @property
    def sure(self):
        return float(self.proje["kaynak"]["sure"]) if self.proje else 0.0

    def tarih_no(self):
        return tarih_no(self.klasor)

    def olay_adi(self):
        return olay_adi(self.klasor)

    # ----- yükleme / kaydetme
    def yukle(self):
        pj = self.edit_klasoru / "proje.json"
        try:
            if pj.is_file():
                p = ep.oku(self.klasor)
                if p is None:
                    self.durum, self.hata = "bozuk", "proje.json okunamadı"
                    return self.durum
            else:
                p = ep.oto_plandan_proje(self.klasor)
        except FileNotFoundError:
            self.durum, self.hata = "kaynak_yok", "Uzun kesit henüz inmedi."
            return self.durum
        except Exception as e:          # noqa
            self.durum, self.hata = "bozuk", str(e)
            return self.durum
        if not (self.klasor / p["kaynak"]["dosya"]).is_file():
            self.durum, self.hata = "kaynak_yok", "Uzun kesit henüz inmedi."
            return self.durum
        self.proje, self.kayitli = p, ep.kopya(p)
        self.durum = "tamam"
        self.taslak_bulundu = (self.edit_klasoru / "proje.json.taslak").is_file()
        self.yigin.clear()
        self.yigin.setClean()
        self._otokayit.start()
        self.degisti.emit()
        self.bosluk_iste()
        return self.durum

    def sifirla(self):
        """Oto edit'e dön (geri alınabilir adım)."""
        once = ep.kopya(self.proje)
        yeni = ep.oto_plandan_proje(self.klasor)
        self._ata(yeni)
        self.yigin.it("Oto edit'e sıfırla", once, yeni)

    def bozuk_sifirla(self):
        """Bozuk proje.json'u yedekle, oto plandan yeniden kur."""
        pj = self.edit_klasoru / "proje.json"
        try:
            if pj.is_file():
                pj.replace(pj.with_name(f"proje.bozuk.{int(time.time())}.json"))
        except OSError:
            pass
        return self.yukle()

    @property
    def kirli(self):
        return not self.yigin.isClean()

    def kaydet(self):
        try:
            ep.yaz(self.klasor, self.proje)
        except Exception as e:          # noqa
            self.kaydedildi.emit(str(e))
            return False
        self.kayitli = ep.kopya(self.proje)
        self.yigin.setClean()
        try:
            (self.edit_klasoru / "proje.json.taslak").unlink()
        except OSError:
            pass
        self.kaydedildi.emit("")
        return True

    def taslak_yaz(self):
        if self.proje is None or not self.kirli:
            return
        try:
            self.edit_klasoru.mkdir(parents=True, exist_ok=True)
            y = self.edit_klasoru / "proje.json.taslak"
            g = y.with_name(y.name + ".gecici")
            g.write_text(json.dumps(self.proje, ensure_ascii=False), encoding="utf-8")
            os.replace(g, y)
        except OSError as e:
            log.warning("taslak yazılamadı: %s", e)

    def taslak_yukle(self):
        try:
            h = json.loads((self.edit_klasoru / "proje.json.taslak").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        t, hata, _ = ep.dogrula(h)
        if hata:
            return False
        once = ep.kopya(self.proje)
        self._ata(t)
        self.yigin.it("Kurtarılan edit", once, t)
        self.taslak_bulundu = False
        return True

    def taslak_at(self):
        try:
            (self.edit_klasoru / "proje.json.taslak").unlink()
        except OSError:
            pass
        self.taslak_bulundu = False

    # ----- değiştirme
    def _ata(self, p):
        self.proje = p
        self.degisti.emit()
        self.bosluk_iste()

    def uygula(self, ad, fn, anahtar=None):
        once = ep.kopya(self.proje)
        yeni = ep.kopya(self.proje)
        fn(yeni)
        if ep.esit_mi(once, yeni):
            return False
        self.proje = yeni
        self.yigin.it(ad, once, yeni, anahtar)
        self.degisti.emit()
        self.bosluk_iste()
        return True

    def surukle_basla(self):
        return ep.kopya(self.proje)

    def gecici(self, fn):
        fn(self.proje)
        self.degisti.emit()

    def surukle_bitir(self, ad, goruntu):
        if not self.yigin.it(ad, goruntu, ep.kopya(self.proje)):
            return False
        return True

    # ----- kare şeridi (tembel) ve dalga
    def kare_klasoru(self, adim):
        return self.edit_klasoru / "_kareler" / f"{Path(self.proje['kaynak']['dosya']).stem}_{int(adim * 1000)}"

    def kare_yolu(self, adim, i):
        return self.kare_klasoru(adim) / f"{i:05d}.jpg"

    def kare_iste(self, adim, ilk, son):
        """Görünür kare aralığı [ilk, son] (indeks) için eksikleri tek ffmpeg çağrısıyla üret."""
        n = int(self.sure / adim) + 1
        ilk, son = max(0, ilk), min(n - 1, son)
        eksik = [i for i in range(ilk, son + 1) if not self.kare_yolu(adim, i).is_file()]
        if not eksik:
            return
        a, b = eksik[0], eksik[-1]
        anahtar = ("kare", adim, a, b)
        if anahtar in self._kare_istek:
            return
        self._kare_istek.add(anahtar)
        self._kuyruk.ekle((anahtar, self._kare_uret, adim, a, b))

    def _kare_uret(self, adim, a, b):
        kl = self.kare_klasoru(adim)
        kl.mkdir(parents=True, exist_ok=True)
        cmd = ASAGI + [_ff(), "-v", "error", "-nostdin", "-y", "-ss", f"{a * adim:.3f}", "-t", f"{(b - a + 1) * adim:.3f}",
                       "-protocol_whitelist", "file", "-i", str(self.kaynak_yolu), "-an", "-vf", f"fps=1/{adim},scale=-2:{KARE_YUKSEKLIK}",
                       "-q:v", "6", "-threads", "1", "-start_number", str(a), str(kl / "%05d.jpg")]
        try:
            subprocess.run(cmd, check=False, timeout=120, creationflags=_BAYRAK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:          # noqa
            log.warning("kare şeridi: %s", e)
        self._kare_istek.discard(("kare", adim, a, b))

    def kare_goruntusu(self, adim, i):
        y = self.kare_yolu(adim, i)
        if not y.is_file():
            return None
        im = QImage(str(y))
        return None if im.isNull() else im

    def dalga_iste(self):
        if self.dalga or self.proje is None:
            return
        self._kuyruk.ekle((("dalga",), self._dalga_uret), once=True)

    def _dalga_uret(self):
        onb = self.edit_klasoru / "_kareler" / f"dalga_{Path(self.proje['kaynak']['dosya']).stem}.json"
        try:
            self.dalga = json.loads(onb.read_text(encoding="utf-8"))["tepe"]
            return
        except (OSError, ValueError, KeyError):
            pass
        hz = 4000
        cmd = ASAGI + [_ff(), "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", str(self.kaynak_yolu), "-vn", "-ac", "1",
                       "-ar", str(hz), "-f", "s16le", "-threads", "1", "-"]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=180, creationflags=_BAYRAK)
        except Exception:               # noqa
            return
        ham = array("h")
        ham.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
        pencere = int(hz * self.dalga_adim)
        tepe = []
        for i in range(0, len(ham), pencere):
            parca = ham[i:i + pencere]
            tepe.append(round(max(max(parca), -min(parca)) / 32768.0, 3) if parca else 0.0)
        self.dalga = tepe
        try:
            onb.parent.mkdir(parents=True, exist_ok=True)
            onb.write_text(json.dumps({"tepe": tepe}), encoding="utf-8")
        except OSError:
            pass

    def yorum_png_iste(self, oge, geri):
        """Yorum PNG'sini arka planda hazırla (edit_render.yorum_png_hazirla); hazır olunca geri(yol|None) ana iş parçacığında çağrılır."""
        self._png_bekleyen.append((dict(oge), geri))
        self._kuyruk.ekle((("png", len(self._png_bekleyen)), self._png_uret))

    def _png_uret(self):
        while self._png_bekleyen:
            oge, geri = self._png_bekleyen.pop(0)
            try:
                from olayani.medya import edit_render
                yol = edit_render.yorum_png_hazirla(self.klasor, oge).get("_png_yol")
            except Exception as e:      # noqa
                log.warning("yorum PNG: %s", e)
                yol = None
            self._png_donen.append((geri, yol))

    def _png_dagit(self):
        while self._png_donen:
            geri, yol = self._png_donen.pop(0)
            geri(yol)

    # ----- otomatik boşluk kesme (önizleme) ve yüz bulma: arka planda
    def bosluk_anahtari(self):
        an = self.proje["bolumler"]["ana"]
        return (an.get("bosluk_kes"), an["bas"], an["bit"], repr(an.get("bosluk_ayar")), self.proje["kaynak"]["dosya"])

    def bosluk_iste(self):
        """bosluk_kes açıksa otomatik kesilecek aralıkları hesapla (ayar değişince yeniden); self.bosluklar sonucu tutar."""
        if self.proje is None:
            return
        an = self.proje["bolumler"]["ana"]
        if not an.get("bosluk_kes"):
            self.bosluklar, self._bosluk_a = [], None
            return
        a = self.bosluk_anahtari()
        if a == self._bosluk_a:
            return
        self._bosluk_a = a
        self._kuyruk.ekle((("bosluk",), self._bosluk_uret, ep.kopya(self.proje), a), once=True)

    def _bosluk_uret(self, proje, a):
        try:
            sonuc = ep.bosluk_kesilenleri(self.klasor, proje)
        except Exception as e:      # noqa
            log.warning("boşluk hesabı: %s", e)
            sonuc = []
        if a == self._bosluk_a:
            self.bosluklar = sonuc

    # ----- tek kare (önizleme yedek görüntüsü): oynatıcı kare vermese de görüntü görünür
    def tek_kare_yolu(self, t):
        return self.edit_klasoru / "_kareler" / f"tek_{Path(self.proje['kaynak']['dosya']).stem}" / f"{int(round(t * 10)):05d}.jpg"

    def tek_kare_iste(self, t, geri):
        """t sn karesini ffmpeg ile çıkar (en son istek kazanır); hazır olunca geri(yol|None) ana iş parçacığında."""
        y = self.tek_kare_yolu(t)
        if y.is_file():
            geri(str(y))
            return
        self._kuyruk.ekle((("tek",), self._tek_uret, t, y, geri), once=True)

    def _tek_uret(self, t, y, geri):
        y.parent.mkdir(parents=True, exist_ok=True)
        g = y.with_name(y.stem + ".gecici.jpg")
        cmd = ASAGI + [_ff(), "-v", "error", "-nostdin", "-y", "-ss", f"{max(0.0, round(t, 1)):.1f}", "-protocol_whitelist", "file", "-i", str(self.kaynak_yolu),
                       "-frames:v", "1", "-an", "-vf", "scale=1280:-2", "-q:v", "3", "-threads", "1", str(g)]
        try:
            subprocess.run(cmd, check=False, timeout=60, creationflags=_BAYRAK, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if g.is_file():
                os.replace(g, y)
        except Exception as e:      # noqa
            log.warning("tek kare: %s", e)
        self._png_donen.append((geri, str(y) if y.is_file() else None))

    # ----- önizleme vekili: hafif kopya (en çok 720p, 30 kare, hızlı çözülür). Yalnız Edit Konsolu önizlemesi; render orijinalden.
    def vekil_yolu(self):
        return self.edit_klasoru / "_kareler" / f"vekil_{Path(self.proje['kaynak']['dosya']).stem}.mp4"

    def vekil_hazir(self):
        """Güncel vekil varsa yolu (kaynaktan yeni ve boş değil), yoksa None."""
        try:
            v, k = self.vekil_yolu(), self.kaynak_yolu
            if v.is_file() and v.stat().st_size > 0 and v.stat().st_mtime >= k.stat().st_mtime:
                return v
        except (OSError, TypeError, KeyError):
            pass
        return None

    def vekil_iste(self, geri):
        """Vekili arka planda üret (kuyruğun başına); bitince geri(yol|None) ana iş parçacığında."""
        if self.proje is None:
            return
        self._kuyruk.ekle((("vekil",), self._vekil_uret, self.kaynak_yolu, self.vekil_yolu(), geri), once=True, basa=True)

    def _vekil_uret(self, kaynak, v, geri):
        v.parent.mkdir(parents=True, exist_ok=True)
        g = v.with_name(v.stem + ".gecici.mp4")
        cmd = ASAGI + [_ff(), "-v", "error", "-nostdin", "-y", "-copyts", "-protocol_whitelist", "file", "-i", str(kaynak),
                       "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=-2:'min(720,ih)',fps=30",
                       "-c:v", "libx264", "-preset", "superfast", "-tune", "fastdecode", "-crf", "26", "-g", "15", "-pix_fmt", "yuv420p",
                       "-c:a", "copy", "-movflags", "+faststart", str(g)]
        t0 = time.monotonic()
        try:
            r = subprocess.run(cmd, check=False, timeout=600, creationflags=_BAYRAK, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            if r.returncode == 0 and g.is_file() and g.stat().st_size > 0:
                os.replace(g, v)
                log.info("önizleme vekili hazır: %.1f sn", time.monotonic() - t0)
            else:
                log.warning("önizleme vekili üretilemedi: %s", r.stderr.decode("utf-8", "replace")[-300:])
        except Exception as e:      # noqa
            log.warning("önizleme vekili: %s", e)
        finally:
            g.unlink(missing_ok=True)
        self._png_donen.append((geri, str(v) if v.is_file() else None))

    def yuz_iste(self, geri):
        self._kuyruk.ekle((("yuz",), self._yuz_uret, ep.kopya(self.proje), geri), once=True)

    def _yuz_uret(self, proje, geri):
        try:
            r = ep.yuz_bul(self.klasor, proje)
        except Exception as e:      # noqa
            log.warning("yüz bul: %s", e)
            r = None
        self._png_donen.append((geri, r))

    def _kuyruk_bitti(self):
        self._png_dagit()
        self.kareler_hazir.emit()
        if self.dalga:
            self.dalga_hazir.emit()

    # ----- render
    def render_basla(self, onizleme=False):
        if self._render is not None and self._render.isRunning():
            self._render.iptal.set()
            self._render.wait(3000)
        tur = "onizleme" if onizleme else "son"
        cikti = self.edit_klasoru / ("onizleme.mp4" if onizleme else "son.mp4")
        self.edit_klasoru.mkdir(parents=True, exist_ok=True)
        r = _RenderIsi(self.klasor, ep.kopya(self.proje), cikti, onizleme, self)
        r.ilerleme.connect(self.render_ilerledi)
        r.bitti.connect(lambda s, t=tur: self._render_bitti(s, t))
        self._render = r
        r.start(QThread.LowPriority)
        return cikti

    def render_calisiyor(self):
        return self._render is not None and self._render.isRunning()

    def render_iptal(self):
        if self.render_calisiyor():
            self._render.iptal.set()

    def _render_bitti(self, sonuc, tur):
        self.render_bitti.emit(sonuc, tur)

    def kapat(self):
        """Pencere kapanırken: arka plan işlerini durdur, arkada süreç bırakma."""
        self._otokayit.stop()
        self.render_iptal()
        if self._render is not None:
            self._render.wait(5000)
        self._kuyruk.iptal_et()
        self._kuyruk.wait(3000)
