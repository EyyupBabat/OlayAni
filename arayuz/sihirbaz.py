"""İlk açılış rehberi (docs/tasarim.md v5.5): 10 adım, sol adım listesi, sağ içerik, altta Geri / Atla (yalnız isteğe bağlı) / İleri.
1 Hoş geldin · 2 Kurulum kontrolü · 3 Sabit adres · KICK: 4 Kick'e gir · 5 Geliştirici sayfası · 6 Uygulama oluştur · 7 Anahtarlar · 8 Yayıncı ekle · 9 YouTube (isteğe bağlı) · 10 Hazır.
Dışa açık: ilk_acilis_gerekli() -> bool, sihirbazi_ac(parent, ilk=False, adim=None) -> SihirbazDiyalogu (engellemez; .open()).
Servisler: servis.kurulum_durumu / kick_anahtar_dogrula_ve_kaydet / ilk_acilis_bitti / ilk_acilis_tamamla / yayinci_ekle / yayinci_cikar.
Anahtarlar ekrana/loga yazılmaz; yalnız servise gider. Taklit (depo.taklit): hiçbir gerçek çağrı yapılmaz."""
import logging
import sys
import time

import shiboken6
from PySide6.QtCore import QObject, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import depo_gecmis as DG
from .ortak import f2_tok as K
from .ortak import kick_dersi as KD
from .ortak import tema as T
from .ortak.bilesenler import Dugme, etiket
from .ortak.calisanlar import arka_plan, hata_metni
from .ortak.ikon import piksel
from .ortak.kick_kartlari import AdimSatiri, KickHesapKarti, TailscaleKarti, tarayici_ac
from .ortak.rehber_bilesenleri import AdimGostergesi, SemaGorsel
from .ortak.v3_bilesenler import SahteVeriBandi, SinirKutusu

ADIMLAR = [("Hoş geldin", None), ("Kurulum kontrolü", None), ("Sabit adres", None), ("Kick'e gir", "KICK"), ("Geliştirici sayfası", "KICK"),
           ("Uygulama oluştur", "KICK"), ("Anahtarlar", "KICK"), ("Yayıncı ekle", None), ("YouTube (isteğe bağlı)", None), ("Hazır", None)]
A_HOS, A_KUR, A_ADRES, A_KICK, A_GELISTIRICI, A_UYGULAMA, A_ANAHTAR, A_YAYINCI, A_YT, A_HAZIR = range(10)
BAYRAK = "sihirbaz_tamam"
ADIM_DOSYASI = "sihirbaz_adim"
_acik = {}
log = logging.getLogger("kurulum")


# ------------------------------------------------------------------ bayraklar
def _bayrak_yolu(ad):
    return DG.sihirbaz_veri_klasoru() / ad


def ilk_acilis_gerekli():
    """Rehber yalnız servis 'ilk açılış bitti' demediyse gelir (ağsız, hızlı). Eski sürümde sihirbazı bitirmiş kullanıcıya yeniden gösterilmez."""
    try:
        if _bayrak_yolu(BAYRAK).exists():
            return False
        from olayani import servis
        if servis.ilk_acilis_bitti():
            return False
        from olayani import ilk_acilis
        if ilk_acilis.eski_kullanici_kurulu():
            log.info("Kurulum zaten tamam (eski sürümden gelen veri bulundu): ilk açılış rehberi atlandı.")
            _bayrak_yaz(); servis.ilk_acilis_tamamla()
            return False
        return True
    except Exception:
        return False


def _bayrak_yaz(tamam=True):
    try:
        if tamam: _bayrak_yolu(BAYRAK).write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        _bayrak_yolu(ADIM_DOSYASI).unlink(missing_ok=True)
    except OSError: pass


def _adim_yaz(i):
    try: _bayrak_yolu(ADIM_DOSYASI).write_text(str(int(i)), encoding="utf-8")
    except OSError: pass


def _adim_oku():
    try: return max(0, min(len(ADIMLAR) - 1, int(_bayrak_yolu(ADIM_DOSYASI).read_text().strip())))
    except Exception: return 0


def sihirbazi_ac(parent, ilk=False, adim=None):
    """Sihirbazı açar (modal değil: .open()). Zaten açıksa öne getirir. ilk=True ve yarım kalmış kurulum varsa kaldığı adımdan devam eder."""
    d = _acik.get("d")
    if d is not None and shiboken6.isValid(d): d.raise_(); d.activateWindow(); return d
    taklit = bool(getattr(getattr(parent, "depo", None), "taklit", False))
    if adim is None and ilk and not taklit and _bayrak_yolu(ADIM_DOSYASI).exists() and _adim_oku() > 0:
        adim = _adim_oku()
    d = SihirbazDiyalogu(parent, adim or 0, taklit); _acik["d"] = d; d.finished.connect(lambda *_: _acik.pop("d", None)); d.open(); return d


# ------------------------------------------------------------------ ortak parçalar
def _not(m, renk=None):
    t = QLabel(m); t.setWordWrap(True); t.setStyleSheet(f"{T.tip_qss('kucuk')} color:{renk or K.tok('metin2')}; background:transparent;"); return t


def _govde(m, renk=None):
    t = QLabel(m); t.setWordWrap(True); t.setStyleSheet(f"{T.tip_qss('govde')} color:{renk or K.tok('metin2')}; background:transparent;"); return t


def _baslik(m):
    t = QLabel(m); t.setStyleSheet(f"{T.tip_qss('baslik')} color:{K.tok('metin1')}; background:transparent;"); t.setWordWrap(True); return t


def _kaydir(ic):
    k = QScrollArea(); k.setWidgetResizable(True); k.setFrameShape(QFrame.NoFrame); k.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    k.setStyleSheet("QScrollArea{background:transparent;} QScrollArea>QWidget>QWidget{background:transparent;}"); k.setWidget(ic); return k


class _Sayfa(QWidget):
    """Sayfa sözleşmesi: girildi() · hazir() -> İleri açık mı · ipucu_ileri (pasifken neden) · atla_metni() -> None ise Atla gizli."""
    ipucu_ileri = "Bu adımı bitirince devam edebilirsin."

    def __init__(self, sih):
        super().__init__(); self.sih = sih; self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0); self.v.setSpacing(12)
    def girildi(self): pass
    def hazir(self): return True
    def atla_metni(self): return None


def _dogrulama_satiri():
    """İkon + metin satırı (doğrulama sonucu)."""
    w = QFrame(); h = QHBoxLayout(w); h.setContentsMargins(0, 4, 0, 4); h.setSpacing(8)
    ik = QLabel(); ik.setFixedSize(20, 20); ik.setStyleSheet("background:transparent;")
    tx = QLabel(); tx.setWordWrap(True); tx.setStyleSheet(f"{T.tip_qss('govde')} color:{K.tok('metin1')}; background:transparent;")
    h.addWidget(ik, 0, Qt.AlignTop); h.addWidget(tx, 1)
    def ayarla(durum, metin):
        ad, renk = {"tamam": ("check-circle-2", "basari"), "hata": ("x-circle", "hata"), "bekliyor": ("loader-2", "vurgu"), "eksik": ("circle", "metin3"), "uyari": ("triangle-alert", "uyari")}[durum]
        ik.setPixmap(piksel(ad, 20, K.tok(renk))); tx.setText(metin)
    w.ayarla = ayarla; ayarla("eksik", ""); return w


def _ag_var_mi():
    """Kick'e (proxy dahil) çıkış yolu var mı? Bloklar; iş parçacığından çağrılır. Testlerde sahte ile değiştirilir."""
    from olayani import ag
    return ag.secili()[0] != "yok"


