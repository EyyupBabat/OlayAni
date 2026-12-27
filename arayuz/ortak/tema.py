"""Tasarım belirteçleri (tek kaynak), QSS üretici ve tema modu (docs/tasarim.md v5.1, v5.6).

KULLANIM NOTU (frontend-2 / frontend-3 için)
  from arayuz.ortak import tema
  tema.tok("metin1")            -> "#E9EAEC" (aktif modun rengi; alfalı belirteç "#AARRGGBB" döner, QColor ve QSS ikisi de okur)
  tema.renk("vurgu")            -> QColor
  tema.renk_a("vurgu", .2)      -> QColor (belirteç + alfa);  tema.rgba("vurgu", .2) -> "rgba(r,g,b,a)" (QSS için)
  tema.karisim("hata", "yuzey1", .14) -> opak "#RRGGBB" (belirteci zemine karıştırır)
  tema.etkin()                  -> "koyu" | "acik" (şu an çizilen);  tema.mod() -> "sistem" | "koyu" | "acik" (kullanıcı seçimi)
  tema.mod_ata("acik")          -> seçimi uygular + kaydeder (QSettings OlayAni/arayuz "tema/mod"), app QSS+palet yenilenir, sinyal gider
  tema.temaDegisti.connect(f)   -> f(etkin_mod: str); paintEvent ile çizen bileşen: f içinde update() yap, çizerken tema.tok() oku
  tema.qss()                    -> o anki modun uygulama QSS'i;  tema.baslat(app) -> açılışta bir kez (palet, QSS, odak, sistem izleme)
  tema.dis_surec_izle()         -> ayrı süreçte açılan pencere: kayıtlı seçimi 2 sn'de bir izler, değişince kendini boyar
Stil değeri sabitleyen widget (setStyleSheet(f"...{tema.tok('x')}...")) temaDegisti'de stilini yeniden kurmalıdır.
Eski adlar (YAZI, KART, SARI, MARKA ... ) geçiş katmanıdır: tema.YAZI her okunduğunda aktif modun rengini verir
(from tema import YAZI ise o anki değeri dondurur: yeni kodda tok() kullan).
Yazı: tema.font(px, agirlik) / tema.tip("govde"), tema.tip_qss("govde_vurgu"). Ağırlık yalnız 400/500/600."""
from PySide6.QtCore import QObject, QSettings, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication

