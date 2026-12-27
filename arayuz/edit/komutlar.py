"""Geri al / yinele: proje kopyası üzerinden tek komut yığını (en çok 200 adım). Sürükleme bırakılınca TEK adım olur."""
from __future__ import annotations

import time

from PySide6.QtGui import QUndoCommand, QUndoStack

from olayani.medya import edit_proje as ep

EN_COK_ADIM = 200
BIRLESTIR_SN = 1.2          # aynı alana art arda yazılan değişiklikler (metin yazma) tek adım


class ProjeKomutu(QUndoCommand):
    def __init__(self, depo, ad, once, sonra, anahtar=None):
        super().__init__(ad)
        self._depo, self._once, self._sonra, self._anahtar = depo, once, sonra, anahtar
        self._ilk = True
        self._zaman = time.monotonic()

    def id(self):
        return 0x4544 if self._anahtar else -1

    def redo(self):
        if self._ilk:            # değişiklik komut yığına girmeden önce uygulanmıştı
            self._ilk = False
            return
        self._depo._ata(ep.kopya(self._sonra))

    def undo(self):
        self._depo._ata(ep.kopya(self._once))

    def mergeWith(self, diger):
        if (not self._anahtar or diger._anahtar != self._anahtar or diger._depo is not self._depo
                or diger._zaman - self._zaman > BIRLESTIR_SN):
            return False
        self._sonra = diger._sonra
        self._zaman = diger._zaman
        return True


class KomutYigini(QUndoStack):
    def __init__(self, depo, parent=None):
        super().__init__(parent)
        self._depo = depo
        self.setUndoLimit(EN_COK_ADIM)

    def it(self, ad, once, sonra, anahtar=None):
        """Değişiklik (sonra) zaten projeye uygulandı; geri alınabilir adım olarak kaydet. Fark yoksa eklemez."""
        if ep.esit_mi(once, sonra):
            return False
        self.push(ProjeKomutu(self._depo, ad, ep.kopya(once), ep.kopya(sonra), anahtar))
        return True

    def geri_ipucu(self):
        return f"Geri al: {self.undoText()}" if self.canUndo() else "Geri alınacak işlem yok"

    def yinele_ipucu(self):
        return f"Yinele: {self.redoText()}" if self.canRedo() else "Yinelenecek işlem yok"


