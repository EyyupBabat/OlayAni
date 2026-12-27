"""Canlı Short önizlemesi için kare planı: edit_render ile AYNI zaman/kırpma/yerleşim/yorum hesabı, kare başına Python'da (<1 ms).

  plan = hazirla(proje, olay_klasoru=None) -> Plan      bir kez (proje değişince yeniden)
  plan.kare(t_cikti) -> dict      plan.cikti_sn(kaynak_sn, ana_tercih=True) -> çıktı sn | None      plan.sure (toplam çıktı sn)
olay_klasoru verilirse: bosluk_kes açıksa otomatik sessiz aralıklar kesilir (ffmpeg ses analizi, AĞIR: arka iş parçacığında çağırın) ve
yorum PNG yolları çözülür (metni değişmiş yorumun PNG'si edit/yorum_png/ altına üretilir). Verilmezse yorumda 'png' None kalır.

kare() dönüşü:
  t, kaynak_sn, bolum ('kanca'|'ana'|'son'), ses_kazanc (0-1, Qt ses seviyesi; seviye_db > 0 ise kırpılır) ve ses_kazanc_ham,
  katmanlar [{ad: 'tek'|'kamera'|'oyun'|'arka', kaynak_kutu (x,y,w,h kaynakta 0-1; 'arka' için tüm kare), hedef_kutu (x,y,w,h 1080x1920'de 0-1),
              yakinlastirma, bulanik (yalnız 'arka': kaynak bulanıklaştırılıp 1080x1920'yi doldurur, parlaklik)}]  (alttan üste çizim sırası),
  altyazi [{metin, bas, bit, konum_y (üst kenar, px), stil (proje stili), vurgu, kelimeler, gorunen_kelime (kelime_kelime: görünen sayı),
            olcek (pop animasyonu)}],
  yazilar [{metin, x, y (merkez, px), boyut, renk}],
  yorumlar [{id, png (mutlak yol | None), metin, nick, x, y (merkez, 1080x1920 px), w, h (olcek öncesi px), olcek, aci, opaklik, z}]  (z sırasıyla).
"""
import bisect
import math

from . import edit_proje as ep, yorum_anim as ya
from .yuz_kamera import kutu_coz

EN_COK_YORUM = 24      # edit_render.EN_COK_YORUM ile aynı
MIN_PARCA_SN = 0.1     # edit_render.MIN_PARCA_SN ile aynı


def _zoom(zl, T):
    """oto_edit.zoom_ifade'nin Python karşılığı (zl=[(bas,bit,oran,rampa)] kaynak sn)."""
    s = 1.0
    for a, b, A, r in zl:
        r = max(0.05, min(r, (b - a) / 2))
        u = min(max(min((T - a) / r, (b - T) / r), 0.0), 1.0)
        s += A * math.sin(math.pi / 2 * u) ** 2
    return s


def _lin(kareler, T):
    """edit_render._lin ile aynı: (cx, cy, olcek) anahtar karelerden doğrusal ara değer (uçlarda sabit)."""
    if len(kareler) == 1 or T < kareler[0]["t"]:
        k = kareler[0]
        return k["cx"], k["cy"], k["olcek"]
    for a, b in zip(kareler, kareler[1:]):
        if T < b["t"]:
            u = (T - a["t"]) / max(1e-3, b["t"] - a["t"])
            return tuple(a[x] + (b[x] - a[x]) * u for x in ("cx", "cy", "olcek"))
    k = kareler[-1]
    return k["cx"], k["cy"], k["olcek"]