# ---------------------------------------------------------------- belirteç tablosu (koyu, aydınlık)
_T = {
    # Koyu: nötr siyaha yakın katmanlar (zemin < yüzey1 < yüzey2 < yüzey3); aydınlık: kırık beyaz, saf beyaz yok.
    # Tek vurgu rengi: yeşil #14B85F. Mint (basari/canli) durum bilgisidir; amber (iz_kanca) yalnız zaman çizelgesi verisi.
    "zemin": ("#0F0F12", "#ECECE8"), "yuzey1": ("#16161A", "#F5F5F2"), "yuzey2": ("#1F1F25", "#E3E3DE"),
    "yuzey3": ("#2A2A32", "#D6D6D0"), "ayrac": ("#2B2B34", "#D3D3CC"), "ayrac_guclu": ("#4A4A56", "#A3A39B"),
    "metin1": ("#EDEDF2", "#1C1D21"), "metin2": ("#ABABB8", "#494B53"), "metin3": ("#9292A0", "#55575F"),
    "vurgu": ("#14B85F", "#0A7A3D"), "vurgu_ustu": ("#04140B", "#F4FFF8"), "vurgu_metin": ("#3BD583", "#075E2E"),
    "secim": ("#2814B85F", "#240A7A3D"), "odak": ("#86B2F0", "#2A5FB0"),
    "basari": ("#6FD6A6", "#0E6F58"), "uyari": ("#EFA45C", "#924406"), "hata": ("#F07A8C", "#A82040"),
    "kamera": ("#5BB6D6", "#1F7C9E"), "canli": ("#6FD6A6", "#0E6F58"),
    "iz_video": ("#6F9BD0", "#3E6FA8"), "iz_ses": ("#62B3A0", "#2D7D6C"), "iz_altyazi": ("#D58AA0", "#A04A66"),
    "iz_yazi": ("#A9BB6A", "#687F22"), "iz_yorum": ("#DC9370", "#A9552F"), "iz_kanca": ("#E8B84A", "#9C6000"),
    "iz_ana": ("#8CA0B8", "#50667F"), "iz_son": ("#B59A7C", "#7B6244"), "perde": ("#A0060608", "#66222226"),
    "kanal": ("#14B85F", "#0A7A3D"),      # logo silüeti (vurguyla aynı ton)
}
_ESKI_TOK = {   # eski ad -> belirteç (geçiş katmanı)
    "ZEMIN": "zemin", "YAN": "yuzey1", "KART": "yuzey1", "YUKSELTILMIS": "yuzey2", "HOVER": "yuzey2", "SECILI": "secim",
    "CIZGI": "ayrac", "CIZGI_GUCLU": "ayrac_guclu", "PERDE": "perde",
    "YAZI": "metin1", "YAZI2": "metin2", "YAZI3": "metin3", "YAZI_TERS": "vurgu_ustu",
    "MARKA": "vurgu", "MARKA_DUGME": "vurgu", "MARKA_YAZI": "vurgu_metin", "SARI": "vurgu_metin",
    "CANLI": "canli", "KAPALI": "metin3", "BILGI": "odak", "UYARI": "uyari",
    "HATA_CERCEVE": "hata", "HATA_YAZI": "hata", "NICKRENK_VARSAYILAN": "metin2",
}
_ESKI_KARISIM = {   # eski ad -> (belirteç, zemin belirteci, alfa) : opak hex
    "HATA_ZEMIN": ("hata", "yuzey1", .16), "HATA_BANT": ("hata", "yuzey1", .22),
}
_ESKI_RGBA = {      # eski ad -> (belirteç, alfa) : "rgba(...)" metni
    "SECILI_RGBA": ("vurgu", .16), "MARKA_SOLUK": ("vurgu", .14), "SARI_SOLUK": ("vurgu", .14), "CANLI_SOLUK": ("canli", .12),
    "BILGI_SOLUK": ("odak", .12), "UYARI_SOLUK": ("uyari", .12), "UYARI_CERCEVE": ("uyari", .45),
}

# ---------------------------------------------------------------- ızgara (4/8; 6, 10, 14 yok)
S1, S2, S3, S4, S5, S6, S7 = 4, 8, 12, 16, 24, 32, 48
R_KUCUK = 6; R_ROZET = 6; R_GIRIS = 8; R_DUGME = 8; R_KART = 12; R_DIYALOG = 12; R_MENU = 12
MENU_GENISLIK = 232; UST_YUKSEKLIK = 56; ICERIK_EN_COK = 1800; TIKLAMA = 44
HAREKET_HIZLI, HAREKET_NORMAL, HAREKET_YAVAS = 150, 200, 250
ASAGI_EGRI = (.2, .8, .2, 1.0)      # cubic-bezier ease-out

# ---------------------------------------------------------------- durum
_AYAR = ("OlayAni", "arayuz"); _AYAR_ANAHTAR = "tema/mod"
_MODLAR = ("sistem", "koyu", "acik")
_durum = {"mod": "sistem", "etkin": "koyu", "yuklendi": False, "baslatildi": False}


class _Haberci(QObject):
    temaDegisti = Signal(str)       # yeni etkin mod: "koyu" | "acik"


_haberci = _Haberci()
temaDegisti = _haberci.temaDegisti


def _sistem_modu():
    try:
        s = QGuiApplication.styleHints().colorScheme()
        from PySide6.QtCore import Qt
        if s == Qt.ColorScheme.Light: return "acik"
        if s == Qt.ColorScheme.Dark: return "koyu"
    except Exception:
        pass
    return "koyu"


def _kayitli_mod():
    try:
        m = str(QSettings(*_AYAR).value(_AYAR_ANAHTAR, "sistem"))
        return m if m in _MODLAR else "sistem"
    except Exception:
        return "sistem"


def _coz():
    """Mod seçiminden çizilecek etkin modu hesaplar."""
    if not _durum["yuklendi"]:
        _durum["mod"] = _kayitli_mod(); _durum["yuklendi"] = True
    m = _durum["mod"]
    return _sistem_modu() if m == "sistem" else m


