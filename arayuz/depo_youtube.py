"""YouTube ekranları için ince servis katmanı (Qt'siz iş fonksiyonları + uygulama açıkken çalışan zamanlayıcılar).
Sahibi: frontend-2. Arayüz yalnız bu modülü kullanır; ağ/diske dokunanlar iş parçacığında (`depo_f2.arka`) çağrılır.
Mantık olayani.youtube'dadır (docs/servis_api.md 'YouTube'); burada yalnız sarmalayıcı + sade Türkçe hata + zamanlayıcı bağlantısı."""
from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer

from arayuz import depo_f2 as D


def yt():
    from olayani import youtube
    return youtube


def taklit_mi() -> bool:
    return os.environ.get("OLAYANI_YOUTUBE_TAKLIT", "").strip().lower() in ("1", "true", "evet", "yes")


# ---------------------------------------------------------------- okumalar (iş parçacığı)
def durum() -> dict:
    return yt().kimlik.durum()


def hepsini_oku() -> dict:
    """Ekranın ihtiyacı olan her şey tek çağrıda. Hata veren parça None kalır (ekran kalanını gösterir)."""
    y = yt()
    cik = {"zaman": time.time(), "hata": None}
    for ad, fn in (("durum", y.kimlik.durum), ("perf", y.panel.performans_48s), ("kota", y.panel.kota_durumu), ("kuyruk", y.kuyruk.liste),
                   ("sinirlar", y.sinirlar.metinler), ("otomatik", otomatik_durum)):
        try:
            cik[ad] = fn()
        except Exception as e:       # noqa
            cik[ad] = None
            cik["hata"] = cik["hata"] or D.hata_metni(e)
    return cik


def ekran_oku(yenile=False) -> dict:
    """YouTube ekranının tek okuması: hesap/kuyruk/kota/48 saat + kanal sayfası (kanal, videolar, listeler). Hepsi iş parçacığında."""
    cik = hepsini_oku()
    cik.update(kanal_sayfasi_oku(yenile))
    return cik


def kuyruk_liste() -> list:
    return yt().kuyruk.liste()


# ---------------------------------------------------------------- bağlantı
def istemci_dosyasi_kaydet(yol: str) -> dict:
    return yt().kimlik.istemci_gizli_kaydet(str(yol))


def baglan_baslat() -> bool:
    return bool(yt().kimlik.baglan_arka_planda())


def baglan_isi() -> dict:
    return yt().kimlik.baglan_isi()


def baglantiyi_kes():
    return yt().kimlik.baglantiyi_kes()


# ---------------------------------------------------------------- kuyruk
def is_ekle(video, baslik, aciklama="", etiketler=None, kucuk_resim=None, gizlilik="private", gizlilik_onay=False, oneri_meta=None):
    return yt().kuyruk.is_ekle(str(video), baslik, aciklama, list(etiketler or []), kucuk_resim, gizlilik, gizlilik_onay, None, oneri_meta)


def is_guncelle(is_id, **alan):
    return yt().kuyruk.guncelle(is_id, **alan)


def gizlilik_ayarla(is_id, deger, kullanici_secti=True):
    return yt().kuyruk.gizlilik_ayarla(is_id, deger, kullanici_secti=kullanici_secti)


def zamanla(is_id, saat_iso):
    return yt().kuyruk.zamanla(is_id, saat_iso)


def zamani_kaldir(is_id):
    return yt().kuyruk.zamani_kaldir(is_id)


def iptal(is_id) -> bool:
    return bool(yt().kuyruk.iptal(is_id))


def yukle_baslat(is_id) -> dict:
    return yt().yukleme.yukle_baslat(is_id)


def yukle_durdur(is_id):
    return yt().yukleme.yukle_durdur(is_id)


def temizle_biten():
    return yt().kuyruk.temizle_biten()


# ---------------------------------------------------------------- düzenleyici
def kucuk_resim_adaylari(video: str, sayi=6, dikey=True) -> list:
    return yt().kucuk_resim.adaylar(str(video), sayi=sayi, dikey=dikey)


