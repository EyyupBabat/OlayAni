"""Oyun kutusunu otomatik kadrajlama (hafif): kaynağın birkaç anahtar karesinden hareket + kenar ilgi merkezi, yoksa merkez.

  oyun_kadrajla(olay_klasoru, proje) -> {"x","y","w","h" (kaynak pikseli, çift), "cx","cy" (0-1 ilgi merkezi), "yontem": "hareket"|"merkez"}
Kutunun oranı oyun diliminin oranıdır (yalnız oyun: 9:16; kamera/chat açıksa onların kalan dilimi). Kamera ve chat kutuları ilgiden maskelenir.
  kadraj_uygula(proje, kutu) -> proje (yerinde): kamera varsa kirpma.ust_alt.oyun, yoksa kirpma.kareler[0] (cx, cy).
Tek ffmpeg çağrısı (düşük öncelik, tek iş parçacığı); ağır model yok.
"""
from pathlib import Path

import numpy as np

from . import edit_proje as ep
from .yuz_kamera import kareler


def _ilgi_merkezi(F, maske):
    """F (n,h,w,3) uint8 -> (cx, cy) 0-1 ya da None (anlamlı ilgi yok)."""
    g = F.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    hareket = np.abs(np.diff(g, axis=0)).mean(0) if len(g) > 1 else np.zeros(g.shape[1:], np.float32)
    kenar = np.abs(np.diff(g, axis=2, prepend=g[:, :, :1])).mean(0) * 0.25
    m = hareket + kenar
    m = np.where(maske, 0.0, m)
    top = float(m.sum())
    if top < 1.0:
        return None
    ys, xs = np.mgrid[0:m.shape[0], 0:m.shape[1]]
    return float((m * xs).sum() / top + 0.5) / m.shape[1], float((m * ys).sum() / top + 0.5) / m.shape[0]


def oyun_kadrajla(olay_klasoru, proje):
    p, _h, _u = ep.dogrula(proje)
    W, H = int(p["kaynak"]["genislik"]), int(p["kaynak"]["yukseklik"])
    r = ep.oyun_en_boy(p)
    bw, bh = (H * r, float(H)) if W >= H * r else (float(W), W / r)
    bw, bh = int(bw) // 2 * 2, int(bh) // 2 * 2
    cx = cy = 0.5
    yontem = "merkez"
    F = None
    try:
        F = kareler(Path(olay_klasoru) / p["kaynak"]["dosya"], 24)
    except Exception:           # noqa — dosya yok / çözülemedi: merkez
        F = None
    if F is not None:
        n, h, w, _ = F.shape
        maske = np.zeros((h, w), bool)
        for kutu in ((ep.kamera_aktif(p) and p["kirpma"]["ust_alt"]["kamera"]) or None, p["kirpma"].get("chat") if ep.yerlesim_sec(p)["chat"] else None):
            if kutu:
                x, y, kw, kh = (float(kutu[a]) for a in "xywh")
                if max(x, y, kw, kh) > 1.0:
                    x, y, kw, kh = x / W, y / H, kw / W, kh / H
                maske[int(y * h):int((y + kh) * h) + 1, int(x * w):int((x + kw) * w) + 1] = True
        c = _ilgi_merkezi(F, maske)
        if c:
            cx, cy, yontem = c[0], c[1], "hareket"
    x = int(min(max(cx * W - bw / 2, 0), W - bw)) // 2 * 2
    y = int(min(max(cy * H - bh / 2, 0), H - bh)) // 2 * 2
    return {"x": x, "y": y, "w": bw, "h": bh, "cx": round(cx, 4), "cy": round(cy, 4), "yontem": yontem}


def kadraj_uygula(proje, kutu):
    kr = proje["kirpma"]
    W, H = float(proje["kaynak"]["genislik"]), float(proje["kaynak"]["yukseklik"])
    if ep.kamera_aktif(proje):
        kr["ust_alt"]["oyun"] = {a: float(kutu[a]) for a in "xywh"}
    else:
        mx, my = (kutu["x"] + kutu["w"] / 2) / W, (kutu["y"] + kutu["h"] / 2) / H
        kr["kareler"] = [{"t": 0.0, "cx": round(mx, 4), "cy": round(my, 4), "olcek": 1.0}]
    return proje