def mod():
    """Kullanıcının seçimi: 'sistem' | 'koyu' | 'acik'."""
    if not _durum["yuklendi"]: _durum["etkin"] = _coz()
    return _durum["mod"]


def etkin():
    """Şu an çizilen mod: 'koyu' | 'acik'."""
    if not _durum["yuklendi"]: _durum["etkin"] = _coz()
    return _durum["etkin"]


def tok(ad):
    """Belirteç rengi. Opak: '#RRGGBB'; alfalı (secim, perde): '#AARRGGBB'."""
    return _T[ad][0 if etkin() == "koyu" else 1]


def renk(ad):
    return QColor(tok(ad))


def renk_a(ad_ya_da_hex, alfa):
    """Belirteç adı (ya da '#RRGGBB') + 0..1 alfa -> QColor."""
    c = QColor(tok(ad_ya_da_hex) if ad_ya_da_hex in _T else ad_ya_da_hex); c.setAlphaF(alfa); return c


def rgba(ad_ya_da_hex, alfa):
    """QSS için 'rgba(r,g,b,a)' metni."""
    c = QColor(tok(ad_ya_da_hex) if ad_ya_da_hex in _T else ad_ya_da_hex)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(alfa * 255)})"


def karisim(ad, zemin_ad, alfa):
    """Belirteci başka bir belirtecin üstüne karıştırıp opak '#RRGGBB' verir."""
    a = QColor(tok(ad)); b = QColor(tok(zemin_ad))
    m = lambda x, y: round(x * alfa + y * (1 - alfa))
    return QColor(m(a.red(), b.red()), m(a.green(), b.green()), m(a.blue(), b.blue())).name()


def ad_bul(hex_):
    """'#RRGGBB' aktif modda hangi belirtece denk geliyorsa adı (yoksa None): ikon renklerini tema değişince yenilemek için."""
    h = str(hex_).lower(); i = 0 if etkin() == "koyu" else 1
    return next((k for k, v in _T.items() if v[i].lower() == h), None)


def vurgu_hover(): return QColor(tok("vurgu")).lighter(108).name()
def vurgu_basili(): return QColor(tok("vurgu")).darker(112).name()


def tum_belirtecler(mod_adi):
    """Test/denetim için: {ad: '#...'} (verilen mod için)."""
    i = 0 if mod_adi == "koyu" else 1
    return {k: v[i] for k, v in _T.items()}


def __getattr__(ad):                 # PEP 562: eski renk adları (geçiş katmanı)
    if ad in _ESKI_TOK:
        return tok(_ESKI_TOK[ad])
    if ad in _ESKI_KARISIM:
        return karisim(*_ESKI_KARISIM[ad])
    if ad in _ESKI_RGBA:
        return rgba(*_ESKI_RGBA[ad])
    if ad == "PERDE_RGBA": return rgba("perde", .63) if etkin() == "koyu" else rgba("perde", .4)
    if ad == "MARKA_HOVER": return vurgu_hover()
    if ad == "MARKA_BASILI": return vurgu_basili()
    raise AttributeError(f"module 'tema' has no attribute {ad!r}")