def kucuk_resim_dosyasi(yol: str) -> dict:
    return yt().kucuk_resim.kullanici_dosyasi(str(yol))


def taslak_uret(olay_klasoru=None) -> dict:
    return yt().oneri.taslak_uret(str(olay_klasoru) if olay_klasoru else None)


def denetle(baslik, aciklama, etiketler) -> list:
    return list(yt().oneri.denetle_taslak(baslik, aciklama, list(etiketler or [])) or [])


# ---------------------------------------------------------------- config (youtube / oto_edit / gecmis / kayit) — ortak yazıcı
def config_yaz(bolum: str, **alan):
    """config.yaml'daki bolum'e (yorumlar korunur, atomik) yalnız verilen alanları yazar. EKSİK SERVİS: servis.py'de genel yazıcı yok;
    olayani.gecmis.ortak.ayar_kaydet kullanılır (patrona bildirildi)."""
    from olayani.gecmis import ortak
    return ortak.ayar_kaydet(bolum, {k: type(v) for k, v in alan.items()}, **alan)


def config_oku(bolum: str) -> dict:
    return dict(D.sv._duz(D.sv._config_yukle().get(bolum) or {}))


# ---------------------------------------------------------------- uygulama açıkken zamanlayıcılar
class _Zamanlayicilar(QObject):
    """kuyruk.zamanlayici_tik (20 sn) ve panel.anlik_tik (60 sn). Servis tarafında süreç yok: yalnız uygulama açıkken çalışır."""
    def __init__(self, ebeveyn):
        super().__init__(ebeveyn)
        self._kuyruk = QTimer(self); self._kuyruk.setInterval(20_000); self._kuyruk.timeout.connect(self._kuyruk_tik)
        self._anlik = QTimer(self); self._anlik.setInterval(60_000); self._anlik.timeout.connect(self._anlik_tik)
        self._oto = QTimer(self); self._oto.setInterval(300_000); self._oto.timeout.connect(self._oto_tik)      # bekleyen otomatik yüklemeler
        self._calisiyor = {"k": False, "a": False, "o": False}
        self._kuyruk.start(); self._anlik.start(); self._oto.start()
        QTimer.singleShot(30_000, self._oto_tik)
        QTimer.singleShot(5000, self._anlik_tik)

    def _tik(self, anahtar, fn):
        if self._calisiyor[anahtar]:
            return
        self._calisiyor[anahtar] = True

        def bitti(_=None):
            self._calisiyor[anahtar] = False
        D.arka(fn, ok=bitti, hata=bitti)

    def _kuyruk_tik(self):
        def is_():
            y = yt()
            if not (y.kuyruk.liste() or []):
                return None
            return y.kuyruk.zamanlayici_tik()
        self._tik("k", is_)

    def _oto_tik(self):
        self._tik("o", lambda: D.sv.yt_otomatik_tetikle())

    def _anlik_tik(self):
        def is_():
            y = yt()
            d = y.kimlik.durum()
            if d.get("bagli") or d.get("taklit"):
                return y.panel.anlik_tik()
            return None
        self._tik("a", is_)


_ZAMAN = None


def zamanlayicilari_baslat(ebeveyn):
    """Idempotent. İlk çağıran (UyariBandi: uygulama açılışında) sahip olur; YouTube ekranı da çağırır."""
    global _ZAMAN
    if _ZAMAN is None:
        _ZAMAN = _Zamanlayicilar(ebeveyn)
    return _ZAMAN


# ---------------------------------------------------------------- biçim yardımcıları
def sayi(n) -> str:
    try:
        return f"{int(n):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def mb(b) -> str:
    try:
        b = float(b)
    except (TypeError, ValueError):
        return "0 MB"
    return f"{b / (1 << 20):.0f} MB" if b < (1 << 30) else f"{b / (1 << 30):.1f} GB".replace(".", ",")


