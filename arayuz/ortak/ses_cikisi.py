"""Ses çıkışı: bütün QAudioOutput'lar sistemin VARSAYILAN çıkışını izler.

Qt, QAudioOutput kurulurken o anki varsayılan aygıta kilitlenir (PulseAudio/PipeWire'da "dont-reconnect");
sonradan Bluetooth kulaklık bağlanınca ses hoparlörde kalır. Burada aygıt listesi/varsayılan değişince
(kulaklık bağlandı, çıkarıldı, sistemde çıkış seçildi) her çıkış yeni varsayılana taşınır. Yoklama yok: yalnız Qt sinyali.
"""
from __future__ import annotations

import logging
import weakref

from PySide6.QtCore import QObject, QTimer
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices

log = logging.getLogger(__name__)


class _Izleyici(QObject):
    def __init__(self):
        super().__init__()
        self._cikislar: weakref.WeakSet = weakref.WeakSet()
        self._md = QMediaDevices(self)
        self._md.audioOutputsChanged.connect(self._degisti)
        self._gec = QTimer(self); self._gec.setSingleShot(True); self._gec.setInterval(1200)
        self._gec.timeout.connect(self.uygula)     # BT: aygıt önce görünür, varsayılan biraz sonra değişebilir

    def ekle(self, c: QAudioOutput):
        self._cikislar.add(c)

    def _degisti(self):
        self.uygula(); self._gec.start()

    def uygula(self):
        v = QMediaDevices.defaultAudioOutput()
        if v.isNull():
            return
        for c in list(self._cikislar):
            try:
                if c.device() != v:
                    c.setDevice(v)
                    log.info("ses çıkışı değişti: %s", v.description())
            except RuntimeError:                  # C++ nesnesi silinmiş
                self._cikislar.discard(c)


_IZ: _Izleyici | None = None


def ses_cikisi(ust: QObject | None = None) -> QAudioOutput:
    """Varsayılan çıkışı izleyen QAudioOutput (kulaklık takılınca ses ona geçer)."""
    global _IZ
    if _IZ is None:
        _IZ = _Izleyici()
    c = QAudioOutput(QMediaDevices.defaultAudioOutput(), ust)
    _IZ.ekle(c)
    return c