# ---------------------------------------------------------------- yazı tipleri
SANS = "Inter"; MONO = "JetBrains Mono"; EMOJI = "Noto Color Emoji"
_SANS_SIRA = ("Segoe UI Variable", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans")
_MONO_SIRA = ("Cascadia Mono", "JetBrains Mono", "Noto Sans Mono", "DejaVu Sans Mono")


def font_kur(app=None):
    """Aile adlarını sistemden çözer (yığın: Segoe UI Variable, Segoe UI, Inter, Noto Sans; mono: Cascadia, JetBrains, Noto Mono)."""
    global SANS, MONO
    aileler = set(QFontDatabase.families())
    if not {"Segoe UI", "Inter", "Noto Sans"} & aileler:      # hiçbiri yok: programla gelen yazı tipi (her bilgisayarda aynı görünüm)
        from pathlib import Path
        for y in sorted((Path(__file__).resolve().parents[2] / "olayani" / "uretim" / "fontlar").glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(y))
        aileler = set(QFontDatabase.families())
    SANS = next((a for a in _SANS_SIRA if a in aileler), QFont().family())
    MONO = next((a for a in _MONO_SIRA if a in aileler), "monospace")
    if app is not None:
        f = QFont(SANS); f.setPixelSize(14); app.setFont(f)


def _agirlik(w):
    return 400 if w < 450 else (500 if w < 550 else 600)     # yalnız 400/500/600


def font(boyut=14, agirlik=400, mono=False, tnum=True):
    f = QFont(MONO if mono else SANS); f.setPixelSize(boyut); f.setWeight(QFont.Weight(_agirlik(agirlik)))
    if tnum and not mono: f.setFeature(QFont.Tag("tnum"), 1)
    return f


# ad -> (px, ağırlık, mono). v5.1 adları + eski adlar (eski 700'ler 600'e indi)
TIP = {"sayi": (28, 600, False), "baslik": (20, 600, False), "alt_baslik": (16, 600, False), "govde": (14, 400, False),
       "govde_vurgu": (14, 500, False), "kucuk": (12, 400, False), "etiket": (11, 500, False), "mono": (13, 400, True),
       # eski adlar
       "sayi_xl": (28, 600, False), "sayi_l": (24, 600, False), "baslik1": (20, 600, False), "baslik2": (16, 600, False),
       "govde_k": (14, 500, False), "mikro": (11, 500, False), "chat": (14, 400, False)}


def tip(ad):
    px, w, mono = TIP[ad]; f = font(px, w, mono)
    if ad in ("etiket", "mikro"): f.setLetterSpacing(QFont.PercentageSpacing, 104)
    return f


def tip_qss(ad):
    px, w, mono = TIP[ad]
    return f"font-family:'{MONO if mono else SANS}'; font-size:{px}px; font-weight:{w};"


# ---------------------------------------------------------------- nick rengi (>=4,5:1 koyu zeminde)
def _bagil_parlaklik(c):
    f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(c.redF()) + .7152 * f(c.greenF()) + .0722 * f(c.blueF())


def nick_rengi(hex_):
    c = QColor(hex_) if hex_ and QColor(hex_).isValid() else QColor(tok("metin2"))
    h, s, l, _ = c.getHslF()
    koyu = etkin() == "koyu"; zl = _bagil_parlaklik(QColor(tok("zemin")))
    for _ in range(40):                       # zemine göre >=4,5:1 olana dek açılır (koyu) / koyulaşır (aydınlık); Kick'in rengi korunur, yalnız ton parlaklığı
        pl = _bagil_parlaklik(c); a_, b_ = max(pl, zl), min(pl, zl)
        if (a_ + .05) / (b_ + .05) >= 4.5: break
        l = min(1.0, l + .03) if koyu else max(0.0, l - .03); c.setHslF(max(h, 0), s, l)
    return c


# ---------------------------------------------------------------- ölçek (Ctrl +/-)
_olcek = 1.0
def olcek(): return _olcek
def olcek_ata(x):
    global _olcek; _olcek = max(0.9, min(1.3, x))


# ---------------------------------------------------------------- QSS
def _spin_oklari():
    """SpinBox okları için küçük PNG'ler (mod başına ayrı, önbellek klasörüne); alınamazsa boş -> Qt varsayılanı."""
    try:
        import os
        from PySide6.QtCore import QStandardPaths
        from arayuz.ortak.ikon import piksel
        kok = os.path.join(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or ".", "olayani_spin2")
        os.makedirs(kok, exist_ok=True)
        yollar = []
        for ad in ("chevron-up", "chevron-down"):
            y = os.path.join(kok, f"{ad}_{etkin()}_{tok('metin2').lstrip('#')}.png")
            if not os.path.isfile(y):
                piksel(ad, 12, tok("metin2")).save(y, "PNG")
            yollar.append(y.replace("\\", "/"))
        kural = (f"QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin:border; width:24px; border:none; background:transparent; }}\n"
                f"QSpinBox::up-button {{ subcontrol-position:top right; border-left:1px solid {tok('ayrac_guclu')}; border-top-right-radius:{R_GIRIS}px; }}\n"
                f"QSpinBox::down-button {{ subcontrol-position:bottom right; border-left:1px solid {tok('ayrac_guclu')}; border-bottom-right-radius:{R_GIRIS}px; }}\n"
                f"QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background:{tok('yuzey3')}; }}\n"
                f"QSpinBox::up-arrow {{ image:url(\"{yollar[0]}\"); width:12px; height:12px; }}\n"
                f"QSpinBox::down-arrow {{ image:url(\"{yollar[1]}\"); width:12px; height:12px; }}\n"
                f"QSpinBox {{ padding:0 28px 0 12px; }}\nQSpinBox:focus {{ padding:0 27px 0 11px; }}\n")
        return kural + kural.replace("QSpinBox", "QDoubleSpinBox")
    except Exception:
        return ""


def qss():
    return _qss_govde() + _spin_oklari()


def _qss_govde():
    k = tok; sans = SANS
    vh, vb = vurgu_hover(), vurgu_basili()
    return f"""
* {{ outline: none; }}
QWidget {{ color:{k('metin1')}; font-family:'{sans}'; font-size:14px; }}
QMainWindow, QWidget#Zemin {{ background:{k('zemin')}; }}
QWidget#Yan {{ background:{k('yuzey1')}; }}
QLabel {{ background:transparent; }}
QToolTip {{ background:{k('yuzey2')}; color:{k('metin1')}; border:1px solid {k('ayrac_guclu')}; border-radius:{R_KUCUK}px; padding:4px 8px; font-size:12px; }}

QScrollArea, QAbstractScrollArea {{ background:transparent; border:none; }}
QScrollArea > QWidget > QWidget {{ background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{k('ayrac_guclu')}; border-radius:3px; min-height:32px; }}
QScrollBar::handle:vertical:hover {{ background:{k('metin3')}; }}
QScrollBar::handle:vertical:pressed {{ background:{k('metin2')}; }}
QScrollBar:horizontal {{ background:transparent; height:10px; margin:2px; }}
QScrollBar::handle:horizontal {{ background:{k('ayrac_guclu')}; border-radius:3px; min-width:32px; }}
QScrollBar::handle:horizontal:hover {{ background:{k('metin3')}; }}
QScrollBar::handle:horizontal:pressed {{ background:{k('metin2')}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; background:none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:none; }}

QFrame#Kart {{ background:{k('yuzey1')}; border:1px solid {k('ayrac')}; border-radius:{R_KART}px; }}
QFrame#Kart[tiklanabilir="true"]:hover {{ background:{k('yuzey2')}; }}
QFrame#Kart[canli="true"] {{ border:1px solid {k('ayrac')}; }}
QFrame#Kutu {{ background:{k('yuzey2')}; border:none; border-radius:{R_GIRIS}px; }}
QFrame#Bolum {{ background:transparent; border:none; border-top:1px solid {k('ayrac')}; }}
QFrame#ChatPanel {{ background:transparent; border:none; border-left:1px solid {k('ayrac')}; }}
QFrame#Ayirac {{ background:{k('ayrac')}; border:none; }}

QPushButton {{ border-radius:{R_DUGME}px; padding:0 16px; font-weight:500; background:transparent;
   border:1px solid {k('ayrac_guclu')}; color:{k('metin1')}; min-height:34px; }}
QPushButton:hover {{ background:{k('yuzey2')}; }}
QPushButton:pressed {{ background:{k('yuzey3')}; }}
QPushButton:focus {{ border:2px solid {k('odak')}; padding:0 15px; }}
QPushButton:disabled {{ color:{k('metin3')}; border-color:{k('ayrac')}; }}
QPushButton[tur="birincil"] {{ background:{k('vurgu')}; border:1px solid {k('vurgu')}; color:{k('vurgu_ustu')}; font-weight:600; }}
QPushButton[tur="birincil"]:hover {{ background:{vh}; border-color:{vh}; }}
QPushButton[tur="birincil"]:pressed {{ background:{vb}; border-color:{vb}; }}
QPushButton[tur="birincil"]:disabled {{ background:{k('yuzey2')}; border:1px solid {k('ayrac')}; color:{k('metin3')}; }}
QPushButton[tur="ikincil"]:hover {{ background:{k('yuzey2')}; border-color:{k('metin3')}; }}
QPushButton[tur="metin"], QPushButton[tur="hayalet"] {{ border:1px solid transparent; color:{k('vurgu_metin')}; }}
QPushButton[tur="hayalet"] {{ color:{k('metin1')}; }}
QPushButton[tur="metin"]:hover, QPushButton[tur="hayalet"]:hover {{ background:{k('yuzey2')}; border-color:transparent; }}
QPushButton[tur="metin"]:focus, QPushButton[tur="hayalet"]:focus {{ border:2px solid {k('odak')}; }}
QPushButton[tur="tehlike"] {{ border:1px solid {k('ayrac_guclu')}; color:{k('hata')}; }}
QPushButton[tur="tehlike"]:hover {{ background:{karisim('hata', 'zemin', .14)}; border-color:{k('hata')}; }}
QPushButton[boyut="40"] {{ min-height:38px; }}
QPushButton[boyut="44"] {{ min-height:42px; }}
QPushButton[boyut="48"] {{ min-height:46px; font-size:15px; }}
QPushButton[boyut="36"] {{ min-height:34px; }}   /* kenarlık 2 px: toplam = setFixedHeight; yoksa alt kenar kesilir */
QPushButton[ikonlu="true"] {{ padding:0; min-width:36px; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background:{k('yuzey2')}; border:1px solid {k('ayrac_guclu')};
   border-radius:{R_GIRIS}px; padding:0 12px; min-height:36px; selection-background-color:{k('vurgu')}; selection-color:{k('vurgu_ustu')}; }}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{ border-color:{k('metin3')}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border:2px solid {k('odak')}; padding:0 11px; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color:{k('metin3')}; border-color:{k('ayrac')}; }}
QComboBox::drop-down {{ border:none; width:28px; }}
QComboBox QAbstractItemView {{ background:{k('yuzey1')}; border:1px solid {k('ayrac_guclu')}; selection-background-color:{k('yuzey2')}; selection-color:{k('metin1')}; outline:none; padding:4px; }}
QMenu {{ background:{k('yuzey1')}; border:1px solid {k('ayrac_guclu')}; border-radius:{R_MENU}px; padding:4px; }}
QMenu::item {{ padding:8px 16px; border-radius:{R_KUCUK}px; }}
QMenu::item:selected {{ background:{k('yuzey2')}; }}
QMenu::item:disabled {{ color:{k('metin3')}; }}
QMenu::separator {{ height:1px; background:{k('ayrac')}; margin:4px; }}
QListView {{ background:transparent; border:none; outline:none; }}
QDialog {{ background:{k('yuzey1')}; }}
QMessageBox {{ background:{k('yuzey1')}; }}
QCheckBox, QRadioButton {{ spacing:8px; }}
"""


# ---------------------------------------------------------------- uygulama: palet + yenileme
def _palet_uygula(app):
    from PySide6.QtGui import QPalette
    p = app.palette()
    for rol, ad in ((QPalette.Window, "zemin"), (QPalette.Base, "yuzey2"), (QPalette.AlternateBase, "yuzey1"), (QPalette.Text, "metin1"),
                    (QPalette.WindowText, "metin1"), (QPalette.Button, "yuzey1"), (QPalette.ButtonText, "metin1"),
                    (QPalette.Highlight, "vurgu"), (QPalette.HighlightedText, "vurgu_ustu"), (QPalette.ToolTipBase, "yuzey2"),
                    (QPalette.ToolTipText, "metin1"), (QPalette.PlaceholderText, "metin3"), (QPalette.Link, "vurgu_metin"),
                    (QPalette.BrightText, "metin1")):
        p.setColor(rol, renk(ad))
    for rol in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, rol, renk("metin3"))
    app.setPalette(p)


