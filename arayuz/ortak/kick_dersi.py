"""Kick rehberi (docs/tasarim.md v5.5): 4-7. adımların metinleri ve ortak gövde bileşenleri. Gizli değer içermez.
Kick'in (ve Tailscale/Google'ın) sayfası İngilizce: ekranda geçen her İngilizce ad 'İngilizce (Türkçe)' biçiminde yazılır (ing_tr / {EN|TR} işareti).
Kesin bilgiler (araştırmayla doğrulandı): kick.com/settings/developer (Hesap Ayarları → Developer sekmesi), iki adımlı doğrulama (2FA) açık olmalı,
uygulama oluşunca Client ID + Client Secret üretilir, 'Enable Webhooks' anahtarı + 'Webhook URL' kutusu bu sayfadan girilir (mevcut uygulama 'Edit' ile düzenlenir),
gerekli izin events:subscribe (chat:write gerekmez)."""
from __future__ import annotations

import html
import re

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import f2_tok as K
from . import tema as T
from .bilesenler import Dugme
from .bilesenler2 import KopyalaAlani, dugme_kilitle, etiket
from .ikon import piksel
from .rehber_bilesenleri import SemaGorsel

KICK_ANA = "https://kick.com"
KICK_PANEL = "https://kick.com/settings/developer"
REDIRECT = "http://localhost:8765/kick/geri"
UYGULAMA_ADI = "Olay Ani Otomasyon"
UYGULAMA_ACIKLAMA = "Kendi yayın chat'ime bakan kişisel araç"
ADRES_YOK = "Adres henüz hazır değil: önce 'Sabit adres' adımını bitir."


# ---- İngilizce (Türkçe) gösterimi: panelde geçen İngilizce ad kalın + kod yazısı, Türkçesi parantez içinde soluk.
def _tr_goster(tr):
    """Türkçe kısım parantez içeriyorsa iç içe parantez olmasın diye ' · ' ile ayrılır, yoksa '(TR)'."""
    return f"· {tr}" if "(" in tr else f"({tr})"


def ing_tr(en, tr=""):
    """-> HTML parçası: <b><code>EN</code></b> (<soluk>TR</soluk>). Rich-text QLabel içinde kullanılır."""
    h = f'<span style="font-family:monospace; font-weight:600; color:{K.tok("metin1")};">{html.escape(en, quote=False)}</span>'
    return h + (f' <span style="color:{K.tok("metin3")};">{html.escape(_tr_goster(tr), quote=False)}</span>' if tr else "")


_ISARET = re.compile(r"\{([^{}|]+)\|([^{}|]*)\}")


def ing_metin(sablon):
    """Düz metindeki {İngilizce|Türkçe} işaretlerini ing_tr HTML'ine çevirir; kalan metin güvenle kaçırılır."""
    parcalar, son = [], 0
    for m in _ISARET.finditer(sablon):
        parcalar.append(html.escape(sablon[son:m.start()], quote=False))
        parcalar.append(ing_tr(m.group(1), m.group(2)))
        son = m.end()
    parcalar.append(html.escape(sablon[son:], quote=False))
    return "".join(parcalar)


def duz_metin(sablon):
    """{EN|TR} işaretli metnin düz karşılığı: 'EN (TR)'."""
    return _ISARET.sub(lambda m: f"{m.group(1)} {_tr_goster(m.group(2))}" if m.group(2) else m.group(1), sablon)


def ing_etiket(sablon, tip="govde", renk=None, kelime=True):
    """{EN|TR} işaretli şablondan zengin metinli etiket."""
    l = etiket(ing_metin(sablon), tip, renk or K.tok("metin2"), kelime=kelime)
    l.setTextFormat(Qt.RichText)

    def yenile(*_):                                  # tema değişince satır içi renkler (HTML) yeniden hesaplanır
        if shiboken6.isValid(l): l.setText(ing_metin(sablon))
    T.temaDegisti.connect(yenile)
    return l


