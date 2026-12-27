"""Takılma bekçisi: ana iş parçacığı 300 ms'den uzun yanıt vermezse o anki yığını logs/takilma.log'a yazar.
Ana iş parçacığında yalnız 100 ms'lik bir QTimer (tek zaman damgası yazar); izleme ayrı iş parçacığında uyur (Event.wait) ve
yalnız takılma varken iş yapar. Aynı yığın tekrarı sayılır (tam yığın bir kez, sonrası tek satır). Dosya ≤3 MB; olayani.saglam.log_dondur ile .1-.3'e döner."""
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QTimer

ESIK_SN = 0.3
NABIZ_MS = 100
KARE = 12
EN_COK_BAYT = 3_000_000


def _log_yolu():
    kok = Path(os.environ.get("OLAYANI_KOK") or Path(__file__).resolve().parents[2])
    return kok / "logs" / "takilma.log"


class TakilmaBekcisi(QObject):
    def __init__(self, app, yol=None, esik=ESIK_SN):
        super().__init__(app)
        self.yol = Path(yol) if yol else _log_yolu()
        self.esik = esik
        self.en_cok = EN_COK_BAYT
        self.ekran = "?"
        self.kayitlar = []                     # (sure_sn, ekran, anahtar) — testler/ölçüm için bellek içi (≤200)
        self._son = time.monotonic()
        self._ana_id = threading.get_ident()
        self._dur = threading.Event()
        self._gorulen = {}                     # yığın anahtarı -> sayı
        self._zaman = QTimer(self); self._zaman.setInterval(NABIZ_MS); self._zaman.timeout.connect(self._nabiz)
        self._is = threading.Thread(target=self._izle, name="takilma-bekcisi", daemon=True)

    def baslat(self):
        self._son = time.monotonic(); self._zaman.start(); self._is.start(); return self

    def durdur(self):
        self._dur.set(); self._zaman.stop()

    def ekran_ata(self, ad): self.ekran = str(ad)

    def _nabiz(self): self._son = time.monotonic()

    # ---- izleme iş parçacığı
    def _izle(self):
        yigin = None; basladi = 0.0; yazildi = False
        while not self._dur.wait(0.05):
            son = self._son; simdi = time.monotonic(); gecen = simdi - son
            if gecen >= self.esik:
                if yigin is None:
                    f = sys._current_frames().get(self._ana_id)
                    if f is None: continue
                    yigin = [(os.path.basename(x.filename), x.name, x.lineno, (x.line or "").strip()) for x in traceback.extract_stack(f)[-KARE:]]
                    basladi = son; yazildi = False
                if gecen >= 3.0 and not yazildi:           # hâlâ takılı: bir kez yaz (sonra bitince tekrar yazılmaz)
                    self._yaz(gecen, yigin); yazildi = True
            elif yigin is not None:
                if not yazildi: self._yaz(son - basladi if son > basladi else self.esik, yigin)
                yigin = None

    def _yaz(self, sure, yigin):
        anahtar = tuple((a, f, n) for a, f, n, _ in yigin)
        self.kayitlar.append((sure, self.ekran, anahtar)); del self.kayitlar[:-200]
        try:
            self._gorulen[anahtar] = self._gorulen.get(anahtar, 0) + 1
            n = self._gorulen[anahtar]
            zaman = time.strftime("%Y-%m-%d %H:%M:%S")
            if n == 1:
                s = f"[{zaman}] {int(sure * 1000)} ms ekran={self.ekran}\n" + "".join(f"    {a}:{n_} {f}  | {k}\n" for a, f, n_, k in yigin)
            else:
                s = f"[{zaman}] {int(sure * 1000)} ms ekran={self.ekran} — aynı yığın (en üst: {yigin[-1][0]}:{yigin[-1][2]} {yigin[-1][1]}) ×{n}\n"
            self.yol.parent.mkdir(parents=True, exist_ok=True)
            try:
                from olayani.saglam import log_dondur
                if log_dondur(self.yol, self.en_cok, 3): self._gorulen.clear()
            except Exception: pass
            with open(self.yol, "a", encoding="utf-8") as f: f.write(s)
        except Exception: pass


def baslat(app, pencere=None, yol=None):
    b = TakilmaBekcisi(app, yol).baslat()
    if pencere is not None:
        try: pencere.sayfa_degisti.connect(b.ekran_ata)
        except Exception: pass
    app._takilma_bekcisi = b
    return b