class _OdakSuzgeci(QObject):
    """Düğmeler yalnız klavye (Tab) ile odak alır: odak halkası fare tıklamasında çıkmaz.
    Uygulamadaki HER olay buradan geçer: içeri aktarma/ölçüm olay başına yapılmaz (ölçüm: 46 bin olay = ~250 ms ana iş parçacığı)."""
    _POLISH = None

    def eventFilter(self, nesne, ev):
        P = _OdakSuzgeci._POLISH
        if P is None:
            from PySide6.QtCore import QEvent
            P = _OdakSuzgeci._POLISH = QEvent.Polish
        if ev.type() == P:
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QPushButton
            if isinstance(nesne, QPushButton) and nesne.focusPolicy() == Qt.StrongFocus:
                nesne.setFocusPolicy(Qt.TabFocus)
        return False


_EKSTRA_KARISIM = (("hata", "yuzey1", .16), ("hata", "yuzey1", .22), ("hata", "zemin", .14))      # qss/eski adlardaki hesaplı opak renkler


def _renk_haritasi(eski, yeni):
    """Eski moddaki her belirteç renginin (hex ve rgba öneki) yeni moddaki karşılığı. Aynı hex iki farklı belirteçte olmasın diye
    tablo mod içinde çakışmasız tutulur (vurgu_ustu bu yüzden metin1/yuzey1'den 1 seviye farklı)."""
    global _durum
    h = {}; r = {}
    kaydi = _durum["etkin"]
    def al(m):
        _durum["etkin"] = m
        d = {k: _T[k][0 if m == "koyu" else 1] for k in _T}
        for i, (a, z, al_) in enumerate(_EKSTRA_KARISIM): d[f"_k{i}"] = karisim(a, z, al_)
        return d
    try:
        a, b = al(eski), al(yeni)
    finally:
        _durum["etkin"] = kaydi
    for k in a:
        ha, hb = a[k], b[k]
        if len(ha) == 9:     # #AARRGGBB -> yalnız rgb kısmı eşlenir (rgba() metinleri için)
            continue
        h[ha.lower()] = hb
        ca, cb = QColor(ha), QColor(hb)
        r[f"rgba({ca.red()},{ca.green()},{ca.blue()},"] = f"rgba({cb.red()},{cb.green()},{cb.blue()},"
    return h, r