# 4. 5. adımlar: (başlık, açıklama, [(Kick'te yazan, Türkçe karşılığı)], şema (anahtar, alt yazı), eylem (etiket, url) | None, takıldın mı [(sorun, çözüm)])
KICK_ADIMLARI = {
    "gir": ("Kick'e gir",
            "kick.com'a tarayıcıdan gir ve hesabınla oturum aç. Kick, geliştirici bölümünü yalnız iki adımlı doğrulaması ({2FA|iki adımlı doğrulama}) açık hesaplara gösterir; "
            "kapalıysa {Settings|Ayarlar} içindeki güvenlik bölümünden bir kez aç (telefondaki doğrulama uygulamasıyla onaylarsın).",
            [("Settings", "Ayarlar"), ("Security", "Güvenlik"), ("Two-Factor Authentication / 2FA", "İki adımlı doğrulama")],
            ("gir", "Şema: 1 profil resmin, 2 Settings (Ayarlar) → Security (Güvenlik), 3 iki adımlı doğrulama anahtarı açık olmalı"),
            ("kick.com'u aç", KICK_ANA),
            [("Giriş yapamıyorum.", "Kick'in kendi 'şifremi unuttum' bağlantısını kullan. Programın bunda yapabileceği bir şey yok."),
             ("İki adımlı doğrulamayı nerede açarım?", "Kick'te profil resmin → {Settings|Ayarlar} → güvenlik ile ilgili bölüm. Adı değişmiş olabilir; {Two-Factor|İki adımlı} ya da {2FA|iki adımlı doğrulama} yazanı ara."),
             ("Doğrulama kodu telefonuma gelmiyor.", "Telefondaki doğrulama uygulamasını (ör. Google Authenticator) aç; kod orada üretilir, SMS gelmeyebilir.")]),
    "gelistirici": ("Geliştirici sayfasını aç",
                    "Sağ üstte profil resmin → {Settings|Ayarlar} → {Developer|Geliştirici} sekmesi. Aşağıdaki düğme doğrudan o sayfayı açar.",
                    [("Settings", "Ayarlar"), ("Developer", "Geliştirici")],
                    ("gelistirici", "Şema: 1 profil resmin, 2 Settings (Ayarlar), 3 Developer (Geliştirici) sekmesi"),
                    ("Kick geliştirici sayfasını aç", KICK_PANEL),
                    [("{Developer|Geliştirici} sekmesi görünmüyor.", "İki adımlı doğrulaman kapalı olabilir; önceki adıma dönüp aç, sonra sayfayı yenile."),
                     ("Sayfa 'giriş yap' diyor.", "Tarayıcıda kick.com'a girmediysen önce gir, sonra düğmeye tekrar bas.")]),
}

# 6. adım: (Kick'te alan çipi, Türkçe karşılığı, ne yapılır / yazılır, kopyalanacak değer: None | metin | "webhook")
UYGULAMA_SATIRLARI = [
    ("Create new", "Yeni oluştur", "Bas. (Daha önce uygulama açtıysan yenisini açma: yanındaki {Edit|Düzenle} düğmesine bas.)", None),
    ("App name", "Uygulama Adı", UYGULAMA_ADI + " (istediğin başka bir ad da olur)", UYGULAMA_ADI),
    ("Description", "Uygulama Açıklaması", UYGULAMA_ACIKLAMA, UYGULAMA_ACIKLAMA),
    ("Redirect URL", "URL Yönlendirme", "Aynen yapıştır; bir harfi bile değişmesin.", REDIRECT),
    ("Enable webhooks", "Web kancalarını etkinleştirin (webhooks)", "Aç ({On|Açık}). Açınca altında bir adres kutusu çıkar.", None),
    ("Webhook URL", "Webhook adresi", "3. adımdaki sabit adres (aşağıda hazır).", "webhook"),
    ("Scopes", "Talep Edilen Kod Blokları (Scope)", "Aşağıdaki üç kutuyu işaretle; hepsi aşağıda yazıyor. Kick bunları kod olarak değil cümle olarak gösterebilir.", None),
    ("Create App", "Uygulama Oluştur", "Bas. Hata yazarsa kırmızı alanı düzeltip tekrar bas.", None),
]
IZINLER = ["user:read", "channel:read", "events:subscribe"]
# (kod, Kick İngilizce yazısı, Kick Türkçe yazısı, not, vurgulu mu)
IZIN_SATIRLARI = [
    ("user:read", "Read user information (including email address)", "Kullanıcı bilgilerini okuyun (e-posta adresi dahil)", "Zaten işaretli gelir, dokunma.", False),
    ("channel:read", "Read channel information", "Kanal bilgilerini okuyun", "", False),
    ("events:subscribe", "Subscribe to events (read chat feed, follows, subscribers, gifts)",
     "Etkinlik akışına abone olun (sohbet akışını okuma, takip etme, aboneler, hediyeler)", "EN ÖNEMLİSİ: chat'i bu izin okur. Bunu atlama.", True),
]
IZIN_UYARI = "Başka hiçbir kutuyu işaretleme (\"Sohbet akışına yaz / Write to chat, chat:write\" dahil)."
UYGULAMA_GORSELLERI = [("alanlar", "Şema: 1 App name (Uygulama Adı), 2 Description (Uygulama Açıklaması), 3 Redirect URL (URL Yönlendirme) kutuları"),
                       ("webhook", "Şema: 1 Enable webhooks (Web kancalarını etkinleştirin) anahtarı açık, 2 Webhook URL (Webhook adresi) kutusu"),
                       ("izinler", "Şema: Scopes (Talep Edilen Kod Blokları): 1-3 işaretlenecek üç kutu; chat:write işaretlenmez"),
                       ("olustur", "Şema: 1 Create App (Uygulama Oluştur) düğmesi")]
