"""Ağsız birim testleri: indirici (yerel HTTP sunucusu, Range/devam/duraklama) ve transkript yardımcıları."""
import hashlib
import http.server
import threading

import pytest

from olayani.analiz import modeller, transkript

VERI = bytes(range(256)) * 2000        # 512 KB


class _H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        r = self.headers.get("Range")
        bas = int(r.split("=")[1].rstrip("-")) if r else 0
        self.send_response(206 if r else 200)
        if r:
            self.send_header("Content-Range", f"bytes {bas}-{len(VERI) - 1}/{len(VERI)}")
        self.send_header("Content-Length", str(len(VERI) - bas))
        self.end_headers()
        self.wfile.write(VERI[bas:])


@pytest.fixture()
def sunucu(monkeypatch):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(modeller.ag, "proxy_adresi", lambda *a, **k: None)
    yield f"http://127.0.0.1:{s.server_port}/x"
    s.shutdown()


def test_indir_ve_atla(sunucu, tmp_path):
    h = tmp_path / "a.bin"
    sha = hashlib.sha256(VERI).hexdigest()
    assert modeller.indir(sunucu, h, len(VERI), sha, hiz_bps=10**8) == "indi"
    assert h.read_bytes() == VERI
    assert modeller.indir("http://127.0.0.1:1/yok", h, len(VERI), sha) == "atlandi"      # ağsız atlar


def test_devam(sunucu, tmp_path):
    h = tmp_path / "b.bin"
    (tmp_path / "b.bin.part").write_bytes(VERI[:100000])
    assert modeller.indir(sunucu, h, len(VERI), hiz_bps=10**8) == "indi"
    assert h.read_bytes() == VERI


def test_sha_hatasi(sunucu, tmp_path):
    with pytest.raises(modeller.IndirmeHatasi):
        modeller.indir(sunucu, tmp_path / "c.bin", len(VERI), "0" * 64, hiz_bps=10**8)
    assert not (tmp_path / "c.bin").exists()


def test_transkript_metni():
    s = [{"bas": 10155.4, "bit": 10157, "metin": "oha"}]
    assert transkript.metne_cevir(s) == "[2:49:15] oha"


def test_indir_ilerleme_ve_dogrulama_bildirir(sunucu, tmp_path):
    olaylar = []
    modeller.indir(sunucu, tmp_path / "p.bin", len(VERI), hashlib.sha256(VERI).hexdigest(), hiz_bps=10**8, ilerleme=lambda i, t, a: olaylar.append((i, t, a)))
    assert olaylar[0][2] == "indiriyor" and olaylar[-1] == (len(VERI), len(VERI), "dogrulaniyor")


def test_indir_ag_yoksa_sinirli_denemeden_sonra_turkce_hatayla_biter(tmp_path, monkeypatch):
    monkeypatch.setattr(modeller.ag, "proxy_adresi", lambda *a, **k: None); monkeypatch.setattr(modeller.ag, "tazele", lambda *a, **k: None)
    monkeypatch.setattr(modeller, "_bekle", lambda sn: None)
    mesajlar = []
    with pytest.raises(modeller.IndirmeHatasi, match="internet bağlantısı koptu"):
        modeller.indir("http://127.0.0.1:1/yok", tmp_path / "x.bin", 10, hiz_bps=10**8, ag_deneme=3, log=mesajlar.append)
    assert len(mesajlar) == 3 and "3 sn" in mesajlar[0] and "(1/3)" in mesajlar[0]


def test_iptal_indirmeyi_durdurur_yarim_dosya_kalir(sunucu, tmp_path):
    modeller.iptal_et()
    try:
        with pytest.raises(modeller.IndirmeIptal):
            modeller.indir(sunucu, tmp_path / "i.bin", len(VERI), hiz_bps=10**8)
    finally:
        modeller.iptal_sifirla()
    assert not (tmp_path / "i.bin").exists()
    assert modeller.indir(sunucu, tmp_path / "i.bin", len(VERI), hiz_bps=10**8) == "indi"          # sıfırlanınca yeniden indirilebilir
