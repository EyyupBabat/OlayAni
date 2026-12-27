"""Frontend-2 kısa yolları: tema.py (tek kaynak, v5.1) üstünde ince katman.
tok(ad) -> '#RRGGBB' (alfalı belirteçte '#AARRGGBB'); renk(ad[, alfa]) -> QColor; qr(ad[, alfa]) -> QSS 'rgba(...)';
tema_izle(widget, fn): tema değişince fn() çağrılır (widget silinince sessizce düşer)."""
from __future__ import annotations

import shiboken6
from PySide6.QtGui import QColor

from . import tema as T


def tok(ad: str) -> str:
    return T.tok(ad)


def koyu_mu() -> bool:
    return T.etkin() == "koyu"


def renk(ad: str, alfa: float | None = None) -> QColor:
    c = QColor(T.tok(ad))
    if alfa is not None:
        c.setAlphaF(alfa)
    return c


def qr(ad: str, alfa: float | None = None) -> str:
    c = renk(ad, alfa)
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"


def tema_izle(widget, fn):
    def cagir(*_):
        if shiboken6.isValid(widget):
            fn()
    T.temaDegisti.connect(cagir)


def _bolum_qss() -> str:
    return f"QFrame#Bolum {{ background:transparent; border:none; border-bottom:1px solid {tok('ayrac')}; border-radius:0; }}"


def duz_bolum(w):
    """v5.1 yüzey kuralı: kart yerine zemin üstünde, altı 1 px ayraçlı bölüm (kart yalnız yayıncı kartı, diyalog, menü, toast)."""
    w.setObjectName("Bolum")
    w.setStyleSheet(_bolum_qss())
    tema_izle(w, lambda: w.setStyleSheet(_bolum_qss()))
    return w