_DESEN = None
_harita_onbellek = {}


def metin_cevir(st, eski, yeni):
    """Stil metnindeki belirteç renklerini eski moddan yeni moda çevirir."""
    global _DESEN
    import re
    if _DESEN is None: _DESEN = re.compile(r"#[0-9a-fA-F]{6}\b|rgba\(\d+,\d+,\d+,")
    if (eski, yeni) not in _harita_onbellek: _harita_onbellek[(eski, yeni)] = _renk_haritasi(eski, yeni)
    h, r = _harita_onbellek[(eski, yeni)]
    return _DESEN.sub(lambda m: h.get(m.group(0).lower(), r.get(m.group(0), m.group(0))), st)


def _setstyle_yamasi():
    """Açılış modunda (import anında) dondurulmuş renklerle kurulan stiller, mod değişince yanlış modda kalmasın:
    setStyleSheet'e gelen metindeki açılış modu renkleri güncel moda çevrilir (güncel mod renkleri etkilenmez)."""
    from PySide6.QtWidgets import QWidget
    if getattr(QWidget, "_tema_yamali", False): return
    asil = QWidget.setStyleSheet

    def setStyleSheet(self, s):
        ilk = _durum.get("ilk")
        if s and ilk and ilk != _durum["etkin"] and ("#" in s or "rgba(" in s):
            s = metin_cevir(s, ilk, _durum["etkin"])
        asil(self, s)
    QWidget.setStyleSheet = setStyleSheet; QWidget._tema_yamali = True