UYGULAMA_TAKILDIN = [("{Redirect URL|URL Yönlendirme} kabul edilmiyor.", "Adresi kopyalayıp yapıştır; başında/sonunda boşluk ya da fazladan eğik çizgi kalmasın."),
                     ("{Enable webhooks|Web kancalarını etkinleştirin} görünmüyor.", "Uygulamayı kaydettikten sonra {Edit|Düzenle} ile aç; bazen kayıttan sonra çıkar."),
                     ("{Webhook URL|Webhook adresi} hata veriyor.", "Adres https:// ile başlamalı. 3. adımda adres hazır değilse önce onu bitir."),
                     ("Kick'in sayfası Türkçe ya da İngilizce.", "Kick sayfayı dil ayarına göre gösterir; ikisi de yazıyor. Düğme adları değişmiş olabilir; en yakınını seç.")]
ANAHTAR_TAKILDIN = [("{Client Secret|İstemci Parolası}'ı göremiyorum.", "Kick bazen yalnız oluşturulurken bir kez gösterir. Göremezsen uygulamayı {Edit|Düzenle} ile açıp yeni anahtar üret."),
                    ("'Anahtarlar yanlış' diyor.", "Kopyalarken baş/son boşluk kalmış olabilir ya da iki değer yer değiştirmiş olabilir. Kick'ten tekrar kopyala."),
                    ("Gizli anahtarı kime vermeliyim?", "Kimseye. Yalnız bu bilgisayarda saklanır; bir şifre gibi davran.")]


