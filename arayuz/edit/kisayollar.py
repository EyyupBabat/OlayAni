"""Edit Konsolu kısayolları (tasarım v4.0 tablosu). Tek tablo: hem bağlama hem F1 diyaloğu buradan beslenir."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from arayuz.ortak import tema as T
from arayuz.ortak.bilesenler2 import DiyalogTaban

# (tuş metni, açıklama, [QKeySequence dizgeleri], pencere yöntemi, argüman)
KISAYOLLAR = [
    ("Boşluk", "Oynat / duraklat", ["Space"], "oynat_duraklat", None),
    ("J / L", "Geri 10 sn · ileri 10 sn (L üst üste: 2x, 4x)", None, None, None),
    ("← / →", "1 kare (Shift: 1 sn)", None, None, None),
    ("Ctrl+Z / Ctrl+Y", "Geri al / Yinele", None, None, None),
    ("M", "Sesi aç / kapat", ["M"], "sessiz_degistir", None),
    ("Esc", "Seçimi bırak · Short tam ekranından çık · açık paneli kapat · tam ekrandan çık", ["Esc"], "esc", None),
    ("K / G", "Kamera (mavi) kutusunu seç / Short (sarı) kutusunu seç (Tab: üst üste kutular arasında geçiş)", None, None, None),
    ("F", "Short önizlemesini tam ekran yap", ["F"], "sinema_degistir", None),
    ("Ctrl+\\", "Özellik panelini daralt / genişlet", ["Ctrl+\\"], "panel_daralt_ac", None),
    ("Ctrl+0", "Yerleşimi sıfırla (ayırıcılar, ham boyut, panel)", ["Ctrl+0"], "yerlesimi_sifirla", None),
    ("Ctrl+Shift+Y", "Yeni yorum ekle", ["Ctrl+Shift+Y"], "yorum_ekle_ac", None),
    ("S", "Oynatma çizgisinden böl", ["S"], "bol", None),
    ("Delete", "Seçiliyi sil", ["Delete", "Backspace"], "sil", None),
    ("Ctrl+D", "Seçiliyi çoğalt", ["Ctrl+D"], "cogalt", None),
    ("Ctrl+S", "Kaydet", ["Ctrl+S"], "kaydet", None),
    ("Ctrl+E", "Dışa aktar adımına geç", ["Ctrl+E"], "bitir", None),
    ("F1", "Bu kısayol listesi", ["F1"], "kisayol_listesi", None),
]
EK = [(["J"], "sar", -10.0), (["K"], "kamera_sec", None), (["G"], "sari_sec", None), (["L"], "ileri_hizli", None), (["Left"], "adim", -1), (["Right"], "adim", 1),
      (["Shift+Left"], "adim", -2), (["Shift+Right"], "adim", 2), (["Ctrl+Z"], "geri_al", None), (["Ctrl+Y", "Ctrl+Shift+Z"], "yinele", None),
      (["Home"], "basa", None), (["End"], "sona", None)]


def kur(pencere):
    """Kısayolları pencere ve çocuklarında (odak metin kutusundayken yazma önceliklidir) bağlar."""
    liste = [(d[2], d[3], d[4]) for d in KISAYOLLAR if d[2]] + EK
    for tuslar, yontem, arg in liste:
        fn = getattr(pencere, yontem, None)
        if fn is None:
            continue
        for t in tuslar:
            s = QShortcut(QKeySequence(t), pencere)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect((lambda f=fn, a=arg: f() if a is None else f(a)))


class KisayolDiyalogu(DiyalogTaban):
    def __init__(self, parent):
        super().__init__(parent, 520, "Kısayollar")
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(8)
        for i, (tus, ad, *_r) in enumerate(KISAYOLLAR):
            a = QLabel(tus)
            a.setStyleSheet(f"{T.tip_qss('mono')} color:{T.tok('vurgu_metin')}; background:transparent;")
            b = QLabel(ad)
            b.setWordWrap(True)
            b.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin1')}; background:transparent;")
            g.addWidget(a, i, 0, Qt.AlignTop)
            g.addWidget(b, i, 1)
        g.setColumnStretch(1, 1)
        w = QWidget()
        w.setLayout(g)
        self.govde.addWidget(w)
        self.butonlar("Kapat", "Tamam")