def _stilleri_cevir(app, eski, yeni):
    """Widget'lara tek tek yazılmış stil metinlerindeki (belirteçten gelen) renkleri yeni moda çevirir: canlı tema değişimi."""
    for w in app.allWidgets():
        try:
            st = w.styleSheet()
            if st and ("#" in st or "rgba(" in st):
                yeni_st = metin_cevir(st, eski, yeni)
                if yeni_st != st: w.setStyleSheet(yeni_st)
            w.update()           # paintEvent ile çizenler tema.tok()'u yeniden okur
        except Exception:
            pass


def _uygula(app, yumusak=False, eski=None):
    gecis = _gecis_baslat() if yumusak else None
    if eski and eski != _durum["etkin"]: _stilleri_cevir(app, eski, _durum["etkin"])
    app.setStyleSheet(qss()); _palet_uygula(app)
    if gecis: gecis()


def _gecis_baslat():
    """Sol alttan sağ üste yanan kâğıt dalgası (tema_gecis.py). Kapalı/hata/azaltılmış hareket: None = anında geçiş."""
    try:
        from . import tema_gecis
        return tema_gecis.baslat(_durum["etkin"])
    except Exception:
        return None


def _yenile(yumusak=True):
    """Etkin modu yeniden hesapla; değiştiyse QSS+palet+sinyal."""
    from PySide6.QtWidgets import QApplication
    yeni = _coz()
    if yeni == _durum["etkin"] and _durum["baslatildi"]:
        return False
    eski = _durum["etkin"]; _durum["etkin"] = yeni
    app = QApplication.instance()
    if app is not None:
        _uygula(app, yumusak and _durum["baslatildi"], eski)
    _haberci.temaDegisti.emit(yeni)
    return True