def saat_metni(iso) -> str:
    """'2026-12-01T21:30:00' -> 'Bugün 21:30' / '3 Ara 21:30'."""
    if not iso:
        return ""
    try:
        from datetime import datetime
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        d = d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone().replace(tzinfo=None)
        simdi = datetime.now()
        if d.date() == simdi.date():
            return f"Bugün {d:%H:%M}"
        ay = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"][d.month - 1]
        return f"{d.day} {ay} {d:%H:%M}"
    except Exception:       # noqa
        return str(iso)


# ---------------------------------------------------------------- v4: kanal sayfası + dışa aktarma (docs/servis_api.md 'v4 YouTube + Dışa aktarma')
# Hepsi bloklayıcıdır: arayüz `D.arka(...)` ile çağırır.
def kanal_bilgisi(yenile=False) -> dict:
    return D.sv.yt_kanal_bilgisi(yenile)


def videolar(tur="hepsi", yenile=False) -> dict:
    return D.sv.yt_videolar(tur, yenile)


def oynatma_listeleri(yenile=False) -> dict:
    return D.sv.yt_oynatma_listeleri(yenile)


def video_detay(video_id, yenile=False) -> dict:
    return D.sv.yt_video_detay(video_id, yenile)


def abone_kaynaklari(gun=90, yenile=False) -> dict:
    return D.sv.yt_abone_kaynaklari(gun, yenile)


def varsayilan_aciklama(yayinci, kanca="", yayin_tarihi="", olay_klasoru=None) -> dict:
    return D.sv.yt_varsayilan_aciklama(yayinci, kanca, yayin_tarihi, olay_klasoru)


def otomatik_durum() -> dict:
    return D.sv.yt_otomatik_durum()


def otomatik_ozeti(d: dict | None) -> str:
    """Otomatik yüklemenin tek satırlık durumu (YouTube ekranı ve Ayarlar)."""
    if not d or not d.get("acik"):
        return "Otomatik yükleme kapalı (Ayarlar > YouTube)."
    m = f"Otomatik yükleme açık · bugün {d.get('bugun', 0)}/{d.get('gunluk', 0)} video"
    if d.get("calisiyor"):
        m += " · şu an bir video hazırlanıyor"
    elif d.get("bekleyen"):
        m += f" · {d['bekleyen']} video bekliyor"
    son = d.get("son") or {}
    if son.get("durum") in ("bekliyor", "hata") and son.get("neden"):
        m += f"\nSon durum: {son['neden']}"
    return m


def yayin_hazirla(olay_klasoru, video_yolu, kapak_yolu, meta) -> dict:
    return D.sv.yayin_hazirla(str(olay_klasoru), str(video_yolu), str(kapak_yolu) if kapak_yolu else None, meta)


def yayin_kuyruga_ekle(ad, **ek) -> dict:
    return D.sv.yayin_kuyruga_ekle(ad, **ek)


def yayin_listele(durum="hepsi") -> list:
    return D.sv.yayin_listele(durum)


def kanal_sayfasi_oku(yenile=False) -> dict:
    """Kanal sayfasının üç ağ okuması tek iş parçacığında; hata veren parça kendi sözlüğünde `hata` taşır (ekran kalanını gösterir)."""
    cik = {}
    for ad, fn in (("kanal", lambda: kanal_bilgisi(yenile)), ("videolar", lambda: videolar("hepsi", yenile)),
                   ("listeler", lambda: oynatma_listeleri(yenile))):
        try:
            cik[ad] = fn()
        except Exception as e:       # noqa
            cik[ad] = {"hata": type(e).__name__, "liste": [], "bayat": True, "son_guncelleme": None, "mesaj": D.hata_metni(e)}
    return cik


# ---------------------------------------------------------------- kapak resmi (arka planda indirilir, kullanıcı önbellek klasörüne yazılır)
def _kapak_klasoru() -> Path:
    from PySide6.QtCore import QStandardPaths
    k = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or Path.home() / ".cache" / "olayani") / "yt_kapak"
    k.mkdir(parents=True, exist_ok=True)
    return k


