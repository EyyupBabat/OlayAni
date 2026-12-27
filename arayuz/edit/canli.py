"""Edit Konsolu canlı çekirdek: TEK QMediaPlayer (ham kaynak) + QVideoSink. Kareler sink'ten alınır; sol (ham) ve sağ (Short) yüzey
aynı kareyi çizer. Short'un içeriği `olayani.medya.onizleme_plani.Plan.kare(t_cikti)` ile hesaplanır (render ile aynı zaman haritası).

Zaman: ana saat ÇIKTI saniyesidir (kanca -> ana -> son). Oynatıcı kaynak saniyesinde çalışır; bölüm sınırında `plan.kaynak_sn` ile
setPosition yapılır. Çizelge ve paneller KAYNAK saniyesiyle konuşur (`ks`).
Yerel alt pencere yok (Wayland güvenli): görüntü yalnız QPainter ile çizilir."""
from __future__ import annotations

import bisect
import logging
import time

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from olayani.medya import edit_proje as ep, onizleme_plani as op

log = logging.getLogger("olayani.arayuz.edit.canli")

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
    from arayuz.ortak.ses_cikisi import ses_cikisi
    from arayuz.ortak.video_kare import kareden_goruntu
    MM_VAR = True
except Exception:       # noqa
    MM_VAR = False

KARE_EN = 1280            # sink karesi bu genişliğe indirilir (bellek + hız)
KARE_ARALIK = 1 / 30      # oynarken en çok saniyede 30 kare çevrilir; gelen kareler birikmez, yalnız EN YENİSİ çevrilir
PNG_MAKS_GEN = 960.0      # edit_render.PNG_MAKS_GEN ile aynı


