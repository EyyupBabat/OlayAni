"""Edit Konsolu yapay zekâ üretim işi: ağır iş (transkript, chat/LLM) ayrı düşük öncelikli iş parçacığında; arayüz hiç donmaz.
Sonuç sinyalle gelir; projeye uygulama arayüz parçacığında (pencere) tek geri alınabilir adım olarak yapılır."""
from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

log = logging.getLogger("olayani.arayuz.edit")


class AiIs(QThread):
    bitti = Signal(str, object, str)          # tür, sonuç (None olabilir), hata metni ("" = iyi)

    def __init__(self, tur, klasor, proje, t, parent=None):
        super().__init__(parent)
        self.tur, self._a = tur, (klasor, proje, t)

    def run(self):
        from arayuz.edit import koprusu
        klasor, proje, t = self._a
        try:
            sonuc = koprusu.ai_calistir(self.tur, klasor, proje, t)
            self.bitti.emit(self.tur, sonuc, "")
        except ValueError as e:                # medya'nın Türkçe, kullanıcıya dönük hatası
            self.bitti.emit(self.tur, None, str(e))
        except Exception as e:                  # noqa — arka plan işi arayüzü düşürmez
            log.warning("edit yapay zekâ işi (%s): %s", self.tur, e)
            self.bitti.emit(self.tur, None, "Otomatik üretim başarısız oldu. Biraz sonra tekrar dene ya da elle ekle.")
