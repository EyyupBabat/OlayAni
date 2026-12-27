"""Edit Konsolu denetimi: bütün düğme/anahtar/kaydırıcı/seçicileri her panel durumunda bulur; bağlantısız (ölü) olan ya da
tıklanınca hata atan olmamalı. Sahte kesit, ağ yok."""
import sys

import pytest
from PySide6.QtCore import QMetaMethod
from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider, QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit)

from yardim_v4 import ffmpeg_gerek, hafif_kok, olay_klasoru, sahte_kesit_dosyasi   # noqa: F401
from test_ui_edit_konsolu import _yap, _kapat
from conftest import GURULTU

pytestmark = ffmpeg_gerek

# bilerek bağlantısız: yalnız seçili durumu gösteren sekme/ışık düğmeleri vb. (gerekçeli)
BILEREK = ()


def _bagli_mi(w):
    if isinstance(w, QAbstractButton):
        sigs = [QAbstractButton.clicked, QAbstractButton.toggled, QAbstractButton.pressed]
    elif isinstance(w, QAbstractSlider):
        sigs = [QAbstractSlider.valueChanged, QAbstractSlider.sliderReleased]
    elif isinstance(w, QComboBox):
        sigs = [QComboBox.currentIndexChanged, QComboBox.activated]
    elif isinstance(w, QAbstractSpinBox):
        sigs = [type(w).valueChanged]
    elif isinstance(w, QLineEdit):
        sigs = [QLineEdit.textChanged, QLineEdit.editingFinished]
    elif isinstance(w, (QPlainTextEdit, QTextEdit)):
        sigs = [type(w).textChanged]
    else:
        return True
    for s in sigs:
        try:
            if w.isSignalConnected(QMetaMethod.fromSignal(s)):
                return True
        except Exception:
            pass
    return False


def _kontroller(kok):
    out = []
    for t in (QAbstractButton, QAbstractSlider, QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit):
        for w in kok.findChildren(t):
            if w.parent() is not None and w.parent().inherits("QAbstractSpinBox") or w.parent() is not None and w.parent().inherits("QComboBox"):
                continue       # spinbox/combo iç QLineEdit'i
            out.append(w)
    return out


def _ad(w):
    return f"{type(w).__name__}[{(getattr(w, 'text', lambda: '')() if hasattr(w, 'text') and callable(w.text) else '') or w.toolTip() or w.accessibleName() or w.objectName()}]"


def _durumlar(p):
    """Her panel durumuna sırayla geçer: (ad)"""
    yield "proje", lambda: p.sutun.goster("proje")
    for tur in ("altyazi", "yazi", "yorum", "kadraj", "klip", "kesilen", "bolum", "ses", "kamera"):
        yield tur, (lambda t=tur: p.sutun.goster(t, 0 if t not in ("ses", "kamera") else -1))
    yield "chat", lambda: (p.onizleme.yerlesim_ayarla(False, True), p.sutun.goster("chat", 0))
    yield "animasyon", lambda: p.sutun.sekme_ata("animasyon")


ATLA = ("Kapat", "Küçült", "Dışa aktar", "Tam ekran", "Küçük pencere", "Short'u tam ekran")


def _anlik(p):
    import json
    from PySide6.QtWidgets import QApplication
    d = p.depo
    durum = [json.dumps(d.proje, sort_keys=True, default=str), d.yigin.index(), p.sutun.sekme, p.sutun.ray,
             p.sutun.acik, p.isFullScreen(), p.onizleme.t() if hasattr(p.onizleme, "t") else 0]
    c = p.onizleme.core          # oynatıcı ve zaman çizelgesi durumu (düğmeleri yalnız bunları değiştirir)
    durum += [round(c.ks, 3), c.oynuyor, c.sessiz, round(p.cizelge.pxs, 4), round(p.cizelge.ofs, 4)]
    for t in (QAbstractButton,):
        for w in p.findChildren(t):
            durum.append((w.isVisibleTo(p), w.isEnabled(), w.isChecked() if w.isCheckable() else None))
    for w in p.findChildren(QAbstractSlider):
        durum.append(w.value())
    for w in p.findChildren(QComboBox):
        durum.append(w.currentIndex())
    return durum