class Islemler:
    """Proje düzenleme işlemleri (şerit, sağ panel, kısayollar ortak kullanır). Her biri tek geri alınabilir adımdır.
    Dönüş: (toast_metni | "", yeni_secim | None)."""

    def __init__(self, depo):
        self.depo = depo

    @staticmethod
    def klipler(p):
        parcalar = ep.ana_parcalar(p)
        bol = sorted(p["bolumler"]["ana"].get("bolmeler") or [])
        out = []
        for a, b in parcalar:
            imle = a
            for x in bol:
                if imle + 0.05 < x < b - 0.05:
                    out.append((imle, x))
                    imle = x
            out.append((imle, b))
        return out

    def bol(self, t):
        an = self.depo.proje["bolumler"]["ana"]
        if not any(a + 0.1 < t < b - 0.1 for a, b in ep.ana_parcalar(self.depo.proje)):
            return "Bölmek için oynatma çizgisini ana akışın içine getir.", None

        def fn(p):
            a = p["bolumler"]["ana"]
            a["bolmeler"] = sorted(set((a.get("bolmeler") or []) + [round(t, 3)]))
        self.depo.uygula("Böl", fn)
        return "", None

    def klip_sil(self, idx):
        kl = self.klipler(self.depo.proje)
        if not (0 <= idx < len(kl)):
            return "", None
        if len(kl) == 1 and not (self.depo.proje["bolumler"]["kanca"]["bit"] > self.depo.proje["bolumler"]["kanca"]["bas"]):
            return "Son klibi silemezsin; videoda en az bir parça kalmalı.", None
        a, b = kl[idx]

        def fn(p):
            an = p["bolumler"]["ana"]
            an["kesilenler"] = ep._birlestir_aralik((an.get("kesilenler") or []) + [[a, b]])
        self.depo.uygula("Bölümü kısalt", fn)
        return "Bu bölümü sildin, video kısaldı. Geri alabilirsin.", ("", -1)

    def kesilen_geri(self, idx):
        def fn(p):
            k = p["bolumler"]["ana"].get("kesilenler") or []
            if 0 <= idx < len(k):
                del k[idx]
        self.depo.uygula("Boşluğu geri getir", fn)
        return "", ("", -1)

    def anahtar_sil(self, idx):
        if len(self.depo.proje["kirpma"]["kareler"]) <= 1:
            return "Son anahtar kare silinemez; kadraj bir konumda sabit kalır.", None

        def fn(p):
            del p["kirpma"]["kareler"][idx]
        self.depo.uygula("Anahtar kareyi sil", fn)
        return "", ("", -1)

    def altyazi_ekle(self, t):
        D = self.depo.sure
        a, b = min(t, max(0.0, D - 0.5)), min(D, t + 2.0)

        def fn(p):
            p["altyazi"]["parcalar"].append({"bas": round(a, 3), "bit": round(b, 3), "metin": "Yeni altyazı"})
            p["altyazi"]["parcalar"].sort(key=lambda z: z["bas"])
            p["altyazi"]["aktif"] = True                 # kullanıcı altyazı ekledi: "Altyazı gelsin" kapalıysa eklediği görünmez kalmasın
        self.depo.uygula("Altyazı ekle", fn)
        pc = self.depo.proje["altyazi"]["parcalar"]
        return "", ("altyazi", next(i for i, q in enumerate(pc) if q["metin"] == "Yeni altyazı" and abs(q["bas"] - round(a, 3)) < 1e-6))

    def yazi_ekle(self, t):
        D = self.depo.sure

        def fn(p):
            p["yazilar"].append({"metin": "Yeni yazı", "bas": round(min(t, max(0.0, D - 0.5)), 3), "bit": round(min(D, t + 3.0), 3),
                                 "x": 540, "y": 300, "boyut": 72, "renk": "#FFFFFF"})  # veri
        self.depo.uygula("Yazı ekle", fn)
        return "", ("yazi", len(self.depo.proje["yazilar"]) - 1)

    def yorum_ekle(self, t):
        so = self.depo.proje["bolumler"]["son"]

        def fn(p):
            from olayani.medya import yorum_anim as ya
            n = len(p["yorumlar"]["ogeler"])
            yeni = ya.normallestir({"id": f"y{n + 1}_{int(t * 10)}", "metin": "Yeni yorum", "nick": "izleyici", "x": 540, "y": 1100, "w": 760, "h": 110, "z": n,
                                    "gecikme": round(max(0.0, t - p["bolumler"]["son"]["bas"]), 3),
                                    "giris": {"tur": "belirme", "sure": 0.3}})
            yeni.pop("_itme", None)
            p["yorumlar"]["ogeler"].append(yeni)
        self.depo.uygula("Yorum ekle", fn)
        msg = "" if so["bit"] > so["bas"] else "Yorumlar Son bölümde görünür; Son bölümüne bir aralık ver."
        return msg, ("yorum", len(self.depo.proje["yorumlar"]["ogeler"]) - 1)

    def cogalt(self, tur, idx):
        D = self.depo.sure
        kayit = {"altyazi": lambda p: p["altyazi"]["parcalar"], "yazi": lambda p: p["yazilar"], "yorum": lambda p: p["yorumlar"]["ogeler"]}
        if tur in kayit:
            def fn(p):
                lst = kayit[tur](p)
                q = ep.kopya(lst[idx])
                if tur == "yorum":
                    q["gecikme"] = round(q.get("gecikme", 0.0) + 0.5, 3)
                    q["id"] = f"{q.get('id', 'y')}_k"
                else:
                    uz = q["bit"] - q["bas"]
                    q["bas"] = round(min(q["bit"], max(0.0, D - uz)), 3)
                    q["bit"] = round(min(D, q["bas"] + uz), 3)
                lst.insert(idx + 1, q)
            self.depo.uygula("Çoğalt", fn)
            return "", (tur, idx + 1)
        return "Bu öge çoğaltılamaz.", None

    def sil(self, tur, idx, t=0.0):
        if tur == "klip":
            return self.klip_sil(idx)
        if tur == "kesilen":
            return self.kesilen_geri(idx)
        if tur == "kadraj":
            return self.anahtar_sil(idx)
        yer = {"altyazi": lambda p: p["altyazi"]["parcalar"], "yazi": lambda p: p["yazilar"], "yorum": lambda p: p["yorumlar"]["ogeler"]}
        if tur in yer and 0 <= idx < len(yer[tur](self.depo.proje)):
            def fn(p):
                del yer[tur](p)[idx]
            self.depo.uygula({"altyazi": "Altyazıyı sil", "yazi": "Yazıyı sil", "yorum": "Yorumu sil"}[tur], fn)
            return "", ("", -1)
        return "Bu öge silinemez.", None