def mod_ata(m, kaydet=True, yumusak=True):
    """Kullanıcı seçimi: 'sistem' | 'koyu' | 'acik'. Uygular, kaydeder, sinyal yollar."""
    if m not in _MODLAR: raise ValueError(f"geçersiz tema modu: {m!r}")
    _durum["mod"] = m; _durum["yuklendi"] = True
    if kaydet:
        try:
            a = QSettings(*_AYAR); a.setValue(_AYAR_ANAHTAR, m); a.sync()
        except Exception:
            pass
    degisti = _yenile(yumusak)
    if not degisti:
        _haberci.temaDegisti.emit(_durum["etkin"])       # seçim değişti (ör. sistem->koyu) ama etkin aynı: dinleyen anahtarlar yine güncellensin
    return _durum["etkin"]


_bekleyen = {"m": None, "t": None}


def mod_ata_gec(m):
    """Düğme/anahtar yolu: seçim ANINDA görünür (mod()), ağır uygulama (QSS+palet+yanan kâğıt) bir sonraki olay turuna bırakılır.
    Art arda hızlı basışlarda yalnız SON seçim uygulanır (ara geçişler birleşir); süren animasyon basış anında kesilir."""
    if m not in _MODLAR: raise ValueError(f"geçersiz tema modu: {m!r}")
    _durum["mod"] = m; _durum["yuklendi"] = True
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is None or not _durum["baslatildi"]:
        return mod_ata(m)
    _bekleyen["m"] = m
    try:
        from . import tema_gecis
        tema_gecis.temizle()
    except Exception:
        pass
    if _bekleyen["t"] is None:
        t = QTimer(); t.setSingleShot(True); t.timeout.connect(bekleyeni_uygula); _bekleyen["t"] = t
    if not _bekleyen["t"].isActive():
        _bekleyen["t"].start(0)


def bekleyeni_uygula():
    """Bekleyen seçim varsa şimdi uygular (zamanlayıcı bunu çağırır; testler de çağırabilir)."""
    m = _bekleyen["m"]; _bekleyen["m"] = None
    if _bekleyen["t"] is not None: _bekleyen["t"].stop()
    if m is not None: mod_ata(m)


def baslat(app, izle=True):
    """Açılışta bir kez: yazı tipi, kayıtlı mod, QSS, palet, odak süzgeci, sistem teması izleme."""
    font_kur(app)
    _durum["yuklendi"] = False; _durum["etkin"] = _coz()
    app.setStyleSheet(qss()); _palet_uygula(app)
    _durum["baslatildi"] = True; _durum["ilk"] = _durum["etkin"]; _setstyle_yamasi()
    f = _OdakSuzgeci(app); app.installEventFilter(f); app._odak_suzgeci = f
    if izle:
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(lambda *_: _durum["mod"] == "sistem" and _yenile(True))
        except Exception:
            pass
        try:
            app.paletteChanged.connect(lambda *_: _durum["mod"] == "sistem" and _yenile(True))
        except Exception:
            pass
    return etkin()


_izleyici = {}


def dis_surec_izle(ara_ms=2000):
    """Ayrı süreçte (ör. python -m ... ile açılan pencere): kayıtlı seçimi izler, değişince kendini boyar. Süreç başına bir kez."""
    if "t" in _izleyici: return
    t = QTimer(); t.setInterval(ara_ms)

    def bak():
        a = QSettings(*_AYAR); a.sync()
        m = str(a.value(_AYAR_ANAHTAR, "sistem"))
        if _bekleyen["m"] is None and m in _MODLAR and m != _durum["mod"]:      # bekleyen basış varken diskteki eski değer geri yüklenmez
            mod_ata(m, kaydet=False)
    t.timeout.connect(bak); t.start(); _izleyici["t"] = t