def test_denetim_dokumu(olay_klasoru, qtbot, monkeypatch, capsys):
    from PySide6.QtWidgets import QDialog, QMenu, QApplication
    from arayuz.ortak.bilesenler2 import Onay
    p = _yap(olay_klasoru, qtbot)
    olaylar = []
    from PySide6.QtCore import QTimer

    def kapat():
        for k in (QApplication.activePopupWidget(), QApplication.activeModalWidget()):
            if k is not None and k is not p:
                olaylar.append(type(k).__name__)
                k.close()
    zam = QTimer()
    zam.timeout.connect(kapat)
    zam.start(50)
    monkeypatch.setattr(Onay, "sor", staticmethod(lambda *a, **k: olaylar.append("onay") or False))
    toastlar = []
    eski = p.toast
    p.toast = lambda *a, **k: (toastlar.append(a), eski(*a, **k))[1]
    hatalar = []
    monkeypatch.setattr(sys, "excepthook", lambda t, v, tb: hatalar.append(repr(v)))
    from PySide6.QtCore import qInstallMessageHandler
    simdiki = ["(açılış)"]; uyarilar = []

    def uyari_yakala(tur, bag, msg):      # Qt uyarısı hangi kontrole basınca çıktı (conftest yine de görür)
        uyarilar.append(f"{simdiki[0]}: UYARI {msg[:120]}")
        if onceki is not None:
            onceki(tur, bag, msg)
    onceki = qInstallMessageHandler(uyari_yakala)
    try:
        rapor = []
        for ad, git in _durumlar(p):
            git()
            qtbot.wait(60)
            for w in _kontroller(p):
                try:
                    w.isVisibleTo(p)
                except RuntimeError:
                    continue
                if not w.isVisibleTo(p) or not w.isEnabled() or isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
                    continue
                if isinstance(w, QAbstractButton) and any(a in (w.text() + w.toolTip()) for a in ATLA):
                    continue
                if isinstance(w, QAbstractSpinBox) or (isinstance(w, QAbstractSlider) and type(w).__name__ == "QScrollBar"):
                    continue
                try:
                    _ad(w)
                except RuntimeError:
                    continue
                if isinstance(w, QAbstractButton) and "Oynat / duraklat" in w.toolTip() and p.onizleme.core.player is None:
                    continue                         # ekransız testte oynatıcı kurulmaz (gerçek ekranda denendi)
                if isinstance(w, QAbstractButton) and w.toolTip() == "Uzaklaştır":
                    p.cizelge.kay.setValue(50)       # zaten en uzaktaysa etkisi görünmez
                    qtbot.wait(20)
                if isinstance(w, QAbstractButton) and "Başa git" in w.toolTip():
                    p.onizleme.git_cikti(1.0)        # zaten baştaysa etkisi görünmez
                    qtbot.wait(20)
                once, n_olay, n_toast, n_hata = _anlik(p), len(olaylar), len(toastlar), len(hatalar)
                simdiki[0] = f"{ad}: {_ad(w)}"
                try:
                    if isinstance(w, QAbstractButton):
                        w.click()
                    elif isinstance(w, QAbstractSlider):
                        w.setValue(w.value() + max(1, (w.maximum() - w.minimum()) // 5) if w.value() < w.maximum() else w.minimum())
                    elif isinstance(w, QComboBox) and w.count() > 1:
                        w.setCurrentIndex((w.currentIndex() + 1) % w.count())
                except RuntimeError:
                    continue
                except Exception as e:
                    hatalar.append(f"{type(e).__name__}: {e}")
                qtbot.wait(20)
                if isinstance(w, QAbstractButton) and (w is p.serit.b_yuz or "Yüzü bul" in w.text()):   # arka planda çalışır: sonucu bekle (dar ekranda şerit yalnız simge: yazı yok)
                    qtbot.waitUntil(lambda: len(toastlar) > n_toast or _anlik(p) != once, timeout=15000)
                try:
                    nm = _ad(w)
                except RuntimeError:
                    nm = "(silindi)"
                if len(hatalar) > n_hata:
                    rapor.append(f"{ad}: HATA {nm} -> {hatalar[-1]}")
                elif _anlik(p) == once and len(olaylar) == n_olay and len(toastlar) == n_toast:
                    rapor.append(f"{ad}: ETKISIZ {nm}")
            p.depo.yigin.setClean()
        rapor += [u for u in uyarilar if not any(g in u for g in GURULTU)]
        with capsys.disabled():
            print("\n" + ("\n".join(sorted(set(rapor))) or "(sorun yok)"))
        assert not rapor, "ölü ya da hata atan kontrol var:\n" + "\n".join(sorted(set(rapor)))
    finally:
        qInstallMessageHandler(onceki)
        _kapat(p)
