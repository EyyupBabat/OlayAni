"""Edit Konsolu üst şerit: tek satır, 48 px.
[Böl] [Sil] [Çoğalt] | [+ Altyazı ✦] [+ Yazı ✦] [+ Yorum ✦] [+ Kanca ✦] | Yerleşim: [✓ Oyun] [Kamera] [Chat] | [Yüzü bul] [Otomatik kadraj]
Dar alanda ÖNCE bütün düğmeler yalnız simgeye iner (ipucu kalır); simgeler bile sığmazsa sondan başlayarak [⋯ Daha fazla] menüsüne taşınır."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QPushButton, QWidget

from arayuz.edit.edit_depo import ik
from arayuz.edit.yardimcilar import AiDugme
from arayuz.ortak import tema as T

# (anahtar, metin, ikon, ipucu)
EYLEMLER = [("bol", "Böl", "scissors", "Oynatma çizgisinden böl (S)"), ("sil", "Sil", "trash-2", "Seçiliyi sil (Delete)"),
            ("cogalt", "Çoğalt", "copy", "Seçiliyi çoğalt (Ctrl+D)")]
# ekleme düğmeleri: (anahtar, metin, ikon, ipucu, ai anahtarı, ai ipucu)
EKLEMELER = [("altyazi_ekle", "Altyazı", "captions", "Oynatma çizgisine altyazı ekle", "altyazi", "Altyazıyı otomatik üret (konuşmadan)"),
             ("yazi_ekle", "Yazı", "type", "Oynatma çizgisine yazı ekle", "yazi", "Yazıyı otomatik öner"),
             ("yorum_ekle", "Yorum", "message-square", "Yorum ekle (Ctrl+Shift+Y)", "yorum", "Yorumları chat'ten otomatik seç"),
             ("kanca_ekle", "Kanca", "zap", "Kancayı (açılış parçası) ekle / geri getir", "kanca", "Kancayı otomatik üret")]
YERLESIM_SECENEKLERI = [("oyun", "Oyun", "gamepad-2", "Oyun görüntüsü her zaman vardır"),
                        ("kamera", "Kamera", "video", "Kamera (webcam) kutusu: Short'ta üstte"),
                        ("chat", "Chat", "message-square", "Chat kutusu: Short'ta altta")]
BOY = 36


class _Ayrac(QFrame):
    def __init__(self):
        super().__init__()
        self.setFixedSize(1, 24)
        self.setStyleSheet(f"background:{T.tok('ayrac')};")


class _Dugme(QPushButton):
    """Metinli/yalnız simgeli iki hali olan şerit düğmesi."""

    def __init__(self, metin, ikon_ad, ipucu, on_ek="", kontrol=False):
        super().__init__()
        self._metin, self._on, self._ikon_ad = metin, on_ek, ikon_ad
        self.setProperty("tur", "hayalet")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(BOY)
        self.setIconSize(QSize(18, 18))
        self.setToolTip(ipucu)
        self.setAccessibleName(ipucu)
        self.setCheckable(kontrol)
        self.kucuk_ata(False)
        self.boya()

    def boya(self, renk=None):
        self.setIcon(ik(self._ikon_ad, 18, renk or T.tok("metin1")))

    def kucuk_ata(self, k):
        if k:
            self.setText("")
            self.setFixedWidth(BOY + 4)
        else:
            self.setText(f" {self._on}{self._metin}")
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setFixedWidth(self.sizeHint().width() + 6)


class _Yerlesim(QWidget):
    """[✓ Oyun] [Kamera] [Chat] işaretli seçenekler. Oyun sabit (kapatılamaz); Kamera ve Chat bağımsız."""
    degisti = Signal(bool, bool)             # kamera, chat
    bilgi = Signal(str)

    def __init__(self):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.d = {}
        for ad, metin, ikon_ad, ip in YERLESIM_SECENEKLERI:
            b = _Dugme(metin, ikon_ad, ip, kontrol=True)
            b.setProperty("tur", "yerlesim")
            if ad == "oyun":
                b.setChecked(True)
                b.setEnabled(True)
                b.clicked.connect(lambda _=False, x=b: self._oyun_tik(x))
            else:
                b.clicked.connect(lambda _=False: None if self._kilit else self.degisti.emit(self.d["kamera"].isChecked(), self.d["chat"].isChecked()))
            self.d[ad] = b
            h.addWidget(b)
        self._kilit = False
        self.boya()

    def _oyun_tik(self, b):
        """Oyun her zaman vardır: Kamera/Chat işaretliyse "yalnız oyun"a döner, değilse nedenini söyler."""
        b.setChecked(True)
        if self.d["kamera"].isChecked() or self.d["chat"].isChecked():
            self.degisti.emit(False, False)
        else:
            self.bilgi.emit("Oyun görüntüsü Short'ta her zaman vardır. Kamera ya da Chat işaretleyerek ekleyebilirsin.")

    def boya(self):
        y, v, a = T.tok("yuzey2"), T.tok("vurgu_metin"), T.tok("ayrac")
        self.setStyleSheet(
            f"QPushButton[tur=\"yerlesim\"] {{ background:transparent; color:{T.tok('metin1')}; border:1px solid transparent; border-radius:{T.R_DUGME}px; padding:0 8px; }}"
            f"QPushButton[tur=\"yerlesim\"]:hover {{ background:{T.tok('yuzey3')}; }}"
            f"QPushButton[tur=\"yerlesim\"]:checked {{ background:{T.rgba('vurgu', .14)}; color:{v}; border:1px solid {v}; }}")
        for ad, b in self.d.items():
            b.boya(v if b.isChecked() else T.tok("metin1"))

    def ata(self, kamera, chat):
        self._kilit = True
        self.d["kamera"].setChecked(bool(kamera))
        self.d["chat"].setChecked(bool(chat))
        self._kilit = False
        self.boya()

    def kucuk_ata(self, k):
        for b in self.d.values():
            b.kucuk_ata(k)


class Serit(QFrame):
    eylem = Signal(str)
    kamera_istendi = Signal(bool)            # eski uyum: kamera aç/kapat
    yerlesim_istendi = Signal(bool, bool)    # (kamera, chat)
    yuz_istendi = Signal()
    kadraj_istendi = Signal()                # otomatik kadrajla (oyun)
    ai_istendi = Signal(str)                 # "altyazi" | "yazi" | "yorum" | "kanca"
    ipucu_ver = Signal(str)
    studyo = Signal()

    def _tema_sinyali(self, *_):
        self._boya()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("EditSerit")
        self.setFixedHeight(48)
        self._boya()
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 0, 8, 0)
        h.setSpacing(4)
        self._ogeler = []                         # (widget, menü metni, geri çağrı) — sondan taşınır
        self._dugmeler = []                       # _Dugme (kucuk_ata ile simgeye iner)
        self.dugmeler = {}
        self.ai = {}
        for ad, metin, ikon, ip in EYLEMLER:
            b = _Dugme(metin, ikon, ip)
            b.clicked.connect(lambda _=False, a=ad: self.eylem.emit(a))
            self.dugmeler[ad] = b
            self._dugmeler.append(b)
            self._ekle(h, b, metin, lambda a=ad: self.eylem.emit(a))
        self._ayrac(h)
        for ad, metin, ikon, ip, ai_ad, ai_ip in EKLEMELER:
            b = _Dugme(metin, ikon, ip, on_ek="+ ")
            b.clicked.connect(lambda _=False, a=ad: self.eylem.emit(a))
            self.dugmeler[ad] = b
            self._dugmeler.append(b)
            a = AiDugme(ai_ip)
            a.setFixedSize(32, BOY)
            a.clicked.connect(lambda _=False, x=ai_ad: self.ai_istendi.emit(x))
            self.ai[ai_ad] = a
            kap = QWidget()
            kh = QHBoxLayout(kap)
            kh.setContentsMargins(0, 0, 0, 0)
            kh.setSpacing(0)
            kh.addWidget(b)
            kh.addWidget(a)
            self._ekle(h, kap, metin + " ekle", lambda x=ad: self.eylem.emit(x))
        self._ayrac(h)
        self.yer = _Yerlesim()
        self.yer.bilgi.connect(self.ipucu_ver)
        self.yer.degisti.connect(lambda k, c: self.yerlesim_istendi.emit(k, c))
        self.yer.degisti.connect(lambda k, c: self.kamera_istendi.emit(k))
        self._ekle(h, self.yer, "Yerleşim (kamera / chat)", self._yerlesim_menu)
        self.b_yuz = _Dugme("Yüzü bul", "eye", "Kamera kutusunu yüze oturt")
        self.b_yuz.clicked.connect(self.yuz_istendi)
        self._dugmeler.append(self.b_yuz)
        self._ekle(h, self.b_yuz, "Yüzü bul", self.yuz_istendi.emit)
        self.b_kadraj = _Dugme("Otomatik kadraj", "crop", "Oyun kutusunu görüntüdeki asıl alana oturt (kare olup ortalar)")
        self.b_kadraj.clicked.connect(self.kadraj_istendi)
        self._dugmeler.append(self.b_kadraj)
        self._ekle(h, self.b_kadraj, "Otomatik kadraj", self.kadraj_istendi.emit)
        h.addStretch(1)
        self.b_daha = _Dugme("Daha fazla", "ellipsis", "Sığmayan eylemler")
        self.b_daha.kucuk_ata(True)
        self.b_daha.clicked.connect(self._daha_menu)
        self.b_daha.hide()
        h.addWidget(self.b_daha)
        self._kilit = False
        self._yorum_secili = False
        self._yer_kamera = False
        self._tasan = []
        self._kucuk = False
        self._hesapla_tam()
        T.temaDegisti.connect(self._tema_sinyali)

    @property
    def kamera_sw(self):          # eski uyum (testler): kamera işaretli mi
        return self.yer.d["kamera"]

    def _boya(self):
        self.setStyleSheet(f"QFrame#EditSerit {{ background:{T.tok('yuzey1')}; border-bottom:1px solid {T.tok('ayrac')}; }}")
        if hasattr(self, "yer"):
            self.yer.boya()
            for b in self._dugmeler + [self.b_daha]:
                b.boya()

    def _ayrac(self, h):
        a = _Ayrac()
        h.addWidget(a)
        self._ogeler.append((a, None, None))

    def _ekle(self, h, w, menu_metni, cb):
        h.addWidget(w)
        self._ogeler.append((w, menu_metni, cb))

    # ------------------------------------------------------------ durum
    def yorum_secili(self, a, giris=None):          # eski arayüz uyumu
        self._yorum_secili = a

    def kamera_ata(self, acik, var, chat=None):
        """Yerleşim işaretleri (sinyal yaymadan) ve [Yüzü bul] etkinliği."""
        self._kilit = True
        self.yer.ata(acik, self.yer.d["chat"].isChecked() if chat is None else chat)
        self._kilit = False
        self._yer_kamera = bool(acik)
        self.b_yuz.setEnabled(bool(acik))
        self.b_yuz.setToolTip("Kamera kutusunu yüze oturt" if acik else "Önce Kamera'yı işaretle")

    def ai_calisiyor(self, ad, a):
        if ad == "kadraj":
            self.b_kadraj.setEnabled(not a)
        if ad in self.ai:
            self.ai[ad].calisiyor_ata(a)

    def kanca_var_ata(self, var):
        b = self.dugmeler["kanca_ekle"]
        b.setToolTip("Kanca zaten var; çizelgede düzenleyebilirsin" if var else "Kancayı (açılış parçası) ekle / geri getir")

    def _yerlesim_menu(self):
        m = QMenu(self)
        for ad, metin, _i, ip in YERLESIM_SECENEKLERI[1:]:
            a = m.addAction(metin)
            a.setCheckable(True)
            a.setChecked(self.yer.d[ad].isChecked())
            a.triggered.connect(lambda _=False, x=ad: self.yer.d[x].click())
        m.exec(self.mapToGlobal(self.rect().bottomLeft()))

    # ------------------------------------------------------------ taşma: önce simge, sonra sondan "Daha fazla" menüsü
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._duzenle()

    def _hesapla_tam(self):
        self._kucuk_uygula(False)

    def _kucuk_uygula(self, k):
        self._kucuk = k
        for b in self._dugmeler:
            b.kucuk_ata(k)
        self.yer.kucuk_ata(k)

    def _gerekli(self):
        return sum(w.sizeHint().width() + 4 for w, _m, _c in self._ogeler if not w.isHidden()) + 16

    def _duzenle(self):
        for w, _m, _c in self._ogeler:
            w.setVisible(True)
        self._tasan = []
        self._kucuk_uygula(False)
        if self._gerekli() > self.width():
            self._kucuk_uygula(True)
        sirali = [o for o in reversed(self._ogeler) if o[1] is not None]
        i = 0
        while self._gerekli() + (self.b_daha.sizeHint().width() if self._tasan else 0) > self.width() and i < len(sirali):
            sirali[i][0].setVisible(False)
            self._tasan.append(sirali[i])
            i += 1
        self.b_daha.setVisible(bool(self._tasan))
        onceki_ayrac = True                    # baştaki ve art arda ayraçlar gizlenir
        for w, m, _c in self._ogeler:
            if w.isHidden():
                continue
            if m is None:
                w.setVisible(not onceki_ayrac)
                onceki_ayrac = True
            else:
                onceki_ayrac = False
        for w, m, _c in reversed(self._ogeler):
            if w.isHidden():
                continue
            if m is None:
                w.setVisible(False)
            else:
                break

    def _daha_menu(self):
        m = QMenu(self)
        for w, metin, cb in reversed(self._tasan):
            m.addAction(metin, cb)
        m.exec(self.b_daha.mapToGlobal(self.b_daha.rect().bottomLeft()))
