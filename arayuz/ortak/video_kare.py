"""QVideoFrame -> QImage, çökmeden.

Qt'nin `QVideoFrame.toImage()`'ı, donanımdan (VAAPI/CUDA) indirilemeyen karede veri adresini kontrol etmeden okuyup programı
düşürüyordu (SIGSEGV, coredump: CPU dönüşüm döngüsünde boş düzlem işaretçisi). Burada kare önce okunmak üzere açılır; açılamıyorsa
ya da bir düzlemi boşsa o kare atlanır (sonraki kare gelir). Açık kalırken çevrilir: toImage aynı (önbellekli) veriyi kullanır.
"""
from __future__ import annotations

import logging

from PySide6.QtMultimedia import QVideoFrame

log = logging.getLogger(__name__)
_uyarildi = set()


def kareden_goruntu(frame):
    """Okunabilen karenin QImage'ı; okunamayan/bozuk kare için None."""
    if frame is None or not frame.isValid():
        return None
    if not frame.map(QVideoFrame.MapMode.ReadOnly):
        _uyar("açılamadı", frame)
        return None
    try:
        if not _duzlemler_saglam(frame):
            _uyar("boş düzlem", frame)
            return None
        img = frame.toImage()
    finally:
        frame.unmap()
    return None if img.isNull() else img


def _duzlemler_saglam(frame):
    """Her düzlemin adresi boş değil ve boyu satır x yükseklik kadar (çöken karede adres 0'dı)."""
    try:
        import numpy as np
        for i in range(max(1, frame.planeCount())):
            b = frame.bits(i)
            if b is None or frame.mappedBytes(i) <= 0 or len(b) <= 0:
                return False
            if np.frombuffer(b, dtype=np.uint8).ctypes.data == 0:
                return False
        return frame.mappedBytes(0) >= frame.bytesPerLine(0) * frame.height()
    except Exception:       # noqa — denetlenemeyen kare çevrilmez
        return False


def _uyar(neden, frame):
    a = (neden, str(frame.pixelFormat()), str(frame.handleType()))
    if a not in _uyarildi:                       # her tür için bir kez (kayıt şişmesin)
        _uyarildi.add(a)
        log.warning("video karesi atlandı (%s): biçim=%s tutamak=%s", *a)