# ------------------------------------------------------------------ pencere
class SihirbazDiyalogu(QDialog):
    def __init__(self, parent, adim=0, taklit=False):
        super().__init__(parent.window() if parent is not None else None)
        self.pencere = parent.window() if parent is not None else None; self.taklit = taklit; self.adim = 0; self.biten = set(range(adim)); self._bitti = False
        self.durum = {"kick": False, "baglanti": None, "youtube": False, "kurulum": False, "webhook": ""}
        self.en_ileri = adim; self.oto_acik = True; self.oto_bekliyor = None; self._hazir_kapat = False
        self.setWindowTitle("Olay Anı · İlk kurulum")
        e_ = self.screen().availableGeometry() if self.screen() else None
        gen, yuk = (min(960, e_.width() - 24), min(640, e_.height() - 48)) if e_ else (960, 640)
        self.setMinimumSize(min(880, gen), min(600, yuk)); self.resize(gen, yuk); self.setWindowModality(Qt.WindowModal)
        self._dar = gen < 880
        kok = QVBoxLayout(self); kok.setContentsMargins(0, 0, 0, 0); kok.setSpacing(0)
        ust = QFrame(); ust.setObjectName("RehberUst"); ust.setFixedHeight(56)
        uh = QHBoxLayout(ust); uh.setContentsMargins(24, 0, 24, 0)
        self.baslik_et = QLabel("Olay Anı · İlk kurulum"); self.sayac = QLabel(""); uh.addWidget(self.baslik_et); uh.addStretch(1); uh.addWidget(self.sayac)
        kok.addWidget(ust)
        self.bant = SahteVeriBandi("Örnek kurulum: hiçbir şey kaydedilmez ya da indirilmez.") if taklit else None
        if self.bant: kok.addWidget(self.bant)
        self.ag_seridi = QFrame(); self.ag_seridi.setObjectName("RehberAg"); self.ag_seridi.setFixedHeight(40)
        ah = QHBoxLayout(self.ag_seridi); ah.setContentsMargins(24, 0, 24, 0); ah.setSpacing(8)
        self.ag_ik = QLabel(); self.ag_ik.setFixedSize(20, 20); self.ag_yazi = QLabel("İnternet yok. Bağlanınca devam edebilirsin.")
        ah.addWidget(self.ag_ik); ah.addWidget(self.ag_yazi, 1); self.ag_seridi.hide(); kok.addWidget(self.ag_seridi)
        self.cevrimici = True; self._ag_mesgul = False
        self._ag_t = QTimer(self); self._ag_t.setInterval(6000); self._ag_t.timeout.connect(self._ag_sor)
        orta = QHBoxLayout(); orta.setContentsMargins(0, 0, 0, 0); orta.setSpacing(0); kok.addLayout(orta, 1)
        self.sol = QFrame(); self.sol.setObjectName("RehberSol"); self.sol.setFixedWidth(64 if self._dar else 240)
        sv = QVBoxLayout(self.sol); sv.setContentsMargins(4, 8, 4, 8)
        self.gosterge = AdimGostergesi(ADIMLAR); self.gosterge.dar_ata(self._dar); self.gosterge.secildi.connect(self._liste_git); sv.addWidget(self.gosterge); sv.addStretch(1)
        orta.addWidget(self.sol)
        sag = QVBoxLayout(); sag.setContentsMargins(32, 24, 32, 16); sag.setSpacing(12); orta.addLayout(sag, 1)
        self.yigin = QStackedWidget(); sag.addWidget(self.yigin, 1)
        self.sayfalar = [Hosgeldin(self), KurulumSayfasi(self), BaglantiSayfasi(self),
                         ElleAdim(self, "gir"), ElleAdim(self, "gelistirici"), UygulamaAdimi(self), AnahtarAdimi(self), YayinciAdimi(self), YouTubeSayfasi(self), HazirAdimi(self)]
        for s in self.sayfalar: self.yigin.addWidget(_kaydir(s) if isinstance(s, (YouTubeSayfasi, Hosgeldin, HazirAdimi, YayinciAdimi)) else s)
        self.alt_cizgi = QFrame(); self.alt_cizgi.setObjectName("RehberCizgi"); self.alt_cizgi.setFixedHeight(1); kok.addWidget(self.alt_cizgi)
        alt = QHBoxLayout(); alt.setContentsMargins(24, 12, 24, 12); alt.setSpacing(8)
        self.geri = Dugme("Geri", "ikincil", None, 40); self.atla = Dugme("Atla", "hayalet", None, 40); self.ileri = Dugme("İleri", "birincil", None, 40)
        self.geri.clicked.connect(lambda: self.git(self.adim - 1)); self.atla.clicked.connect(self._atla); self.ileri.clicked.connect(self._ileri)
        alt.addWidget(self.geri); alt.addStretch(1); alt.addWidget(self.atla); alt.addWidget(self.ileri); kok.addLayout(alt)
        self._boya(); T.temaDegisti.connect(lambda *_: self._boya() if shiboken6.isValid(self) else None)
        self.onay = self._onay_kur(); self.git(adim)
        for b in self.findChildren(QPushButton): b.setAutoDefault(False)          # Enter/Esc yanlışlıkla pencereyi kapatmasın / düğmeye basmasın
        if not taklit: QTimer.singleShot(400, self._ag_sor); self._ag_t.start()

    def _ag_sor(self):
        if self._ag_mesgul or not shiboken6.isValid(self): return
        self._ag_mesgul = True
        arka_plan(_ag_var_mi, ok=self._ag_sonuc, hata=lambda e: self._ag_sonuc(True))

    def _ag_sonuc(self, var):
        if not shiboken6.isValid(self): return
        self._ag_mesgul = False; self.cevrimici = bool(var); self.ag_seridi.setVisible(not var)
        for s in self.sayfalar:
            if hasattr(s, "ag_ata"): s.ag_ata(bool(var))

    def _boya(self):
        self.setStyleSheet(f"QDialog{{background:{K.tok('zemin')};}} QFrame#RehberUst{{background:{K.tok('zemin')};}} "
                           f"QFrame#RehberSol{{background:{K.tok('yuzey1')}; border-right:1px solid {K.tok('ayrac')};}} QFrame#RehberCizgi{{background:{K.tok('ayrac')};}} QFrame#RehberAg{{background:{K.tok('secim')}; border-bottom:1px solid {K.tok('uyari')};}}")
        self.ag_ik.setPixmap(piksel("wifi-off", 20, K.tok("uyari"))); self.ag_yazi.setStyleSheet(f"{T.tip_qss('govde')} color:{K.tok('metin1')}; background:transparent;")
        self.baslik_et.setStyleSheet(f"{T.tip_qss('alt_baslik')} color:{K.tok('metin1')}; background:transparent;")
        self.sayac.setStyleSheet(f"{T.tip_qss('kucuk')} color:{K.tok('metin2')}; background:transparent;")

    # ---- gezinme
    def hazir_mi(self): return self.sayfalar[self.adim].hazir()

    def ileri_guncelle(self):
        """Geçerli sayfanın hazır olup olmadığına göre İleri'yi açar/kapatır; biten adımları listeye yansıtır."""
        if not shiboken6.isValid(self): return
        s = self.sayfalar[self.adim]; son = self.adim == len(ADIMLAR) - 1; hz = bool(s.hazir())
        self.ileri.setEnabled(hz); self.ileri.setToolTip("" if hz else s.ipucu_ileri)
        if hz and self.adim not in (A_HAZIR,): self.biten.add(self.adim)
        self.gosterge.ata(self.adim, self.biten)

    def _liste_git(self, i):
        if i <= self.adim or i in self.biten: self.git(i)

    def git(self, i):
        i = max(0, min(len(ADIMLAR) - 1, i)); self.oto_bekliyor = None; self._onay_gizle(); self.adim = i; self.en_ileri = max(self.en_ileri, i); self.yigin.setCurrentIndex(i); s = self.sayfalar[i]
        son = i == len(ADIMLAR) - 1
        self.sayac.setText(f"Adım {i + 1} / {len(ADIMLAR)}" + (f" · {ADIMLAR[i][0]}" if self._dar else "")); self.geri.setVisible(0 < i); self.ileri.setVisible(not son)
        am = s.atla_metni(); self.atla.setVisible(am is not None and not son)
        if am: self.atla.metin_ata(am)
        self.ileri.metin_ata("Başla" if i == 0 else "İleri")
        if i > A_KUR: self.sayfalar[A_KUR].baslat()          # indirmeler hangi adımda olursak olalım (ör. kaldığı adımdan açılışta) sürer
        s.girildi(); self.ileri_guncelle(); _adim_yaz(i)
        for b in self.yigin.currentWidget().findChildren(QPushButton): b.setAutoDefault(False)

    # ---- kendiliğinden ilerleme (kullanıcı 'Yaptım' dedi / doğrulama tamamlandı)
    OTO_MS = 600

    def oto_gec(self, adim=None):
        """Sayfa adımını tamamladı: ~0,6 sn yumuşak onaydan sonra sonraki adıma geçer. Yalnız ilerleme ucundaki adımda (geri dönülen adımda geçmez)."""
        a = self.adim if adim is None else adim
        if not self.oto_acik or a != self.adim or a != self.en_ileri or a >= A_HAZIR or self.oto_bekliyor == a or not self.sayfalar[a].hazir(): return
        self.oto_bekliyor = a; self._onay_goster(); QTimer.singleShot(self.OTO_MS, lambda: self._oto_bitir(a))

    def _oto_bitir(self, a):
        if not shiboken6.isValid(self) or self.adim != a or self.oto_bekliyor != a: return
        self.oto_bekliyor = None
        if self.hazir_mi(): self._ileri()
        else: self._onay_gizle()

    def _onay_kur(self):
        f = QFrame(self); f.setObjectName("RehberOnay"); h = QHBoxLayout(f); h.setContentsMargins(14, 8, 18, 8); h.setSpacing(8)
        ik = QLabel(); ik.setPixmap(piksel("check-circle-2", 20, K.tok("basari"))); ik.setStyleSheet("background:transparent;")
        t = QLabel("Tamam · sonraki adıma geçiliyor"); t.setStyleSheet(f"{T.tip_qss('govde_vurgu')} color:{K.tok('metin1')}; background:transparent;"); h.addWidget(ik); h.addWidget(t)
        f.setStyleSheet(f"QFrame#RehberOnay{{background:{K.tok('yuzey2')}; border:1px solid {K.tok('basari')}; border-radius:18px;}}")
        f.efekt = QGraphicsOpacityEffect(f); f.efekt.setOpacity(0); f.setGraphicsEffect(f.efekt); f.hide()
        f.anim = QPropertyAnimation(f.efekt, b"opacity", f); f.anim.setDuration(220)
        return f

    def _onay_goster(self):
        self._onay_yerlestir(); self.onay.show(); self.onay.raise_(); self.onay.anim.stop(); self.onay.anim.setStartValue(0.0); self.onay.anim.setEndValue(1.0); self.onay.anim.start()

    def _onay_gizle(self):
        o = getattr(self, "onay", None)
        if o is not None and shiboken6.isValid(o): o.anim.stop(); o.efekt.setOpacity(0); o.hide()

    def _onay_yerlestir(self):
        o = self.onay; o.adjustSize(); o.move((self.width() - o.width()) // 2, self.height() - self.alt_cizgi.height() - 72 - o.height() // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "onay", None) is not None and self.onay.isVisible(): self._onay_yerlestir()

    def _ileri(self):
        if not self.hazir_mi(): return
        self.biten.add(self.adim); self.git(self.adim + 1)

    def _atla(self):
        self.git(self.adim + 1)

    def bitir(self, dinle=True):
        self._bitti = True
        try:
            if not self.taklit:
                from olayani import servis
                servis.ilk_acilis_tamamla()
        except Exception as e:
            print(f"[sihirbaz] bayrak yazılamadı: {e}", file=sys.stderr)
        _bayrak_yaz(True); self.accept()
        if dinle and self.pencere is not None and hasattr(self.pencere, "dinleme_degistir") and not self.taklit:
            d = self.pencere.depo.durum
            if not (d and d.calisiyor): self.pencere.dinleme_degistir()
        if self.pencere is not None and hasattr(self.pencere, "gezin"): self.pencere.gezin("ana")

    def kapatilabilir_mi(self):
        """Kurulum bitmeden (Esc, X, Alt+F4) kendiliğinden kapanmaz: kullanıcıya sorulur."""
        if self._bitti or self.taklit or (self.adim == 0 and not self.sayfalar[A_KUR].calisiyor()): return True
        return self._kapat_sor()

    def _kapat_sor(self):
        iniyor = self.sayfalar[A_KUR].calisiyor()
        m = QMessageBox(self); m.setIcon(QMessageBox.Question); m.setWindowTitle("Kurulumu kapat?"); m.setText("Kurulum henüz bitmedi.")
        m.setInformativeText(("Parçalar iniyor. Kapatırsan indirme durur; programı bir sonraki açışında kurulum kaldığın adımdan, indirmeler kaldığı yerden devam eder."
                              if iniyor else "Kapatırsan programı bir sonraki açışında kurulum kaldığın adımdan devam eder. Bitmeden program tam çalışmaz."))
        sur = m.addButton("Kurulumu sürdür", QMessageBox.AcceptRole); kapat = m.addButton("Kapat", QMessageBox.DestructiveRole)
        m.setDefaultButton(sur); m.setEscapeButton(sur); m.exec()
        return m.clickedButton() is kapat

    def reject(self):
        if not self.kapatilabilir_mi(): return
        self.sayfalar[A_KUR].iptal_et(); super().reject()

    def done(self, r):
        if not self._bitti: _adim_yaz(self.adim)        # yarıda kapandı: kaldığı adım hatırlanır
        super().done(r)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.ileri.isVisible() and self.ileri.isEnabled() and not isinstance(self.focusWidget(), (QLineEdit, Dugme)): self._ileri()
        else: super().keyPressEvent(e)

    def sv_al(self):
        from arayuz import depo_f2 as D
        d = getattr(getattr(self.pencere, "depo", None), "sv", None) if self.taklit else None
        return d or D.sv

    def toast(self, t, b, m=""):
        if self.pencere is not None and hasattr(self.pencere, "toast"): self.pencere.toast(t, b, m)


# ------------------------------------------------------------------ 1 Hoş geldin
class Hosgeldin(_Sayfa):
    def __init__(self, sih):
        super().__init__(sih); self.v.setSpacing(14)
        self.v.addWidget(_baslik("Olay Anı'na hoş geldin"))
        self.v.addWidget(_govde("Program chat'i dinler, olayları bulur ve kesit hazırlar. Kurulum yaklaşık 10 dakika; her adımda ne yapacağını göstereceğim."))
        self.v.addSpacing(8)
        for ik_, ad, m in (("eye", "Dinler", "Seçtiğin yayıncıların chat hızını canlı izler."), ("flame", "Bulur", "Chat birden hızlanınca bunu olay sayar ve puanlar."),
                           ("scissors", "Hazırlar", "Kesiti, raporu ve montaj malzemesini klasörüne koyar. Son seçimi sen yaparsın.")):
            r = QHBoxLayout(); r.setSpacing(12); i = QLabel(); i.setPixmap(piksel(ik_, 20, K.tok("vurgu_metin"))); i.setFixedSize(28, 28); r.addWidget(i, 0, Qt.AlignTop)
            k = QVBoxLayout(); k.setSpacing(0); k.addWidget(etiket(ad, "govde_vurgu")); k.addWidget(_not(m)); r.addLayout(k, 1); self.v.addLayout(r)
        self.v.addStretch(1)
        self.v.addWidget(_not("Senin yapacağın: Kick'te bir uygulama açıp iki anahtarı buraya yapıştırmak. Gerisini program kendisi kurar."))



# ------------------------------------------------------------------ 2 Kurulum kontrolü
class _KurKopru(QObject):
    ilerle = Signal(str, int, str)


class KurulumSayfasi(_Sayfa):
    """Parçaları SIRAYLA, tek tek indirir/kurar: Gemma -> Whisper -> llama.cpp -> (NVIDIA varsa) CUDA -> araçlar. Her satır: sırada / iniyor %X (MB, kalan süre) /
    doğrulanıyor / tamam ✓ / hata + Tekrar dene. Ağ koparsa kendiliğinden yeniden dener (kaldığı yerden). Sayfadan çıkınca da sürer; pencere kapanınca durur."""
    BEKLEME_SN = (20, 60, 180)            # kendiliğinden yeniden deneme beklemeleri (artan)
    ANLAMSIZ = ("sistem",)                # parola isteyen parça sırayla kendiliğinden kurulmaz (kullanıcı 'Kur'a basar, isteğe bağlı)

    def __init__(self, sih):
        super().__init__(sih); self.k = _KurKopru(); self.k.ilerle.connect(self._ilerle); self.satir = {}; self.kuyruk = []; self.calisan = None; self._basladi = False
        self.liste_ = []; self.deneme = {}; self.ayrinti = {}; self._durduruldu = False; self._bekle_t = None; self._oto_bildirildi = False
        self.v.addWidget(_baslik("Kurulum kontrolü")); self.v.addWidget(_govde("Eksik parçalar sırayla, tek tek indirilip doğrulanıyor; bir şey yapmana gerek yok. Bağlantı koparsa kaldığı yerden kendiliğinden sürer."))
        ic = QWidget(); self.iv = QVBoxLayout(ic); self.iv.setContentsMargins(0, 0, 8, 0); self.iv.setSpacing(0)
        kay = _kaydir(ic); self.v.addWidget(kay, 1)
        self.v.addWidget(_not("Yapay zekâ modelleri yaklaşık 5 GB'tır. İndirme sürerken sonraki adımlara geçebilirsin; kurulum tamamlanmadan program açılmaz."))
        self.durum_et = _govde("Denetleniyor…", K.tok("metin1")); self.v.addWidget(self.durum_et)

    def girildi(self): self.baslat()

    def baslat(self):
        if not self._basladi:
            self._basladi = True; self._durduruldu = False; self._oku()

    def calisiyor(self): return bool(self.calisan or self.kuyruk or self._bekle_t is not None)

    def iptal_et(self):
        """Pencere kapanıyor: indirmeler durur (yarım dosyalar kalır, sonraki açılışta kaldığı yerden sürer)."""
        self._durduruldu = True; self.kuyruk = []
        if self._bekle_t is not None: self._bekle_t.stop(); self._bekle_t = None
        if not self.sih.taklit:
            from olayani.analiz import modeller as M
            M.iptal_et()

    def _oku(self):
        if self.sih.taklit: self._geldi([dict(kod=k, ad=a, aciklama=c, tamam=t, tur=u) for k, a, c, t, u in (
            ("gemma", "Yapay zekâ yorumcusu (Gemma)", "~2,5 GB", False, "model"), ("whisper", "Konuşma tanıma modeli (Whisper)", "~1,6 GB", False, "model"),
            ("llama_cpp", "Yapay zekâ çalıştırıcısı (llama.cpp)", "~37 MB", False, "model"), ("ffmpeg", "Video aracı (ffmpeg)", "Kesitleri hazırlar.", True, "arac"),
            ("tailscale", "Sabit adres programı (Tailscale)", "Sabit, sınırsız adres.", False, "arac"), ("sistem", "Canlı önizleme ve PDF kütüphaneleri", "Canlı görüntü ve rapor için.", False, "sistem"))]); return
        from olayani import kurulum_oto as K
        from olayani.analiz import modeller as M
        M.iptal_sifirla()
        arka_plan(K.durum, ok=self._geldi, hata=lambda e: shiboken6.isValid(self) and self.durum_et.setText("Denetlenemedi: " + hata_metni(e)))

    def _geldi(self, d):
        if not shiboken6.isValid(self): return
        self.liste_ = list(d)
        for x in self.liste_:
            if x["kod"] not in self.satir: r = AdimSatiri(); self.iv.addWidget(r); self.satir[x["kod"]] = r
            x.setdefault("durum", "tamam" if x["tamam"] else "bekliyor")
        if self.iv.itemAt(self.iv.count() - 1).spacerItem() is None: self.iv.addStretch(1)
        self.kuyruk = [x["kod"] for x in self.liste_ if not x["tamam"] and x["kod"] not in self.ANLAMSIZ]
        for x in self.liste_: self._yaz(x["kod"])
        self._ozet(); self._siradaki()

    # ---- satır çizimi
    def _sira_no(self, kod): return next((i + 1 for i, x in enumerate(self.liste_) if x["kod"] == kod), 0)

    def _yaz(self, kod):
        x = self._bul(kod); r = self.satir[kod]; ad = f"{self._sira_no(kod)}.  {x['ad']}"; d = x["durum"]; a = self.ayrinti.get(kod) or {}
        if d == "tamam": r.ayarla("tamam", ad, "Hazır ✓" + (" · doğrulandı" if x["tur"] == "model" else ""))
        elif d == "hata": r.ayarla("hata", ad, a.get("neden") or "Kurulamadı.", "", [("Tekrar dene", lambda k=kod: self.ekle(k), "ikincil", "refresh-cw")])
        elif d == "dogrulaniyor": r.ayarla("bekliyor", ad, "Doğrulanıyor…", "", yuzde=100)
        elif d == "iniyor": y = max(0, a.get("yuzde", 0)); r.ayarla("bekliyor", ad, f"%{y} · {a.get('metin') or 'İniyor…'}", "", yuzde=y)
        elif d == "bekleme": r.ayarla("uyari", ad, a.get("metin") or "Yeniden denenecek…", "", [("Şimdi dene", lambda k=kod: self._simdi(k), "ikincil", "refresh-cw")])
        elif x["tur"] == "sistem" and kod not in self.kuyruk: r.ayarla("eksik", ad, x["aciklama"] + " Bilgisayarının parolasını sorar (isteğe bağlı).", "", [("Kur", lambda k=kod: self.ekle(k), "birincil", "download")])
        elif kod in self.kuyruk: r.ayarla("eksik", ad, "Sırada · " + x["aciklama"])
        else: r.ayarla("eksik", ad, x["aciklama"], "", [("İndir", lambda k=kod: self.ekle(k), "ikincil", "download")])

    def _bul(self, kod): return next((x for x in self.liste_ if x["kod"] == kod), None)

    def _ozet(self):
        zorunlu = [x for x in self.liste_ if x["kod"] not in self.ANLAMSIZ]; t = sum(1 for x in zorunlu if x["tamam"])
        arac_ok = bool([x for x in self.liste_ if x["tur"] == "arac"]) and all(x["tamam"] for x in self.liste_ if x["tur"] == "arac"); self.sih.durum["kurulum"] = arac_ok
        hepsi = bool(zorunlu) and t == len(zorunlu)
        hata = any(x["durum"] == "hata" for x in self.liste_)
        self.durum_et.setText("Her şey kurulu ve doğrulandı ✓" if hepsi else f"{t} / {len(zorunlu)} parça hazır · " + ("kurulum sürüyor; istersen sonraki adıma geç." if self.calisiyor() else "bazı parçalar kurulamadı; 'Tekrar dene'ye bas." if hata else "bekliyor."))
        if hepsi:
            self.sih.biten.add(A_KUR)
            if not self._oto_bildirildi: self._oto_bildirildi = True; self.sih.oto_gec(A_KUR)
        self.sih.ileri_guncelle()

    # ---- sıralı çalışma
    def ekle(self, kod):
        """Düğmeden: 'Tekrar dene' / 'İndir' / 'Kur'. Sıranın başına konur (çalışan bittikten sonra hemen başlar)."""
        x = self._bul(kod)
        if x is None or kod == self.calisan: return
        self._durduruldu = False; self.deneme[kod] = 0; x["durum"] = "bekliyor"; self.ayrinti.pop(kod, None)
        if kod not in self.kuyruk: self.kuyruk.insert(0, kod)
        if not self.sih.taklit:
            from olayani.analiz import modeller as M
            M.iptal_sifirla()
        self._yaz(kod); self._ozet(); self._siradaki()

    def _siradaki(self):
        if self.calisan or self._durduruldu or not shiboken6.isValid(self): return
        if not self.kuyruk: self._ozet(); return
        kod = self.calisan = self.kuyruk.pop(0); self._basla(kod)

    def _basla(self, kod):
        x = self._bul(kod); x["durum"] = "iniyor"; self.ayrinti[kod] = {"yuzde": 1, "metin": "Başlıyor…"}; self._yaz(kod); self._ozet()
        if self.sih.taklit: QTimer.singleShot(700, lambda: self._sonuc(kod, {"ok": True})); return
        from olayani import kurulum_oto as K
        arka_plan(lambda: K.kur(kod, lambda y, m: self.k.ilerle.emit(kod, y, m)), ok=lambda r: self._sonuc(kod, r), hata=lambda e: self._sonuc(kod, {"ok": False, "neden": hata_metni(e), "yeniden": True}))

    def _ilerle(self, kod, y, m):
        if not shiboken6.isValid(self) or kod != self.calisan or self._durduruldu: return
        x = self._bul(kod); a = self.ayrinti.setdefault(kod, {"yuzde": 0, "metin": ""})
        if m.startswith("Doğrula"): x["durum"] = "dogrulaniyor"
        else: x["durum"] = "iniyor"
        if y >= 0: a["yuzde"] = y
        if m: a["metin"] = m
        self._yaz(kod)

    def _sonuc(self, kod, r):
        if not shiboken6.isValid(self): return
        r = r or {}; x = self._bul(kod)
        if r.get("ok"):
            x["tamam"] = True; x["durum"] = "tamam"; self.calisan = None; self.ayrinti.pop(kod, None); self._yaz(kod); self._siradaki(); self._ozet(); return
        if r.get("iptal") or self._durduruldu:
            x["durum"] = "bekliyor"; self.calisan = None; self._yaz(kod); self._ozet(); return
        n = self.deneme.get(kod, 0); neden = r.get("neden") or "Kurulamadı."
        log.warning("kurulum adımı %s başarısız (deneme %s): %s", kod, n + 1, neden)
        if r.get("yeniden", True) and n < len(self.BEKLEME_SN):
            sn = self.BEKLEME_SN[n]; self.deneme[kod] = n + 1; x["durum"] = "bekleme"
            self.ayrinti[kod] = {"metin": f"{neden.split('.')[0]}. {sn} sn sonra kendiliğinden yeniden denenecek ({n + 1}/{len(self.BEKLEME_SN)}); kaldığı yerden sürer."}
            self._yaz(kod); self._ozet()
            t = QTimer(self); t.setSingleShot(True); t.timeout.connect(lambda k=kod: self._yeniden(k)); self._bekle_t = t; t.start(int(sn * 1000) if not self.sih.taklit else 50)
            return
        x["durum"] = "hata"; self.ayrinti[kod] = {"neden": neden}; self.calisan = None; self._yaz(kod); self._siradaki(); self._ozet()

    def _yeniden(self, kod):
        if not shiboken6.isValid(self) or self._durduruldu or kod != self.calisan: return
        self._bekle_t = None; self._basla(kod)

    def _simdi(self, kod):
        if self._bekle_t is not None: self._bekle_t.stop()
        self._yeniden(kod)



# ------------------------------------------------------------------ 3 Sabit adres
class BaglantiSayfasi(_Sayfa):
    def __init__(self, sih):
        super().__init__(sih); self._t = QTimer(self); self._t.setInterval(2500); self._t.timeout.connect(self._sor)
        self.v.addWidget(_baslik("Sabit adres")); self.v.addWidget(_govde("Kick chat mesajlarını bu adrese yollar. Bir kez kurulur, ücretsizdir, günlük sınırı yoktur ve bir daha değişmez."))
        ic = QWidget(); iv = QVBoxLayout(ic); iv.setContentsMargins(0, 0, 8, 0); iv.setSpacing(10)
        for i, m in enumerate(("'Giriş yap'a bas. Tarayıcıda Tailscale sayfası açılır: Google, Microsoft ya da GitHub hesabınla gir ({Sign in|Giriş yap}; ücretsiz).",
                               "Sayfada {Connect|Bağlan} düğmesine bas ve bu ekrana dön; gerisini program görür.",
                               "'Funnel'ı aç'a bas. Açılan Tailscale sayfasında {Enable|Etkinleştir} düğmesine bir kez bas.",
                               "Bu ekranda 3. satır yeşil olunca kendiliğinden sonraki adıma geçilir. Adres sıradaki derste hazır gelir."), 1):
            iv.addWidget(KD.ing_etiket(f"{i}.  {m}", "govde"))
        self.kart = TailscaleKarti(sih.sv_al, sih.toast); iv.addWidget(self.kart); iv.addStretch(1); self.v.addWidget(_kaydir(ic), 1)
        self.not_ = _not("Adres hazır olmadan sonraki adıma geçilemez: Kick mesajları bu adrese yollar.", K.tok("uyari")); self.v.addWidget(self.not_)
        self.yedek_not = _not("", K.tok("metin3")); self.yedek_not.setVisible(False); self.v.addWidget(self.yedek_not)

    def atla_metni(self): return None
    def hazir(self): return self.sih.durum["baglanti"] is not None
    ipucu_ileri = "Adres hazır olunca devam edebilirsin."
    _hazir_degildi = True
    def girildi(self): self._hazir_degildi = self.sih.durum["baglanti"] is None; self._sor(); self._t.start(); self._ayarla()
    def hideEvent(self, e): super().hideEvent(e); self._t.stop()

    def _sor(self): self.kart.yenile(); self._bak(self.kart._d)

    def _bak(self, d):
        yn = (d.get("yedek_notu") or "") if d.get("etkin_yol") == "posta" else ""
        self.yedek_not.setText(yn); self.yedek_not.setVisible(bool(yn))
        yeni = False
        if d.get("webhook_url") and (d.get("funnel_acik") or d.get("secili")):
            yeni = self.sih.durum["baglanti"] is None and self._hazir_degildi          # bu ziyarette hazır OLMAYIPTI, şimdi oldu: kendiliğinden geç
            self.sih.durum["webhook"] = d["webhook_url"]; self.sih.durum["baglanti"] = "Sabit adres"; self.sih.biten.add(A_ADRES)
        self._ayarla()
        if yeni: self.sih.oto_gec()

    def _ayarla(self):
        self.not_.setVisible(self.sih.durum["baglanti"] is None); self.sih.ileri_guncelle()





# ------------------------------------------------------------------ 9 YouTube (isteğe bağlı)
class YouTubeSayfasi(_Sayfa):
    ipucu_ileri = "Bağlamak istemiyorsan 'Atla'ya bas."
    def __init__(self, sih):
        super().__init__(sih); self._t = QTimer(self); self._t.timeout.connect(self._isi); self._dosya = False
        self.v.addWidget(_baslik("YouTube (isteğe bağlı)")); self.v.addWidget(_govde("Videoları gizli olarak YouTube'a yüklemek istersen kanalını bağla. İstemezsen atla; sonra Ayarlar'dan bağlarsın."))
        ad = QWidget(); av = QVBoxLayout(ad); av.setContentsMargins(0, 0, 0, 0); av.setSpacing(4)
        for n, m in enumerate(("{Google Cloud Console|Google bulut konsolu} sayfasını aç (console.cloud.google.com) ve yeni bir proje oluştur ({New Project|Yeni proje}).",
                               "{API Library|API kitaplığı}'nda {YouTube Data API v3|} ve {YouTube Analytics API|}'yi etkinleştir ({Enable|Etkinleştir}).",
                               "{OAuth consent screen|OAuth izin ekranı}'nı ayarla: kullanıcı türü {External|Harici}; kendi Google hesabını {Test users|Test kullanıcıları} olarak ekle.",
                               "{Clients|İstemciler} bölümünde yeni istemci oluştur ({Create client|İstemci oluştur}), türü {Desktop app|Masaüstü uygulaması} seç.",
                               "Oluşan istemcinin {JSON|} dosyasını indir ({Download JSON|JSON'u indir}) ve aşağıdan seç."), 1):
            av.addWidget(KD.ing_etiket(f"{n}.  {m}", "kucuk"))
        ac = QHBoxLayout(); ac.setSpacing(8); gd = Dugme("Google Cloud Console'u aç", "ikincil", "external-link", 36); gd.clicked.connect(lambda: tarayici_ac("https://console.cloud.google.com/")); ac.addWidget(gd); ac.addStretch(1); av.addLayout(ac)
        self.v.addWidget(ad)
        self.v.addSpacing(4)
        a = QHBoxLayout(); a.setSpacing(10); self.dosya = Dugme("1  Google dosyasını seç", "ikincil", "key-round", 40); self.dosya.clicked.connect(self._dosya_sec); a.addWidget(self.dosya)
        self.dosya_et = QLabel(""); a.addWidget(self.dosya_et, 1); self.v.addLayout(a)
        b = QHBoxLayout(); b.setSpacing(10); self.baglan = Dugme("2  YouTube'u bağla", "birincil", "youtube", 40); self.baglan.setEnabled(False); self.baglan.clicked.connect(self._baglan); b.addWidget(self.baglan)
        self.vazgec = Dugme("Vazgeç", "ikincil", None, 40); self.vazgec.clicked.connect(self._vazgec); self.vazgec.hide(); b.addWidget(self.vazgec); b.addStretch(1); self.v.addLayout(b)
        self.durum_et = QLabel(""); self.durum_et.setWordWrap(True); self.v.addWidget(self.durum_et)
        self.v.addWidget(SinirKutusu("Uygulama Google'da 'Testing' (Test) modundaysa bağlantı 7 günde bir düşer; o zaman yeniden bağlarsın.", None, "info", "bilgi", False))
        self.v.addStretch(1); self.v.addWidget(_not("Sen açmadıkça hiçbir şey kendiliğinden yüklenmez. Otomatik yükleme: Ayarlar > YouTube."))

    def atla_metni(self): return "Atla"
    def hazir(self): return self.sih.durum["youtube"]

    def girildi(self):
        self.sih.atla.setProperty("tur", "birincil" if not self.sih.durum["youtube"] else "hayalet"); self.sih.atla.style().unpolish(self.sih.atla); self.sih.atla.style().polish(self.sih.atla)
        self.sih.ileri_guncelle()

    def _msg(self, m, renk=None): self.durum_et.setText(m); self.durum_et.setStyleSheet(f"{T.tip_qss('govde')} color:{renk or K.tok('metin2')};")

    def _dosya_sec(self):
        yol, _ = QFileDialog.getOpenFileName(self, "Google'dan indirdiğin anahtar dosyasını seç", "", "JSON dosyası (*.json)")
        if not yol: return
        if self.sih.taklit: self._dosya_tamam({"ok": True}); return
        arka_plan(DG.youtube_gizli_kaydet, yol, ok=self._dosya_tamam, hata=lambda e: self._msg("Dosya okunamadı: " + hata_metni(e), K.tok("hata")))

    def _dosya_tamam(self, r):
        if not shiboken6.isValid(self): return
        if isinstance(r, dict) and not r.get("ok", True): self._msg("Bu dosya geçerli görünmüyor: " + str(r.get("neden") or "Google'dan 'OAuth istemcisi' (masaüstü uygulaması) olarak indirdiğinden emin ol."), K.tok("hata")); return
        self._dosya = True; self.dosya_et.setText("Dosya kaydedildi ✓"); self.dosya_et.setStyleSheet(f"{T.tip_qss('govde_vurgu')} color:{K.tok("basari")};"); self.baglan.setEnabled(True)

    def _baglan(self):
        self.baglan.setEnabled(False); self.vazgec.show(); self._msg("Tarayıcıda izin ver, sonra buraya dön…")
        if self.sih.taklit: QTimer.singleShot(1500, lambda: self._bitti({"calisiyor": False, "bitti": True, "hata": None})); return
        arka_plan(DG.youtube_baglan_baslat, ok=lambda _: self._t.start(1500), hata=lambda e: self._bitti({"bitti": False, "hata": hata_metni(e)}))

    def _isi(self): arka_plan(DG.youtube_baglan_isi, ok=self._bitti, hata=lambda e: None)

    def _bitti(self, r):
        if not shiboken6.isValid(self) or not isinstance(r, dict): return
        if r.get("calisiyor"): return
        self._t.stop(); self.vazgec.hide()
        if r.get("hata"): self.baglan.setEnabled(True); self._msg("Bağlanılamadı: " + str(r["hata"]) + " Tekrar deneyebilirsin.", K.tok("hata")); return
        self.sih.durum["youtube"] = True; self._msg("YouTube hesabın bağlandı ✓", K.tok("basari")); self.girildi(); self.sih.biten.add(A_YT); self.sih.oto_gec()

    def _vazgec(self): self._t.stop(); self.vazgec.hide(); self.baglan.setEnabled(self._dosya); self._msg("")



# ------------------------------------------------------------------ 4-5 Kick: elle yapılan adımlar
class ElleAdim(_Sayfa):
    """Kick'te elle yapılan adım: açıklama, Kick'te göreceğin yazılar, görsel yer tutucu, eylem düğmesi, 'Takıldın mı?', [Yaptım]."""
    def __init__(self, sih, anahtar):
        super().__init__(sih)
        baslik, acik, cipler, gorsel, eylem, takildin = KD.KICK_ADIMLARI[anahtar]
        self.ipucu_ileri = "Önce 'Yaptım' de."
        ic = QWidget(); v = QVBoxLayout(ic); v.setContentsMargins(0, 0, 8, 0); v.setSpacing(12)
        v.addWidget(_baslik(baslik)); v.addWidget(KD.ing_etiket(acik, "govde"))
        v.addWidget(etiket("Kick'te göreceğin yazı", "etiket", K.tok("metin3")))
        for kick, tr in cipler: v.addWidget(KD.cip(kick, tr))
        v.addWidget(SemaGorsel(*gorsel)); v.addWidget(_not(gorsel[1]))
        if eylem:
            b = Dugme(eylem[0], "birincil", "external-link", 40); b.clicked.connect(lambda: tarayici_ac(eylem[1])); v.addWidget(b, 0, Qt.AlignLeft)
        v.addWidget(KD.TakildinMi(takildin))
        self.yaptim = KD.YaptimSatiri(); self.yaptim.dugme.setProperty("tur", "ikincil"); self.yaptim.dugme.clicked.connect(self._yaptim); v.addWidget(self.yaptim)
        v.addStretch(1); self.v.addWidget(_kaydir(ic), 1)

    def _yaptim(self):
        self.yaptim.tamam_ata(True); self.sih.ileri_guncelle(); self.sih.oto_gec()

    def girildi(self):
        if self.sih.adim in self.sih.biten and not self.yaptim.tamam: self.yaptim.tamam_ata(True)

    def hazir(self): return self.yaptim.tamam


# ------------------------------------------------------------------ 6 Uygulama oluştur
class UygulamaAdimi(_Sayfa):
    """8 satırlık liste: her satırın kendi onay kutusu var; hepsi işaretlenmeden 'Yaptım' açılmaz."""
    def __init__(self, sih):
        super().__init__(sih); self.ipucu_ileri = "Önce satırları işaretle."
        self._gorsel_i = 0; self._sessiz = False
        ic = QWidget(); v = QVBoxLayout(ic); v.setContentsMargins(0, 0, 8, 0); v.setSpacing(8)
        v.addWidget(_baslik("Uygulama oluştur"))
        v.addWidget(_govde("Kick'in geliştirici sayfasında sırayla şunları yap. Her satırı yapınca kutusunu işaretle; sonuncuyu işaretleyince kendiliğinden sonraki adıma geçilir."))
        self.kutular, self.kopya_alanlari = [], {}
        for alan, tr, ac, deger in KD.UYGULAMA_SATIRLARI:
            w, kutu, ka = KD.kopya_satiri(alan, tr, ac, deger); v.addWidget(w); self.kutular.append(kutu); kutu.toggled.connect(self._degisti)
            if ka is not None: self.kopya_alanlari[deger if deger == "webhook" else alan] = ka
            if alan == "Scopes": v.addWidget(KD.izin_cipleri())
        v.addWidget(_not("Kick sayfayı dil ayarına göre İngilizce ya da Türkçe gösterir; ikisi de aşağıda yazıyor. Düğme adları değişmiş olabilir; en yakınını seç."))
        gh = QHBoxLayout(); gh.setSpacing(8)
        self.g_geri = Dugme("", "hayalet", "chevron-left", 36, "Önceki görsel"); self.g_ileri = Dugme("", "hayalet", "chevron-right", 36, "Sonraki görsel"); self.g_et = _not("")
        self.g_geri.clicked.connect(lambda: self._gorsel(-1)); self.g_ileri.clicked.connect(lambda: self._gorsel(1))
        gh.addWidget(self.g_geri); gh.addWidget(self.g_et, 1, Qt.AlignHCenter); gh.addWidget(self.g_ileri)
        self.gorsel_kutu = QVBoxLayout(); self.gorsel_kutu.setContentsMargins(0, 0, 0, 0); self._gy = None
        v.addLayout(self.gorsel_kutu); v.addLayout(gh); self._gorsel(0)
        v.addWidget(KD.TakildinMi(KD.UYGULAMA_TAKILDIN))
        self.yaptim = KD.YaptimSatiri(); self.yaptim.dugme.setProperty("tur", "ikincil"); self.yaptim.dugme.setEnabled(False)
        self.yaptim.dugme.setToolTip("Önce 8 satırın hepsini işaretle."); self.yaptim.dugme.clicked.connect(self._yaptim); v.addWidget(self.yaptim)
        v.addStretch(1); self.v.addWidget(_kaydir(ic), 1)

    def _gorsel(self, d):
        self._gorsel_i = (self._gorsel_i + d) % len(KD.UYGULAMA_GORSELLERI)
        if self._gy is not None: self.gorsel_kutu.removeWidget(self._gy); self._gy.deleteLater()
        self._gy = SemaGorsel(*KD.UYGULAMA_GORSELLERI[self._gorsel_i]); self.gorsel_kutu.addWidget(self._gy)
        self.g_et.setText(f"Şema {self._gorsel_i + 1} / {len(KD.UYGULAMA_GORSELLERI)}: " + KD.UYGULAMA_GORSELLERI[self._gorsel_i][1].split(": ", 1)[-1])

    def _degisti(self, *_):
        hepsi = all(k.isChecked() for k in self.kutular); self.yaptim.dugme.setEnabled(hepsi)
        if hepsi and not self._sessiz and not self.yaptim.tamam: self._yaptim()          # yalnız SON satır işaretlenince (hepsi tamam) ilerler

    def _yaptim(self):
        self.yaptim.tamam_ata(True); self.sih.ileri_guncelle(); self.sih.oto_gec()

    def webhook_ata(self, url):
        a = self.kopya_alanlari.get("webhook")
        if a is not None:
            a.setMetin(url or KD.ADRES_YOK, url or ""); a.dugme.setEnabled(bool(url))

    def girildi(self):
        if self.sih.adim in self.sih.biten and not self.yaptim.tamam:
            self._sessiz = True
            for k in self.kutular: k.setChecked(True)
            self._sessiz = False; self.yaptim.tamam_ata(True)
        if self.sih.durum["webhook"]: self.webhook_ata(self.sih.durum["webhook"]); return
        self.webhook_ata("")
        def is_():
            d = self.sih.sv_al().tailscale_durumu(False) or {}
            if d.get("funnel_acik") and d.get("webhook_url"): return d["webhook_url"]
            t = self.sih.sv_al().tunel_durum(); return (getattr(t, "webhook_url", "") or "") if getattr(t, "acik", False) else ""
        arka_plan(is_, ok=lambda u: shiboken6.isValid(self) and self.webhook_ata(u), hata=lambda e: None)

    def hazir(self): return self.yaptim.tamam


# ------------------------------------------------------------------ 7 Anahtarlar
class AnahtarAdimi(_Sayfa):
    def __init__(self, sih):
        super().__init__(sih); self.ipucu_ileri = "Anahtarları yapıştırıp 'Kaydet ve doğrula'ya bas; üç satır da yeşil olmalı."
        self._mesgul = False; self._tamam = False
        ic = QWidget(); v = QVBoxLayout(ic); v.setContentsMargins(0, 0, 8, 0); v.setSpacing(12)
        v.addWidget(_baslik("Anahtarlar"))
        v.addWidget(KD.ing_etiket("Kaydedince Kick sana iki değer gösterir: {Client ID|İstemci Kimliği} ve {Client Secret|İstemci Parolası}. İkisini sırayla kopyalayıp aşağıya yapıştır.", "govde"))
        v.addWidget(SemaGorsel("anahtarlar", "Kick'te Client ID (İstemci Kimliği) ve Client Secret (İstemci Parolası) değerlerinin gösterildiği yer"))
        v.addWidget(KD.ing_etiket("{Client ID|İstemci Kimliği}", "etiket", K.tok("metin3")))
        self.cid = QLineEdit(); self.cid.setPlaceholderText("Client ID · İstemci Kimliği"); self.cid.setAccessibleName("Client ID, İstemci Kimliği"); self.cid.setMinimumHeight(44); v.addWidget(self.cid)
        v.addWidget(KD.ing_etiket("{Client Secret|İstemci Parolası}", "etiket", K.tok("metin3")))
        sh = QHBoxLayout(); sh.setSpacing(8)
        self.gizli = QLineEdit(); self.gizli.setEchoMode(QLineEdit.Password); self.gizli.setPlaceholderText("Client Secret · İstemci Parolası"); self.gizli.setAccessibleName("Client Secret, İstemci Parolası"); self.gizli.setMinimumHeight(44); sh.addWidget(self.gizli, 1)
        self.goz = Dugme("", "ikincil", "eye", 44, "Gizli anahtarı göster"); self.goz.setCheckable(True); self.goz.toggled.connect(self._goz); sh.addWidget(self.goz); v.addLayout(sh)
        v.addWidget(KD.ing_etiket("{Client Secret|İstemci Parolası} bir şifredir; kimseye gönderme. Yalnız bu bilgisayarda saklanır.", "kucuk"))
        v.addWidget(KD.ing_etiket("Client Secret yanındaki \"Yeniden oluştur / Regenerate\" düğmesine BASMA: eski anahtar geçersiz olur, program chat alamaz.", "govde", K.tok("uyari")))
        self.kaydet = Dugme("Kaydet ve doğrula", "birincil", "shield-check", 40); self.kaydet.clicked.connect(self._dogrula); v.addWidget(self.kaydet, 0, Qt.AlignLeft)
        self.s1, self.s2, self.s3 = _dogrulama_satiri(), _dogrulama_satiri(), _dogrulama_satiri()
        for s in (self.s1, self.s2, self.s3): v.addWidget(s)
        self.hesap = None; self.hesap_yer = QVBoxLayout(); v.addLayout(self.hesap_yer)
        v.addWidget(KD.TakildinMi(KD.ANAHTAR_TAKILDIN)); v.addStretch(1); self.v.addWidget(_kaydir(ic), 1)
        self._bos()

    def ag_ata(self, var):
        self.kaydet.setEnabled(var and not self._mesgul); self.kaydet.setToolTip("" if var else "İnternet yok.")

    def _bos(self):
        self.s1.ayarla("eksik", "Anahtarlar doğrulanmadı."); self.s2.ayarla("eksik", "Chat bağlantısı denenmedi."); self.s3.ayarla("eksik", "Adres denenmedi.")

    def _goz(self, a):
        self.gizli.setEchoMode(QLineEdit.Normal if a else QLineEdit.Password); self.goz.ikon_ata("eye-off" if a else "eye"); self.goz.setToolTip("Gizli anahtarı gizle" if a else "Gizli anahtarı göster")

    def girildi(self):
        if self.sih.taklit or self._tamam: return
        def is_():
            from olayani import servis
            return {a["kimlik"]: a for a in servis.kurulum_durumu()}
        arka_plan(is_, ok=self._onceden, hata=lambda e: None)

    def _onceden(self, d):
        if not shiboken6.isValid(self) or self._tamam or self._mesgul: return
        if d.get("kick_anahtar", {}).get("tamam"):
            self._sonuc_yaz(True, "", d.get("webhook", {}).get("tamam", False), onceden=True)

    def _dogrula(self):
        i, g = self.cid.text().strip(), self.gizli.text().strip()
        if not i or not g:
            self.s1.ayarla("hata", "Client ID · İstemci Kimliği ve Client Secret · İstemci Parolası alanlarını doldur, sonra tekrar bas."); return
        self._mesgul = True; self.kaydet.yukleniyor(True)
        for s, m in ((self.s1, "Anahtarlar Kick'e soruluyor…"), (self.s2, "Chat bağlantısı bekleniyor…"), (self.s3, "Adres bekleniyor…")): s.ayarla("bekliyor", m)
        if self.sih.taklit:
            QTimer.singleShot(700, lambda: self._bitti({"gecerli": True, "hata_metni": ""}, True)); return
        def is_():
            from olayani import servis
            r = servis.kick_anahtar_dogrula_ve_kaydet(i, g)
            adres = False
            if r.get("gecerli"):
                try: adres = bool({a["kimlik"]: a for a in servis.kurulum_durumu()}.get("webhook", {}).get("tamam"))
                except Exception: adres = False
            return r, adres
        arka_plan(is_, ok=lambda x: self._bitti(*x), hata=lambda e: self._bitti({"gecerli": False, "hata_metni": "İnternet yok. Bağlantını kontrol edip tekrar dene."}, False))

    def _bitti(self, r, adres):
        if not shiboken6.isValid(self): return
        self._mesgul = False; self.kaydet.yukleniyor(False)
        self._sonuc_yaz(bool(r.get("gecerli")), r.get("hata_metni", ""), bool(adres))

    def _sonuc_yaz(self, gecerli, hata, adres, onceden=False):
        if not gecerli:
            m = (hata or "").lower()
            self.s1.ayarla("hata", "İnternet yok. Bağlantını kontrol edip tekrar dene." if ("ulaşılamadı" in m or "zaman aşımı" in m) else "Client ID · İstemci Kimliği ya da Client Secret · İstemci Parolası yanlış. Kick'ten tekrar kopyala.")
            self.s2.ayarla("eksik", "Anahtarlar doğru olunca denenir."); self.s3.ayarla("eksik", "Anahtarlar doğru olunca denenir.")
            self.sih.durum["kick"] = False; self._tamam = False
        else:
            self.s1.ayarla("tamam", "Anahtarlar doğru." + (" (daha önce doğrulanmış)" if onceden else "")); self.s2.ayarla("tamam", "Chat bağlantısı çalışıyor.")
            if adres: self.s3.ayarla("tamam", "Adres Kick'e ulaşıyor.")
            else: self.s3.ayarla("hata", "Adres Kick'e ulaşmıyor. Sol listeden 3. adıma dönüp tekrar dene.")
            self.sih.durum["kick"] = True; self._tamam = bool(adres)
            if self.hesap is None:
                self.hesap = KickHesapKarti(self.sih.sv_al, self.sih.toast); self.hesap_yer.addWidget(self.hesap)
            self.cid.clear(); self.gizli.clear()
        self.sih.ileri_guncelle()
        if gecerli and adres and not onceden: self.sih.oto_gec()

    def hazir(self): return self._tamam


# ------------------------------------------------------------------ 8 Yayıncı ekle
class YayinciAdimi(_Sayfa):
    def __init__(self, sih):
        super().__init__(sih); self.ipucu_ileri = "En az bir yayıncı ekle."
        self.liste = []; self._mesgul = False
        self.v.addWidget(_baslik("Yayıncı ekle")); self.v.addWidget(_govde("Chat'ini dinlemek istediğin yayıncının Kick kullanıcı adını yaz."))
        h = QHBoxLayout(); h.setSpacing(8)
        self.ad = QLineEdit(); self.ad.setPlaceholderText("ör. kullanici_adi"); self.ad.setAccessibleName("Kick kullanıcı adı"); self.ad.setMinimumHeight(44); self.ad.returnPressed.connect(self._ekle); h.addWidget(self.ad, 1)
        self.ekle_d = Dugme("Ekle", "birincil", "plus", 40); self.ekle_d.clicked.connect(self._ekle); h.addWidget(self.ekle_d); self.v.addLayout(h)
        self.durum = _dogrulama_satiri(); self.v.addWidget(self.durum)
        self.satirlar = QVBoxLayout(); self.satirlar.setSpacing(0); self.v.addLayout(self.satirlar)
        self.hazir_et = _dogrulama_satiri(); self.v.addWidget(self.hazir_et); self.v.addStretch(1)
        self._yaz()

    def ag_ata(self, var):
        self.ekle_d.setEnabled(var and not self._mesgul); self.ekle_d.setToolTip("" if var else "İnternet yok.")

    def girildi(self):
        if self.sih.taklit: return
        def is_():
            from olayani import servis
            return list(servis.ayarlari_oku().yayincilar)
        arka_plan(is_, ok=self._liste_geldi, hata=lambda e: None)

    def _liste_geldi(self, l):
        if shiboken6.isValid(self): self.liste = list(l); self._yaz(); self.sih.ileri_guncelle()

    def _yaz(self):
        from .ortak.bilesenler2 import temizle
        temizle(self.satirlar)
        for ad in self.liste:
            w = QFrame(); w.setObjectName("YaySatir"); w.setStyleSheet(f"QFrame#YaySatir{{border:none; border-bottom:1px solid {K.tok('ayrac')}; background:transparent;}}")
            r = QHBoxLayout(w); r.setContentsMargins(0, 4, 0, 4); r.setSpacing(8)
            r.addWidget(etiket(ad, "govde_vurgu")); r.addStretch(1)
            r.addWidget(etiket("Eklendi", "kucuk", K.tok("basari")))
            b = Dugme("Çıkar", "ikincil", None, 36); b.clicked.connect(lambda _=False, a=ad: self._cikar(a)); b.setEnabled(not self._mesgul)
            r.addWidget(b); self.satirlar.addWidget(w)
        if self.liste: self.hazir_et.ayarla("tamam", "Dinleme hazır. Program açılınca bu yayıncıların chat'ine abone olur.")
        else: self.hazir_et.ayarla("eksik", "Henüz yayıncı yok.")

    def _ekle(self):
        a = self.ad.text().strip()
        if not a or self._mesgul: return
        self._mesgul = True; self.ekle_d.yukleniyor(True); self.durum.ayarla("bekliyor", "Kick'te aranıyor…"); self._yaz()   # iş sürerken Çıkar kapalı (yarış olmasın)
        if self.sih.taklit:
            QTimer.singleShot(500, lambda: self._ok(a.lower(), None)); return
        def is_():
            from olayani import servis
            d, _s = servis.yayinci_ekle(a); return d.ad
        arka_plan(is_, ok=lambda ad: self._ok(ad, None), hata=self._hata)

    def _ok(self, ad, _):
        if not shiboken6.isValid(self): return
        self._mesgul = False; self.ekle_d.yukleniyor(False)
        if ad not in self.liste: self.liste.append(ad)
        self.ad.clear(); self.durum.ayarla("tamam", "Bulundu ve eklendi."); self._yaz(); self.sih.ileri_guncelle(); self.sih.oto_gec()

    def _hata(self, e):
        if not shiboken6.isValid(self): return
        self._mesgul = False; self.ekle_d.yukleniyor(False); self.ag_ata(self.sih.cevrimici); self._yaz()
        m = getattr(e, "mesaj", None) or str(e)
        if "zaten" in m.lower(): self.durum.ayarla("uyari", "Bu yayıncı zaten listede.")
        elif "bulunamad" in m.lower() or "yalnız harf" in m.lower(): self.durum.ayarla("hata", "Bu adla yayıncı bulunamadı. Kick'teki kullanıcı adını kontrol et.")
        else: self.durum.ayarla("hata", hata_metni(e) + " İnternetini kontrol edip tekrar dene.")

    def _cikar(self, ad):
        if self._mesgul: return                     # ekleme sürerken çıkarma yok: sonra biten ekleme çıkarılanı geri koymasın
        if self.sih.taklit:
            self.liste = [x for x in self.liste if x != ad]; self._yaz(); self.sih.ileri_guncelle(); return
        def is_():
            from olayani import servis
            servis.yayinci_cikar(ad); return ad
        self._mesgul = True; self.ag_ata(self.sih.cevrimici); self._yaz()
        def bitti(a):
            if not shiboken6.isValid(self): return
            self._mesgul = False; self.ag_ata(self.sih.cevrimici)
            if a in self.liste: self.liste.remove(a)
            self._yaz(); self.sih.ileri_guncelle()
        arka_plan(is_, ok=bitti, hata=self._hata)

    def hazir(self): return bool(self.liste)


# ------------------------------------------------------------------ 10 Hazır
class HazirAdimi(_Sayfa):
    def __init__(self, sih):
        super().__init__(sih); self._mesgul = False; self._hazir = False
        self.v.addWidget(_baslik("Hazır")); self.baslik_alt = _govde("Kontrol ediliyor…"); self.v.addWidget(self.baslik_alt)
        self.satirlar = {}
        for k, ad in (("araclar", "Gerekli araçlar"), ("modeller", "Yapay zekâ modelleri"), ("webhook", "Sabit adres"), ("kick_anahtar", "Kick anahtarları"), ("yayinci", "Yayıncı"), ("youtube", "YouTube (isteğe bağlı)")):
            r = _dogrulama_satiri(); self.satirlar[k] = (r, ad); self.v.addWidget(r); r.ayarla("eksik", ad)
        self.v.addStretch(1)
        h = QHBoxLayout(); self.ac = Dugme("Programı aç", "birincil", "check", 44); self.ac.setEnabled(False); self.ac.clicked.connect(lambda: self.sih.bitir(True)); h.addWidget(self.ac); h.addStretch(1); self.v.addLayout(h)
        self.neden = _not(""); self.v.addWidget(self.neden)
        self._t = QTimer(self); self._t.setInterval(3000); self._t.timeout.connect(self._tik)

    def hideEvent(self, e): super().hideEvent(e); self._t.stop()

    def girildi(self): self._tik(); self._t.start()

    def _tik(self):
        if self._mesgul or not shiboken6.isValid(self): return
        if self.sih.taklit:
            self._geldi([{"kimlik": k, "baslik": a, "tamam": True, "ayrinti": "", "istege_bagli": k == "youtube"} for k, (_r, a) in self.satirlar.items()]); return
        self._mesgul = True
        def is_():
            from olayani import servis
            return servis.kurulum_durumu()
        arka_plan(is_, ok=self._geldi, hata=lambda e: setattr(self, "_mesgul", False))

    def _geldi(self, adimlar):
        self._mesgul = False
        if not shiboken6.isValid(self): return
        eksik = []
        for a in adimlar:
            s = self.satirlar.get(a["kimlik"])
            if s is None: continue
            r, ad = s
            if a["tamam"]: r.ayarla("tamam", f"{ad}: hazır.")
            elif a.get("istege_bagli"): r.ayarla("eksik", f"{ad}: bağlanmadı (isteğe bağlı).")
            else: r.ayarla("hata", f"{ad}: {a.get('ayrinti') or 'tamamlanmadı'}"); eksik.append(ad)
        self._hazir = not eksik; self.ac.setEnabled(self._hazir)
        self.baslik_alt.setText("Her şey hazır. Program şimdi chat'i dinlemeye başlayacak." if self._hazir else "Birkaç şey eksik. Eksikleri bitirince düğme açılır.")
        self.neden.setText("" if self._hazir else "Eksik olan adıma sol listeden dönebilirsin; modeller iniyorsa bitmesini bekle.")
        self.sih.ileri_guncelle()

    def hazir(self): return self._hazir
