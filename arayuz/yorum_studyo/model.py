"""Stüdyo verisi: yorum öğeleri + geri al/yinele (en çok 200 adım). Qt'ye yalnız sinyal için bağlıdır."""
from __future__ import annotations

import copy
import re
import time

from PySide6.QtCore import QObject, Signal

from olayani.medya import yorum_anim as ya

EN_COK_ADIM = 200
NICK_RENKLERI = ["#FF6B6B", "#53FC18", "#4DA3FF", "#FFD166", "#C792EA", "#FF9F43", "#2DD4BF", "#F472B6"]
_EMOTE = re.compile(r"\[emote:\d+:([^\]]+)\]")


def gorunen_metin(ham: str) -> str:
    """Kick emote biçimini ([emote:id:AD]) okunur hale getirir."""
    return _EMOTE.sub(lambda m: f":{m.group(1)}:", ham or "")


def nick_rengi_sec(tohum: str) -> str:
    return NICK_RENKLERI[sum(map(ord, tohum or "x")) % len(NICK_RENKLERI)]


class StudyoModel(QObject):
    degisti = Signal(str)       # "yapi" (ekle/sil/sırala) | "alan" (özellik) | "zaman"
    secim_degisti = Signal(str)  # seçili öğe kimliği ("" = yok)
    gecmis_degisti = Signal()

    def __init__(self, ogeler, sablon_id=None, ust_uste=True, parent=None):
        super().__init__(parent)
        self.ogeler = [self._hazir(o, i) for i, o in enumerate(ogeler or [])]
        self.sablon_id = sablon_id
        self.ust_uste = bool(ust_uste)
        self.secili = ""
        self._geri: list = []
        self._ileri: list = []
        self._son_birlestir = ("", 0.0)
        self._ilk = self.anlik()

    @staticmethod
    def _hazir(o, i):
        n = ya.normallestir(o)
        n.pop("_itme", None)
        for a in ("id", "metin", "png", "nick", "nick_renk"):
            if a in o:
                n[a] = o[a]
        n["id"] = str(n.get("id") or f"y{i + 1}")
        n.setdefault("metin", "")
        return n

    # ---- anlık görüntü
    def anlik(self):
        return copy.deepcopy({"ogeler": self.ogeler, "sablon_id": self.sablon_id, "ust_uste": self.ust_uste})

    def _yukle(self, d):
        self.ogeler = copy.deepcopy(d["ogeler"])
        self.sablon_id, self.ust_uste = d["sablon_id"], d["ust_uste"]
        if self.secili and not self.oge(self.secili):
            self.sec("")

    @staticmethod
    def _olcusuz(d):
        d = copy.deepcopy(d)
        for o in d["ogeler"]:
            o.pop("w", None); o.pop("h", None)       # PNG ölçüleri arka planda oturur; "değişiklik" sayılmaz
        return d

    def kirli_mi(self) -> bool:
        return self._olcusuz(self.anlik()) != self._olcusuz(self._ilk)

    def kaydedildi(self):
        self._ilk = self.anlik()

    # ---- erişim
    def oge(self, kimlik):
        return next((o for o in self.ogeler if o["id"] == kimlik), None)

    def yeni_kimlik(self):
        n = len(self.ogeler) + 1
        mevcut = {o["id"] for o in self.ogeler}
        while f"y{n}" in mevcut:
            n += 1
        return f"y{n}"

    def sec(self, kimlik):
        if kimlik != self.secili:
            self.secili = kimlik
            self.secim_degisti.emit(kimlik)

    def sure(self, en_az=8.0):
        """Zaman şeridi uzunluğu (sn): son görünen an + pay."""
        son = 0.0
        for o in self.ogeler:
            b = ya.bitis_sn(o)
            son = max(son, b if b is not None else o["gecikme"] + o["giris"]["sure"] + 1.0)
        return max(en_az, son + 1.0)

    # ---- değişiklik (geri alınabilir)
    def degistir(self, ad, fn, tur="alan", birlestir=None):
        """fn(model) durumu değiştirir; değiştiyse geçmişe 'ad' ile yazılır. birlestir: aynı anahtarla 0,8 sn içinde
        art arda gelen değişiklikler tek adım olur (ör. kaydırıcı)."""
        once = self.anlik()
        fn(self)
        yeni = self.anlik()
        if yeni == once:
            return False
        simdi = time.monotonic()
        if birlestir and self._son_birlestir[0] == birlestir and simdi - self._son_birlestir[1] < 0.8 and self._geri:
            self._son_birlestir = (birlestir, simdi)
        else:
            self._geri.append((ad, once))
            del self._geri[:-EN_COK_ADIM]
            self._son_birlestir = (birlestir or "", simdi)
        self._ileri.clear()
        self.degisti.emit(tur)
        self.gecmis_degisti.emit()
        return True

    def gecmise_yaz(self, ad, once):
        """Sürükleme gibi canlı değişikliklerin sonunda tek adım ekler."""
        if self.anlik() == once:
            return
        self._geri.append((ad, once))
        del self._geri[:-EN_COK_ADIM]
        self._ileri.clear()
        self._son_birlestir = ("", 0.0)
        self.gecmis_degisti.emit()

    def canli(self, fn, tur="alan"):
        """Geçmişe yazmadan canlı değişiklik (sürükleme sırasında)."""
        fn(self)
        self.degisti.emit(tur)

    def geri_adi(self):
        return self._geri[-1][0] if self._geri else ""

    def ileri_adi(self):
        return self._ileri[-1][0] if self._ileri else ""

    def geri_al(self):
        if not self._geri:
            return False
        ad, d = self._geri.pop()
        self._ileri.append((ad, self.anlik()))
        self._yukle(d)
        self._son_birlestir = ("", 0.0)
        self.degisti.emit("yapi")
        self.gecmis_degisti.emit()
        return True

    def yinele(self):
        if not self._ileri:
            return False
        ad, d = self._ileri.pop()
        self._geri.append((ad, self.anlik()))
        self._yukle(d)
        self._son_birlestir = ("", 0.0)
        self.degisti.emit("yapi")
        self.gecmis_degisti.emit()
        return True

    # ---- dışa
    def yorumlar_sozlugu(self, taban=None):
        """proje['yorumlar'] biçimi (taban sözlüğündeki bilinmeyen anahtarlar korunur)."""
        out = dict(taban or {})
        out["sablon_id"] = self.sablon_id
        out["ust_uste"] = self.ust_uste
        out["ogeler"] = [{k: v for k, v in copy.deepcopy(o).items() if not k.startswith("_")} for o in self.ogeler]
        return out