# ------------------------------------------------------------------ videonun sonu (v5.3) ve yorum ekle diyaloğu sonucu
SON_SECIMLER = ("yorumlar", "kisarak", "yere_kadar")


def son_secimi(p):
    """Projedeki 'Videonun sonu' seçimi: 'yorumlar' | 'kisarak' | 'yere_kadar'."""
    so = p["bolumler"]["son"]
    if so.get("secim") == "yere_kadar":
        return "yere_kadar"
    return "kisarak" if so.get("ses_modu") == "azalarak" else "yorumlar"


def son_kisim_uygula(p, secim, sn=None):
    """Projeyi yerinde değiştirir. yorumlar = ses kısılmaz; kisarak = ses azar azar kısılıp biter;
    yere_kadar = ana akış `sn` kaynak saniyesinde biter, yorumlar oradan başlar (ses kısılmaz). Geçersizse ValueError."""
    if secim not in SON_SECIMLER:
        raise ValueError("Bilinmeyen son seçeneği.")
    an, so = p["bolumler"]["ana"], p["bolumler"]["son"]
    D = float(p["kaynak"]["sure"])
    if secim == "yere_kadar":
        if sn is None or not (an["bas"] + 0.5 <= float(sn) <= D - 0.5):
            raise ValueError("Seçtiğin an videonun içinde olmalı (başlangıçtan en az yarım sn sonra).")
        sn = round(float(sn), 3)
        sure = max(3.0, so["bit"] - so["bas"])
        an["bit"] = sn
        so["bas"] = sn
        so["bit"] = round(min(D, sn + sure), 3)
        so["ses_modu"], so["secim"] = "normal", "yere_kadar"
        an["kesilenler"] = [[a, min(b, sn)] for a, b in (an.get("kesilenler") or []) if a < sn]
    else:
        so["ses_modu"] = "azalarak" if secim == "kisarak" else "normal"
        so.pop("secim", None)


def yorum_sonucunu_uygula(p, sonuc):
    """Yorum ekle diyaloğunun sonucunu projeye yazar (yerinde). sonuc: {"ogeler": [...] | "oge": {...}, "son_secim": ..., "son_sn": ...}.
    -> eklenen yorum sayısı. Geçersiz son seçeneği ValueError atar (yorumlar yine eklenir)."""
    from olayani.medya import yorum_anim as ya
    if "yorumlar" in sonuc and "baslangic_sn" in sonuc:          # frontend-2 diyalog biçimi (yorum_ekle.uygula)
        from arayuz.edit.yorum_ekle import uygula
        n = len(uygula(p, sonuc))
        mod = (sonuc.get("son") or {}).get("mod")
        so, an = p["bolumler"]["son"], p["bolumler"]["ana"]
        if mod == "kadar":
            so["secim"] = "yere_kadar"
            an["bit"] = round(min(float(an["bit"]), float(so["bas"])), 3)
            so["bit"] = max(float(so["bit"]), float(so["bas"]))
        elif mod in ("yorumlar", "kis"):
            so.pop("secim", None)
        if n:
            p["yorumlar"]["aktif"] = True
        return n
    ogeler = list(sonuc.get("ogeler") or ([sonuc["oge"]] if sonuc.get("oge") else []))
    liste = p["yorumlar"]["ogeler"]
    n = 0
    for o in ogeler:
        yeni = ya.normallestir(dict(o))
        yeni.pop("_itme", None)
        yeni.setdefault("z", len(liste))
        if not yeni.get("id") or any(x.get("id") == yeni["id"] for x in liste):
            yeni["id"] = f"y{len(liste) + 1}_{int(time.time() * 1000) % 100000}"
        liste.append(yeni)
        n += 1
    if n:
        p["yorumlar"]["aktif"] = True
    if sonuc.get("son_secim"):
        son_kisim_uygula(p, sonuc["son_secim"], sonuc.get("son_sn"))
    return n