def cip(kick_yazisi, tr=""):
    """Kick'te göreceğin yazı: seçilebilir/kopyalanabilir kod çipi (İngilizce, kalın) + soluk (Türkçe)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    l = QLabel(kick_yazisi)
    l.setTextInteractionFlags(Qt.TextSelectableByMouse)
    l.setStyleSheet(f"font-family:monospace; font-size:12px; font-weight:600; color:{K.tok('metin1')}; background:{K.tok('yuzey2')}; border:1px solid {K.tok('ayrac')}; border-radius:6px; padding:4px 8px;")
    h.addWidget(l)
    if tr:
        h.addWidget(etiket(_tr_goster(tr), "kucuk", K.tok("metin3")))
    h.addStretch(1)
    return w


class TakildinMi(QFrame):
    """Açılır bölüm: 'Takıldın mı?' + sorun/çözüm çiftleri ({EN|TR} işaretli düz metin)."""

    def __init__(self, ogeler, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.ac = Dugme("Takıldın mı?", "hayalet", "chevron-right", 36)
        self.ac.setCheckable(True)
        v.addWidget(self.ac, 0, Qt.AlignLeft)
        self.icerik = QWidget()
        iv = QVBoxLayout(self.icerik)
        iv.setContentsMargins(16, 0, 0, 0)
        iv.setSpacing(8)
        for s, c in ogeler:
            iv.addWidget(ing_etiket(s, "govde_vurgu", K.tok("metin1")))
            iv.addWidget(ing_etiket(c, "kucuk", K.tok("metin2")))
        self.icerik.hide()
        v.addWidget(self.icerik)
        self.ac.toggled.connect(self._degis)

    def _degis(self, a):
        self.icerik.setVisible(a)
        self.ac.ikon_ata("chevron-down" if a else "chevron-right")


class YaptimSatiri(QFrame):
    """'Bu adımı yaptım' düğmesi; basılınca yeşil tik + 'Tamam' yazısı. `yapildi` sinyalini sayfa dinler."""

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.dugme = dugme_kilitle(Dugme("Yaptım", "birincil", "check", 40))
        h.addWidget(self.dugme)
        self.durum = QLabel()
        self.durum.setStyleSheet("background:transparent;")
        h.addWidget(self.durum)
        h.addStretch(1)
        self.tamam = False

    def tamam_ata(self, t=True):
        self.tamam = t
        self.dugme.setVisible(not t)
        self.durum.setPixmap(piksel("check-circle-2", 20, K.tok("basari")) if t else piksel("circle", 20, K.tok("metin3")))
        self.durum.setToolTip("Tamam" if t else "")
        self._yazi = etiket("Tamam", "govde_vurgu", K.tok("basari"))
        if t and self.layout().indexOf(self._yazi) < 0:
            self.layout().insertWidget(2, self._yazi)


def kopya_satiri(alan_cipi, tr, aciklama, deger, onay=True):
    """UYGULAMA_SATIRLARI için bir satır: [☐] Kick'te alan çipi + açıklama + (varsa) kopyala. -> (widget, onay_kutusu, kopyala_alani|None)"""
    w = QFrame()
    w.setObjectName("UygSatir")
    w.setStyleSheet(f"QFrame#UygSatir {{ border:none; border-bottom:1px solid {K.tok('ayrac')}; background:transparent; }}")
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 8, 0, 8)
    h.setSpacing(12)
    kutu = QCheckBox()
    kutu.setAccessibleName(f"{alan_cipi} yapıldı")
    kutu.setMinimumSize(28, 28)
    h.addWidget(kutu, 0, Qt.AlignTop)
    k = QVBoxLayout()
    k.setSpacing(4)
    k.addWidget(cip(alan_cipi, tr))
    k.addWidget(ing_etiket(aciklama, "govde", K.tok("metin1")))
    ka = None
    if deger is not None:
        ka = KopyalaAlani("" if deger == "webhook" else deger)
        k.addWidget(ka)
    h.addLayout(k, 1)
    return w, kutu, ka


def izin_cipleri():
    """Üç izin: her satırda İngilizce + Türkçe Kick yazısı + kod; events:subscribe vurgulu. Dar alanda sarılır."""
    w = QFrame()
    w.setObjectName("IzinListesi")
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 4, 0, 4)
    v.setSpacing(8)
    for kod, en, tr, nt, vurgu in IZIN_SATIRLARI:
        f = QFrame()
        f.setObjectName("IzinVurgu" if vurgu else "IzinSatir")
        kenar = K.tok("vurgu") if vurgu else K.tok("ayrac")
        f.setStyleSheet(f"QFrame#{f.objectName()} {{ background:{K.tok('yuzey2')}; border:{2 if vurgu else 1}px solid {kenar}; border-radius:8px; }}")
        g = QVBoxLayout(f)
        g.setContentsMargins(12, 8, 12, 8)
        g.setSpacing(2)
        g.addWidget(ing_etiket("{" + en + "|" + tr + "}", "govde", K.tok("metin1")))
        kod_l = etiket(kod, "etiket", K.tok("vurgu") if vurgu else K.tok("metin1"))
        kod_l.setTextInteractionFlags(Qt.TextSelectableByMouse)
        kod_l.setStyleSheet(f"font-family:monospace; font-weight:600; color:{K.tok('vurgu') if vurgu else K.tok('metin1')};")
        g.addWidget(kod_l)
        if nt:
            g.addWidget(etiket(nt, "kucuk", K.tok("metin1") if vurgu else K.tok("metin3")))
        v.addWidget(f)
    v.addWidget(etiket(IZIN_UYARI, "govde", K.tok("metin1")))
    return w


def gorsel(oge):
    """oge: (şema anahtarı, alt yazı)."""
    return SemaGorsel(*oge)
