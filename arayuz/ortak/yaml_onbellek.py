"""config.yaml'ı her çağrıda saf-Python YAML ile ayrıştıran kesit ayar okuyucusuna (olayani.kesit.ayar._ham) dosya-değişim önbelleği.
Ölçüm: 170 olaylık listede olaylari_getir ~680 ms, bunun %97'si aynı config.yaml'ın 170 kez ayrıştırılması (arka planda GIL'i tutup arayüzü kasıyordu).
Dosya değişince (mtime_ns/boyut/inode) yeniden okunur; her çağrı derin kopya döner → davranış aynı. Servis katmanına dokunmaz (idempotent)."""
import copy
import os


def kur():
    try:
        from olayani.kesit import ayar
    except Exception:
        return False
    if getattr(ayar, "_olayani_onbellekli", False):
        return True
    asil = ayar._ham; durum = {"anahtar": None, "deger": {}}

    def _ham():
        try:
            s = os.stat(ayar.CONFIG)
            anahtar = (s.st_mtime_ns, s.st_size, s.st_ino)
        except OSError:
            return {}
        if anahtar != durum["anahtar"]:
            d = asil()
            durum.update(anahtar=anahtar, deger=d)
        return copy.deepcopy(durum["deger"])
    ayar._ham = _ham; ayar._olayani_onbellekli = True
    return True