class CanliCekirdek(QObject):
    kare_geldi = Signal()               # yeni görüntü ya da zaman değişti: yüzeyler yeniden çizilir
    konum_degisti = Signal(float)       # KAYNAK sn (çizelge, panel)
    oynama_degisti = Signal(bool)
    plan_degisti = Signal()
    hata = Signal(str)

    def __init__(self, depo, parent=None):
        super().__init__(parent)
        self.depo = depo
        self.plan = None
        self.kare = None                # QImage (en çok KARE_EN genişlik)
        self.kare_ks = None
        self.ks = 0.0                   # kaynak sn (oynatma çizgisi)
        self.t_out = 0.0
        self.oynuyor = False
        self.hiz = 1.0
        self.ses_hacmi = 0.6
        self.sessiz = False
        self.rev = 0                    # plan her yenilendiğinde artar
        self.player = self.ses = self.sink = None
        self._seg = 0
        self._ob = []
        self._arama = (0.0, 0.0)        # (hedef ks, monoton zaman): seek sonrası eski kareleri ele
        self._png = {}                  # (metin, nick, renk) -> (QPixmap|None)
        self._png_iste_edilen = set()
        self._kare_zaman = QTimer(self)
        self._kare_zaman.setSingleShot(True)
        self._kare_zaman.setInterval(260)
        self._kare_zaman.timeout.connect(self._yedek_kare)
        self._plan_zaman = QTimer(self)
        self._plan_zaman.setSingleShot(True)
        self._plan_zaman.setInterval(0)
        self._plan_zaman.timeout.connect(self.plan_kur)
        self._kaynak_yol = None
        self._son_frame = None          # sink'ten gelen en yeni QVideoFrame (henüz çevrilmedi)
        self._son_cevirme = 0.0
        self._cevir_zaman = QTimer(self)
        self._cevir_zaman.setSingleShot(True)
        self._cevir_zaman.timeout.connect(self._kare_cevir)
        self._hedef_ks = None           # oynatıcıya verilmiş ama henüz doğrulanmamış konum (medya yüklenmeden setPosition düşer)
        if MM_VAR and not self._ekransiz():
            try:
                self.player = QMediaPlayer(self)
                self.sink = QVideoSink(self)
                self.player.setVideoSink(self.sink)
                try:
                    self.ses = ses_cikisi(self)
                    self.player.setAudioOutput(self.ses)
                except Exception as ex:      # noqa — ses aygıtı yok
                    log.info("ses çıkışı kurulamadı: %s", ex)
                    self.ses = None
                self.sink.videoFrameChanged.connect(self._sink_kare)
                self.player.positionChanged.connect(self._poz)
                self.player.playbackStateChanged.connect(self._durum)
                self.player.mediaStatusChanged.connect(self._medya_durum)
                self.player.errorOccurred.connect(self._oynat_hata)
            except Exception as ex:      # noqa
                log.warning("canlı oynatıcı kurulamadı: %s", ex)
                self.player = self.sink = self.ses = None
        self.depo.degisti.connect(self._proje_degisti)

    @staticmethod
    def _ekransiz():
        """Ekransız (offscreen) oturumda RHI yok: kare dönüşümü uyarı üretir. Orada oynatıcı kurulmaz; görüntü ffmpeg tek karesiyle gelir."""
        import os
        from PySide6.QtGui import QGuiApplication
        return os.environ.get("OLAYANI_CANLI_VIDEO") == "0" or QGuiApplication.platformName() == "offscreen"

    # ------------------------------------------------------------ kaynak
    def kaynak_ata(self):
        if self.depo.proje is None:
            return
        yol = self.depo.kaynak_yolu
        if self.player is not None and yol != self._kaynak_yol:
            self._kaynak_yol = yol
            v = self.depo.vekil_hazir()                 # hafif kopya (720p30) varsa önizleme ondan oynar
            self.player.setSource(QUrl.fromLocalFile(str(v or yol)))
            self.player.pause()
            if v is None:
                self.depo.vekil_iste(lambda y, k=yol: self._vekil_geldi(k, y))
        self.plan_kur()
        self.git_cikti(0.0)                 # Short'un başı: kanca (kaynağın başı değil)

    def _vekil_geldi(self, kaynak, yol):
        """Vekil hazır: aynı konumdan (oynuyorsa oynamaya devam ederek) ona geç."""
        try:
            if not yol or self.player is None or kaynak != self._kaynak_yol:
                return
            oynuyordu = self.oynuyor
            self._son_frame = None
            self._hedef_ks = self.ks
            self._arama = (self.ks, time.monotonic())
            self.player.setSource(QUrl.fromLocalFile(str(yol)))
            self.player.play() if oynuyordu else self.player.pause()
        except RuntimeError:            # konsol kapanmış
            pass

    def birak(self):
        self._kare_zaman.stop()
        self._cevir_zaman.stop()
        self._son_frame = None
        self._plan_zaman.stop()
        if self.player is not None:
            try:
                self.player.stop()
                self.player.setSource(QUrl())
            except Exception:       # noqa
                pass

    # ------------------------------------------------------------ plan
    def _proje_degisti(self):
        if self.depo.proje is None:
            return
        self._plan_zaman.start()           # aynı olay turundaki art arda değişiklikleri birleştirir

    def plan_kur(self):
        p = self.depo.proje
        if p is None:
            return
        try:
            pe = ep.kopya(p)
            an = pe["bolumler"]["ana"]
            if an.get("bosluk_kes") and self.depo.bosluklar:
                an["kesilenler"] = ep._birlestir_aralik(list(an.get("kesilenler") or []) + list(self.depo.bosluklar))
            self.plan = op.hazirla(pe)
        except Exception as ex:      # noqa
            log.warning("önizleme planı kurulamadı: %s", ex)
            return
        self.rev += 1
        self._ob = [h[0] for h in self.plan.harita]
        self._png_iste()
        self.t_out = self._cikti(self.ks)
        self._seg = self._seg_idx(self.t_out)
        self._ses_ayarla()
        self.plan_degisti.emit()
        self.kare_geldi.emit()

    def _png_iste(self):
        """Yorum PNG'leri (Kick görünümlü) arka planda hazırlanır; hazır olunca yüzey yeniden çizilir."""
        for o in self.depo.proje["yorumlar"]["ogeler"] if self.depo.proje["yorumlar"].get("aktif", True) else []:
            a = self._anahtar(o)
            if a in self._png_iste_edilen or not str(o.get("metin") or "").strip():
                continue
            self._png_iste_edilen.add(a)
            self.depo.yorum_png_iste(o, lambda yol, ak=a: self._png_geldi(ak, yol))

    @staticmethod
    def _anahtar(o):
        return (str(o.get("metin", "")), str(o.get("nick", "")), str(o.get("nick_renk", "")))

    def _png_geldi(self, a, yol):
        from PySide6.QtGui import QPixmap
        pm = QPixmap(yol) if yol else QPixmap()
        self._png[a] = None if pm.isNull() else pm
        self.kare_geldi.emit()

    def plan_kare(self, t=None):
        """plan.kare + yorum PNG'leri (hazırsa). Plan yoksa None."""
        if self.plan is None:
            return None
        d = self.plan.kare(self.t_out if t is None else t)
        if d["yorumlar"]:
            oge = {str(o.get("id")): o for o in self.depo.proje["yorumlar"]["ogeler"]}
            for y in d["yorumlar"]:
                o = oge.get(str(y.get("id")))
                if o is None:
                    continue
                y["_idx"] = list(oge).index(str(y.get("id")))
                pm = self._png.get(self._anahtar(o))
                y["pm"] = pm
                if pm is not None:                      # render ile aynı boyut: PNG, en çok 960 px genişlik
                    kk = min(1.0, PNG_MAKS_GEN / pm.width())
                    y["w"], y["h"] = pm.width() * kk, pm.height() * kk
        return d

    # ------------------------------------------------------------ zaman eşlemesi
    def _seg_idx(self, t):
        return max(0, bisect.bisect_right(self._ob, t) - 1) if self._ob else 0

    def _cikti(self, ks):
        if self.plan is None:
            return 0.0
        o = self.plan.cikti_sn(ks, True)
        return self.plan.sure if o is None else min(max(0.0, o), self.plan.sure)

    # ------------------------------------------------------------ oynatma denetimi
    def git(self, ks):
        """Kaynak saniyesine git (çizelge çizgisi, panel)."""
        ks = min(max(0.0, float(ks)), max(0.0, self.depo.sure))
        self.t_out = self._cikti(ks)
        self._seg = self._seg_idx(self.t_out)
        if self.plan is not None and self.plan.harita and not any(h[2] - 1e-6 <= ks <= h[3] + 1e-6 for h in self.plan.harita):
            ks = self.plan.kaynak_sn(self.t_out)          # kesilmiş / dışarıda bir an: sonraki tutulan ana otur (ks ile t_out tutarlı)
        self.ks = ks
        self._seek(ks)
        self.konum_degisti.emit(self.ks)
        self.kare_geldi.emit()

    def git_cikti(self, t):
        if self.plan is None:
            return
        t = min(max(0.0, float(t)), self.plan.sure)
        self.t_out = t
        self._seg = self._seg_idx(t)
        self.ks = self.plan.kaynak_sn(t)
        self._seek(self.ks)
        self.konum_degisti.emit(self.ks)
        self.kare_geldi.emit()

    def _seek(self, ks):
        self._arama = (ks, time.monotonic())
        self._hedef_ks = ks
        if self.player is not None and self._medya_hazir():
            self.player.setPosition(int(ks * 1000))
        if not self.oynuyor:
            self._kare_zaman.start()
        self._ses_ayarla()

    def _medya_hazir(self):
        try:
            return self.player.mediaStatus() in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia, QMediaPlayer.EndOfMedia,
                                                 QMediaPlayer.StalledMedia, QMediaPlayer.BufferingMedia)
        except Exception:       # noqa
            return True

    def adim(self, sn):
        """Çıktı zamanında ilerle/geri (bölüm sınırlarında kaynak atlar)."""
        if self.plan is None:
            self.git(self.ks + sn)
        else:
            self.git_cikti(self.t_out + sn)

    def oynat_duraklat(self):
        if self.player is None:
            return
        if self.oynuyor:
            self.player.pause()
        else:
            if self.plan is not None and self.t_out >= self.plan.sure - 0.05:
                self.git_cikti(0.0)
            self.player.play()

    def duraklat(self):
        if self.player is not None:
            self.player.pause()

    def hiz_ata(self, h):
        self.hiz = h
        if self.player is not None:
            self.player.setPlaybackRate(h)

    def sessiz_degistir(self):
        self.sessiz = not self.sessiz
        self._ses_ayarla()

    def hacim_ata(self, v):
        self.ses_hacmi = min(1.0, max(0.0, v))
        self._ses_ayarla()

    def _ses_ayarla(self):
        if self.ses is None or self.plan is None:
            return
        try:
            k = self.plan.kare(self.t_out)["ses_kazanc"] if self.plan.sure > 0 else 1.0
            self.ses.setVolume(0.0 if self.sessiz else min(1.0, self.ses_hacmi * k))
        except Exception:       # noqa
            pass

    # ------------------------------------------------------------ oynatıcıdan gelenler
    def _durum(self, st):
        self.oynuyor = self.player is not None and st == QMediaPlayer.PlayingState
        if not self.oynuyor:
            self.hiz_ata(1.0)
        else:
            self._kare_zaman.stop()
            self._hedefi_uygula()
        self.oynama_degisti.emit(self.oynuyor)

    def _hedefi_uygula(self):
        """Verilmiş ama oynatıcıya ulaşmamış konum varsa (medya yüklenirken düşmüş olabilir) yeniden ver."""
        if self.player is not None and self._hedef_ks is not None and self._medya_hazir():
            self._arama = (self._hedef_ks, time.monotonic())
            self.player.setPosition(int(self._hedef_ks * 1000))

    def _medya_durum(self, st):
        if self.player is None:
            return
        if st in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self._hedefi_uygula()
        elif st == QMediaPlayer.EndOfMedia and self.plan is not None:
            self._ilerle(self.depo.sure + 1.0)

    def _oynat_hata(self, kod, metin=""):
        self.hata.emit("Video oynatılamadı. Dosya bozuk olabilir; Olay Detay'dan kesiti yeniden indir.")

    def _poz(self, ms):
        if self._hedef_ks is not None and abs(ms / 1000.0 - self._hedef_ks) < 0.5:
            self._hedef_ks = None
        if self.oynuyor:
            self._ilerle(ms / 1000.0)

    def _bayat(self, ks):
        hedef, z = self._arama
        return time.monotonic() - z < 0.5 and abs(ks - hedef) > 0.6

    def _sink_kare(self, frame):
        """Sink'ten kare geldi: yalnız sakla. Çevirme (pahalı) _kare_cevir'de, en çok KARE_ARALIK'ta bir ve yalnız en yeni kareyle."""
        if not frame.isValid():
            return
        self._son_frame = frame
        if not self._cevir_zaman.isActive():
            kalan = KARE_ARALIK - (time.monotonic() - self._son_cevirme) if self.oynuyor else 0.0
            self._cevir_zaman.start(max(0, int(kalan * 1000)))

    def _kare_cevir(self):
        frame, self._son_frame = self._son_frame, None
        if frame is None or self.player is None or self.player.mediaStatus() == QMediaPlayer.NoMedia:
            return
        self._son_cevirme = time.monotonic()
        st = frame.startTime()
        ks = st / 1e6 if st >= 0 else (self.player.position() / 1000.0 if self.player is not None else self.ks)
        if self._bayat(ks):
            return
        if self.oynuyor and self.player is not None and ks < self.player.position() / 1000.0 - 0.2:
            return                                  # geride kalan kareyi çizme (yük altında atlar)
        img = kareden_goruntu(frame)                # okunamayan kare atlanır (Qt toImage'ı onda çöküyordu)
        if img is None:
            return
        self._kare_ata(img, ks)

    def _kare_ata(self, img, ks):
        """Görüntü + kaynak zamanı alır (test için de doğrudan çağrılır)."""
        if img.width() > KARE_EN:
            img = img.scaledToWidth(KARE_EN, Qt.FastTransformation if self.oynuyor else Qt.SmoothTransformation)
        self.kare, self.kare_ks = img, ks
        self._kare_zaman.stop()
        if self.oynuyor:
            self._ilerle(ks)
        self.kare_geldi.emit()

    def _ilerle(self, ks):
        """Oynarken kaynak zamanından çıktı zamanını bul; bölüm bitince sonrakine atla."""
        if self.plan is None or not self.plan.harita:
            self.ks = ks
            self.konum_degisti.emit(ks)
            return
        if self._bayat(ks):
            return
        H = self.plan.harita
        i = min(self._seg, len(H) - 1)
        ob, oe, kb, ke, _ad = H[i]
        if ks < kb - 0.4 or ks > ke + 0.6:
            # bölümün dışında bir konum: seek henüz işlenmediyse bekle; kullanıcı başka bir bölüme sardıysa oraya geç; yoksa beklenen yere geri al
            if time.monotonic() - self._arama[1] < 1.0:
                return
            j = next((n for n, h in enumerate(H) if h[2] - 0.05 <= ks <= h[3]), None)
            if j is not None:
                self._seg = j
                self.t_out = H[j][0] + max(0.0, ks - H[j][2])
                self.ks = ks
            else:
                self._seek(kb + max(0.0, min(self.t_out, oe) - ob))
                return
        elif ks >= ke - 0.012:
            if i + 1 < len(H):
                self._seg = i + 1
                self.t_out = H[i + 1][0]
                self.ks = H[i + 1][2]
                self._seek(self.ks)
            else:
                self.t_out = self.plan.sure
                self.ks = ke
                if self.player is not None:
                    self.player.pause()
        else:
            self.t_out = min(oe, ob + max(0.0, ks - kb))
            self.ks = ks
        self._ses_ayarla()
        self.konum_degisti.emit(self.ks)

    # ------------------------------------------------------------ yedek kare (duraklıyken oynatıcı kare vermezse ffmpeg)
    def _yedek_kare(self):
        if self.oynuyor or self.depo.proje is None:
            return
        if self.kare_ks is not None and abs(self.kare_ks - self.ks) < 0.35:
            return
        t = round(self.ks, 1)
        self.depo.tek_kare_iste(t, lambda yol, ak=t: self._yedek_geldi(ak, yol))

    def _yedek_geldi(self, t, yol):
        if not yol or abs(t - round(self.ks, 1)) > 0.05:
            return
        img = QImage(yol)
        if not img.isNull():
            self.kare, self.kare_ks = img, self.ks
            self.kare_geldi.emit()
