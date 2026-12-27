"""Kanal sağlığı: gizli engel (shadow ban) BELİRTİLERİ (docs/youtube_kurallari.md bölüm 10, D19). Saf hesap, ağ yok.

Girdi: Analytics `dimensions=day,insightTrafficSourceType, metrics=views` satırları [[ 'YYYY-MM-DD', kaynak, izlenme ], ...].
İki otomatik kontrol:
  1) Ani çöküş: tek günde taban çizgisinin %70+ altına düşüş (önceki gün hâlâ normal). 4-5 güne yayılan düşüş belirti DEĞİL.
  2) Trafik denklemi: arama normal giderken algoritma trafiği (Shorts akışı + önerilen + göz atma) yarıya inmiş.
Kurallar:
  - Satırı olmayan gün "veri yok"tur, 0 sayılmaz. Son veri günü yarım olabilir (Analytics 1-3 gün gecikir), karşılaştırmaya girmez.
  - Az veride (taban < ESIK_GUNLUK izlenme/gün ya da yetersiz gün) hiçbir belirti üretilmez: "yetersiz".
  - Sonuç kanıt değildir; arayüz yalnız pasif kartta gösterir (bildirim yok).
"""
from statistics import median

ALGORITMA = {"SHORTS", "RELATED_VIDEO", "SUBSCRIBER"}   # SUBSCRIBER = Studio'daki "Göz atma özellikleri" (ana sayfa, abonelik akışı)
ARAMA = {"YT_SEARCH"}
ESIK_GUNLUK = 50          # taban günlük izlenme bundan azsa yüzde hesapları anlamsız
ESIK_ALGO = 30            # denklem için önceki dönemde günlük algoritma izlenmesi en az
ESIK_ARAMA = 3            # denklem için önceki dönemde günlük arama izlenmesi en az
COKUS_ORAN = 0.30         # gün, tabanın %30'u ya da altı → %70+ düşüş
ONCEKI_NORMAL = 0.60      # çöküşten önceki gün tabanın en az %60'ı olmalı (yoksa yavaş düşüştür)
TABAN_GUN = 14
TABAN_UST = 28
SON_GUN, ONCE_GUN = 7, 21

ELLE = ["Son videonun başlığını gizli sekmede (Ctrl+Shift+N) YouTube'da birebir arat. Hiç çıkmıyorsa aramadan düşmüş olabilir.",
        "Studio → Analiz → bir video → Kitle → yaş: iyi giden ve kötü giden dönemden birer videoyu karşılaştır. "
        "Dağılım çok farklıysa bildirimsiz yaş kısıtlaması olabilir."]
NOT = "Bunlar belirti, kanıt değil. Düşüşlerin çoğunun sebebi videonun kendisidir (eğitmen de shadow ban'ın çoğu zaman bahane olduğunu söylüyor)."


def _gunlere_bol(satirlar):
    """-> {gun: {'toplam', 'algo', 'arama'}} (yalnız satırı olan günler)."""
    g = {}
    for s in satirlar or []:
        try:
            gun, kaynak, iz = str(s[0]), str(s[1]), float(s[2] or 0)
        except (IndexError, TypeError, ValueError):
            continue
        d = g.setdefault(gun, {"toplam": 0.0, "algo": 0.0, "arama": 0.0})
        d["toplam"] += iz
        if kaynak in ALGORITMA:
            d["algo"] += iz
        elif kaynak in ARAMA:
            d["arama"] += iz
    return g


def _kontrol(kod, ad, durum, ayrinti):
    return {"kod": kod, "ad": ad, "durum": durum, "ayrinti": ayrinti}