class Plan:
    def __init__(self, p, harita, kamera, yer, yorumlar, t0, klasor, chat=None):
        self.p, self.harita, self.kamera, self.yer, self.t0 = p, harita, kamera, yer, t0
        self.chat = chat
        self.sure = harita[-1][1] if harita else 0.0
        self._bas = [h[0] for h in harita]
        k = p["kaynak"]
        self.W, self.H = k["genislik"], k["yukseklik"]
        self.kareler = p["kirpma"]["kareler"]
        self.zl = [(z["bas"], z["bit"], z["oran"], z["rampa"]) for z in p["zoomlar"]]
        # altyazı + yazı: çıktı aralıkları bir kez
        self.altyazi = []
        if p["altyazi"]["aktif"]:
            for q in p["altyazi"]["parcalar"]:
                for a, b in ep.kaynaktan_ciktilar(harita, q["bas"], q["bit"]):
                    self.altyazi.append((a, b, q["metin"], q["metin"].split()))
        self.yazilar = [(a, b, q) for q in p["yazilar"] for a, b in ep.kaynaktan_ciktilar(harita, q["bas"], q["bit"])]
        # yorumlar (render ile aynı sıra/sınır)
        self.yorumlar = []
        for o in sorted(yorumlar, key=lambda z: (z["z"], z["gecikme"]))[:EN_COK_YORUM]:
            bas, son = ya.ffmpeg_ifadeleri(o, t0=t0)["aralik"]
            self.yorumlar.append((o, bas, son))
        # ses
        so, se = p["bolumler"]["son"], p["ses"]
        self.seviye = 10 ** (se["seviye_db"] / 20)
        self.giris = se["giris_fade_sn"]
        son_sure = so["bit"] - so["bas"]
        self.az = min(so["azalma_sn"], son_sure) if so["ses_modu"] == "azalarak" else 0.0
        self.hedef = 10 ** (so.get("azalma_hedef_db", -60.0) / 20) if so.get("azalma_hedef_db", -60.0) > -59.9 else 0.0
        self.cikis = se["cikis_fade_sn"]

    # ---- zaman
    def _dilim(self, t):
        i = max(0, bisect.bisect_right(self._bas, t) - 1)
        return self.harita[i]

    def kaynak_sn(self, t):
        if not self.harita:
            return 0.0
        ob, oe, kb, ke, _ = self._dilim(t)
        return kb + min(max(t, ob), oe) - ob

    def cikti_sn(self, kaynak_sn, ana_tercih=True):
        """Kaynak saniyesinin çıktıdaki yeri. Kanca ana akışla çakışır: ana_tercih=True ise ana/son tercih edilir.
        Kesilmiş (boşluk) bir an -> sonraki tutulan an; kaynağın sonrası -> None."""
        adaylar = []
        for ob, oe, kb, ke, ad in self.harita:
            if kb - 1e-6 <= kaynak_sn <= ke + 1e-6:
                adaylar.append((ad == "kanca" if ana_tercih else 0, ob + kaynak_sn - kb))
        if adaylar:
            return min(adaylar)[1]
        sonra = [(kb, ob) for ob, oe, kb, ke, ad in self.harita if kb > kaynak_sn and ad != "kanca"]
        return min(sonra)[1] if sonra else None

    # ---- katmanlar
    def _katmanlar(self, T):
        """edit_render ile AYNI dilimler (ep.dilim_pikselleri): kamera/chat dilimi = bulanık arka + içerik, oyun dilimi cover (siyah bant yok)."""
        W, H = self.W, self.H
        zx = _zoom([z for z in self.zl if z[1] > T - 1 and z[0] < T + 1], T) if self.zl else 1.0
        dil = ep.dilim_pikselleri(self.p)
        yer = self.yer or ep.yerlesim(self.p)
        out = []
        for tur, y0, y1 in dil:
            hedef = (0.0, y0 / 1920, 1.0, (y1 - y0) / 1920)
            h = y1 - y0
            if tur in ("kamera", "chat"):
                kb = self.kamera if tur == "kamera" else self.chat
                if not kb:
                    continue
                cw, ch, cx, cy = ep.dilim_icerik(tur, kb["w"], kb["h"], h)
                out.append({"ad": "arka", "kaynak_kutu": (0.0, 0.0, 1.0, 1.0), "hedef_kutu": hedef, "yakinlastirma": 1.0,
                            "bulanik": yer["arka_plan_bulaniklik"], "parlaklik": yer["arka_plan_parlaklik"]})
                out.append({"ad": tur, "kaynak_kutu": (kb["x"] / W, kb["y"] / H, kb["w"] / W, kb["h"] / H),
                            "hedef_kutu": (cx / 1080, (y0 + cy) / 1920, cw / 1080, ch / 1920), "yakinlastirma": 1.0})
                continue
            r = 1080 / h
            box = ep.oyun_kaynak_kutusu(self.p, W, H, self.kamera)
            if box:
                gw_k, gh_k = box["w"] / zx, box["h"] / zx          # ölçekle + ortadan kırp = ortalı daha küçük kaynak kutusu
                kk = ((box["x"] + (box["w"] - gw_k) / 2) / W, (box["y"] + (box["h"] - gh_k) / 2) / H, gw_k / W, gh_k / H)
                out.append({"ad": "oyun", "kaynak_kutu": kk, "hedef_kutu": hedef, "yakinlastirma": zx})
                continue
            cx, cy, ol = _lin(self.kareler, T)
            OL = max(1.0, ol * zx)
            H0 = H if W >= H * r else W / r
            W0 = int(H0 * r) // 2 * 2
            H0 = int(H0) // 2 * 2
            bw, bh = W0 / OL, H0 / OL
            bx = min(max(cx * W - bw / 2, 0), W - bw)
            by = min(max(cy * H - bh / 2, 0), H - bh)
            out.append({"ad": "tek" if len(dil) == 1 else "oyun", "kaynak_kutu": (bx / W, by / H, bw / W, bh / H), "hedef_kutu": hedef, "yakinlastirma": OL})
        return out

    # ---- ses
    def _ses(self, t):
        g = self.seviye
        if self.giris > 0.001 and t < self.giris:
            g *= t / self.giris
        T = self.sure
        if self.az > 0.05:
            u = min(max((t - max(0.0, T - self.az)) / self.az, 0.0), 1.0)
            g *= (1 - u) if self.hedef == 0.0 else 1 - (1 - self.hedef) * u
        elif self.cikis > 0.001:
            g *= min(max((T - t) / self.cikis, 0.0), 1.0)
        return g

    def kare(self, t):
        t = min(max(float(t), 0.0), self.sure)
        if not self.harita:
            return {"t": t, "kaynak_sn": 0.0, "bolum": None, "katmanlar": [], "altyazi": [], "yazilar": [], "yorumlar": [], "ses_kazanc": 0.0, "ses_kazanc_ham": 0.0}
        ob, oe, kb, ke, ad = self._dilim(t)
        ks = kb + t - ob
        alt = []
        st = self.p["altyazi"]["stil"]
        for a, b, metin, kel in self.altyazi:
            if a <= t < b:
                gor, ol = len(kel), 1.0
                if st["vurgu"] == "kelime_kelime" and kel:
                    gor = min(len(kel), int((t - a) / max(1e-6, b - a) * len(kel)) + 1)
                elif st["vurgu"] == "pop":
                    ol = 0.7 + 0.3 * min(1.0, (t - a) / 0.14)
                alt.append({"metin": metin, "bas": a, "bit": b, "konum_y": st["konum_y"], "stil": st, "vurgu": st["vurgu"],
                            "kelimeler": kel, "gorunen_kelime": gor, "olcek": ol})
        yaz = [{"metin": q["metin"], "x": q["x"], "y": q["y"], "boyut": q["boyut"], "renk": q["renk"]} for a, b, q in self.yazilar if a <= t < b]
        yor = []
        tl = t - self.t0
        for o, bas, son in self.yorumlar:
            if t < bas or (son is not None and t > son):
                continue
            x, y, al, ol, ac = ya.konum(o, tl)
            if al <= 0.0:
                continue
            yor.append({"id": o.get("id"), "png": o.get("_png_yol"), "metin": o.get("metin", ""), "nick": o.get("nick"), "x": x, "y": y,
                        "w": o["w"], "h": o["h"], "olcek": ol, "aci": ac, "opaklik": al, "z": o["z"]})
        g = self._ses(t)
        return {"t": t, "kaynak_sn": ks, "bolum": ad, "katmanlar": self._katmanlar(ks), "altyazi": alt, "yazilar": yaz, "yorumlar": yor,
                "ses_kazanc": min(1.0, g), "ses_kazanc_ham": g}