def kapak_yolu(video: dict) -> str | None:
    """Videonun kapak resmi (yerel dosya yolu) ya da None. Yerel kopyanın yanındaki kapak.jpg, yoksa YouTube küçük resmi (bir kez indirilir). Bloklayıcı."""
    yerel = video.get("yerel_yol")
    if yerel:
        k = Path(str(yerel)).with_name("kapak.jpg")
        if k.is_file():
            return str(k)
    url = video.get("kucuk_resim_url")
    if not url or taklit_mi() and not str(url).startswith("http"):
        return None
    import hashlib
    hedef = _kapak_klasoru() / (hashlib.sha1(str(url).encode()).hexdigest()[:20] + ".jpg")
    if hedef.is_file():
        return str(hedef)
    try:
        from olayani import ag
        r = ag.oturum().get(url, timeout=15)
        if getattr(r, "status_code", 200) == 200 and r.content:
            hedef.write_bytes(r.content)
            return str(hedef)
    except Exception:       # noqa — kapak yoksa yer tutucu gösterilir
        return None
    return None


# ---------------------------------------------------------------- biçim
def kisa_sayi(n) -> str:
    """1240 -> '1,2 B' · 412000 -> '412 B' · 1500000 -> '1,5 Mn'."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "0"
    if n < 1000:
        return str(n)

    def f(x):
        return (f"{x:.1f}".rstrip("0").rstrip(".") if x < 100 else f"{x:.0f}").replace(".", ",")
    return f"{f(n / 1000)} B" if n < 1_000_000 else f"{f(n / 1_000_000)} Mn"


def goreli_tarih(iso) -> str:
    if not iso:
        return ""
    try:
        from datetime import datetime
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        d = d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone().replace(tzinfo=None)
        sn = (datetime.now() - d).total_seconds()
    except Exception:       # noqa
        return str(iso)[:10]
    if sn < 3600:
        return "az önce"
    if sn < 86400:
        return f"{int(sn // 3600)} saat önce"
    if sn < 86400 * 30:
        return f"{int(sn // 86400)} gün önce"
    if sn < 86400 * 365:
        return f"{int(sn // (86400 * 30))} ay önce"
    return f"{int(sn // (86400 * 365))} yıl önce"


def guncelleme_notu(*kaynaklar) -> str:
    """Bayat önbellek: 'Son güncelleme 14:32' (yalnız bayat/hatalı dönüşlerde); taze ise ''."""
    bay = [k for k in kaynaklar if isinstance(k, dict) and (k.get("bayat") or k.get("hata"))]
    if not bay:
        return ""
    zamanlar = [k.get("son_guncelleme") for k in bay if k.get("son_guncelleme")]
    if not zamanlar:
        return "YouTube'a ulaşılamadı."
    try:
        from datetime import datetime
        d = datetime.fromisoformat(str(max(zamanlar)).replace("Z", "+00:00"))
        d = d.replace(tzinfo=None) if d.tzinfo is None else d.astimezone().replace(tzinfo=None)
        return f"Son güncelleme {d:%H:%M}" if d.date() == datetime.now().date() else f"Son güncelleme {d:%d.%m %H:%M}"
    except Exception:       # noqa
        return "Son güncelleme: eski kayıt"


def kota() -> dict:
    return yt().panel.kota_durumu()


def kuyruk_isi(is_id) -> dict | None:
    return yt().kuyruk.getir(is_id)


def liste_videolari(liste_id, yenile=False) -> dict:
    return D.sv.yt_oynatma_listesi_videolari(liste_id, yenile)


def kanal_analiz(gun=28, yenile=False) -> dict:
    return D.sv.yt_kanal_analiz(gun, yenile)


def kanal_saglik(yenile=False) -> dict:
    return D.sv.yt_kanal_saglik(yenile)