def _cokus(gunler, deger):
    """Taranan bütün günlerde (en yeniden geriye) tek günlük çöküş arar; o günden beri düşük kalmışsa belirti.
    Taban = o günden önceki en çok TABAN_UST gün ortancası (en az TABAN_GUN gün): kısa bir viral sıçrama tabanı şişirmesin."""
    ad = "Ani çöküş"
    if len(gunler) < TABAN_GUN + 2:
        return _kontrol("cokus", ad, "yetersiz", f"En az {TABAN_GUN + 2} günlük veri gerekiyor (şu an {len(gunler)}).")
    olculebilir = False
    for i in range(len(gunler) - 1, TABAN_GUN - 1, -1):
        taban = median(deger[g] for g in gunler[max(0, i - TABAN_UST):i])
        if taban < ESIK_GUNLUK:
            continue
        olculebilir = True
        v, onceki = deger[gunler[i]], deger[gunler[i - 1]]
        sonrasi = [deger[g] for g in gunler[i + 1:]]
        if v <= COKUS_ORAN * taban and onceki >= ONCEKI_NORMAL * taban and all(x <= 0.5 * taban for x in sonrasi):
            dusus = round(100 * (1 - v / taban))
            return _kontrol("cokus", ad, "belirti", f"{gunler[i]} günü izlenme tek günde %{dusus} düştü ve o günden beri düşük "
                                                    f"(normal ~{round(taban)}/gün → {round(v)}).")
    son = median(deger[g] for g in gunler[-TABAN_GUN:])
    if not olculebilir:
        return _kontrol("cokus", ad, "yetersiz", f"Günlük izlenme ölçmek için az (ortanca {round(son)}, en az {ESIK_GUNLUK} gerekir).")
    return _kontrol("cokus", ad, "iyi", f"Tek günlük sert düşüş yok (son 2 hafta ~{round(son)} izlenme/gün).")


def _denklem(gunler, veri):
    ad = "Trafik denklemi"
    if len(gunler) < SON_GUN + 14:
        return _kontrol("denklem", ad, "yetersiz", f"En az {SON_GUN + 14} günlük veri gerekiyor (şu an {len(gunler)}).")
    son, once = gunler[-SON_GUN:], gunler[-(SON_GUN + ONCE_GUN):-SON_GUN]

    def ort(gl, k):
        return sum(veri[g][k] for g in gl) / len(gl)
    algo_s, algo_o, ara_s, ara_o = ort(son, "algo"), ort(once, "algo"), ort(son, "arama"), ort(once, "arama")
    if algo_o < ESIK_ALGO or ara_o < ESIK_ARAMA:
        return _kontrol("denklem", ad, "yetersiz", "Arama ve önerilen trafiği karşılaştırmak için henüz az izlenme var.")
    if algo_s <= 0.5 * algo_o and ara_s >= 0.8 * ara_o:
        return _kontrol("denklem", ad, "belirti", f"Arama normal (~{round(ara_o)} → {round(ara_s)}/gün) ama Shorts akışı/önerilen trafik "
                                                f"yarıdan fazla düştü (~{round(algo_o)} → {round(algo_s)}/gün).")
    return _kontrol("denklem", ad, "iyi", "Arama ve önerilen trafik birlikte hareket ediyor.")


def saglik_degerlendir(satirlar):
    """-> {'durum': 'iyi'|'belirti'|'yetersiz', 'kontroller': [{kod, ad, durum, ayrinti}], 'elle': [str], 'not': str,
    'son_tam_gun': 'YYYY-MM-DD'|None}"""
    veri = _gunlere_bol(satirlar)
    gunler = sorted(veri)[:-1]               # son veri günü yarım olabilir
    toplam = {g: veri[g]["toplam"] for g in gunler}
    kontroller = [_cokus(gunler, toplam), _denklem(gunler, veri)]
    durumlar = {k["durum"] for k in kontroller}
    durum = "belirti" if "belirti" in durumlar else ("iyi" if "iyi" in durumlar else "yetersiz")
    return {"durum": durum, "kontroller": kontroller, "elle": list(ELLE), "not": NOT, "son_tam_gun": gunler[-1] if gunler else None}