def hazirla(proje, olay_klasoru=None):
    """Proje -> Plan. Render ile aynı: dogrula, (klasör varsa) boşluk kesme, kaynak süresine kırpılmış zaman haritası, kamera düzeni."""
    p, hata, _uyari = ep.dogrula(proje)
    if olay_klasoru is not None and p["bolumler"]["ana"]["bosluk_kes"]:
        p = ep.etkin_proje(olay_klasoru, p)
    D = p["kaynak"]["sure"]
    yeni, o = [], 0.0
    en_kisa = max(MIN_PARCA_SN, 3.0 / max(1.0, float(p["kaynak"].get("fps") or 30.0)))        # edit_render ile aynı
    for _ob, _oe, kb, ke, ad in ep.zaman_haritasi(p):
        kb, ke = max(0.0, kb), min(ke, D)
        if ke - kb >= en_kisa:
            yeni.append((round(o, 4), round(o + ke - kb, 4), kb, ke, ad))
            o += ke - kb
    kamera = yer = None
    if ep.kamera_aktif(p):
        try:
            kamera = kutu_coz(p["kirpma"]["ust_alt"]["kamera"], p["kaynak"]["genislik"], p["kaynak"]["yukseklik"])
            yer = ep.yerlesim(p)
        except (ValueError, KeyError, TypeError):
            kamera = None               # render da tek kutuya düşer
            p["kirpma"]["mod"] = "tek"
    chat = None
    if ep.yerlesim_sec(p)["chat"]:
        chat = ep.chat_kutusu(p, p["kaynak"]["genislik"], p["kaynak"]["yukseklik"])
        if not chat:
            p["kirpma"]["yerlesim"]["chat"] = False
    ogeler = ya.hazirla(p["yorumlar"]["ogeler"]) if p["yorumlar"]["aktif"] else []
    if olay_klasoru is not None:
        from .edit_render import yorum_png_hazirla
        yeni_o = []
        for oge in ogeler:
            o2 = yorum_png_hazirla(olay_klasoru, oge)
            o2["_itme"] = oge.get("_itme", [])
            yeni_o.append(o2)
        ogeler = yeni_o
    t0 = ep.son_bas_cikti(p)          # render ile aynı sıfır noktası
    return Plan(p, yeni, kamera, yer, ogeler, t0, olay_klasoru, chat)
