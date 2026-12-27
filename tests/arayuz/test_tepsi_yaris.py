"""Pencere kapanınca hafif tepsi: eski süreçle yarış, tepsi.log, closeEvent yolu, config yolu, Windows başlatma bayrakları. Gerçek tepsi/soket yok."""
import os
import subprocess

import pytest
from PySide6.QtWidgets import QApplication

from arayuz import tepsi_hafif as th


class _SahteSoket:
    """Önce `yanit_sayisi` kez 'tamam' diyen sonra bağlanamayan soket (kapanmakta olan eski süreç taklidi)."""
    kalan = 0
    def __init__(self): self._v = False
    def connectToServer(self, ad): self._v = _SahteSoket.kalan > 0; _SahteSoket.kalan -= 1 if self._v else 0
    def waitForConnected(self, ms): return self._v
    def write(self, b): pass
    def flush(self): pass
    def waitForBytesWritten(self, ms): return True
    def waitForReadyRead(self, ms): return self._v
    def readAll(self): return b"tamam"
    def abort(self): pass


@pytest.fixture
def kok(tmp_path, monkeypatch):
    monkeypatch.setenv("OLAYANI_KOK", str(tmp_path)); monkeypatch.setattr(th, "time", th.time)
    return tmp_path


def test_eski_surec_soketi_birakinca_yeni_tepsi_baslar(monkeypatch):
    monkeypatch.setattr(th, "QLocalSocket", _SahteSoket); monkeypatch.setattr(th.time, "sleep", lambda s: None)
    _SahteSoket.kalan = 3
    assert th._mevcut_ornek(10.0) == ""                       # eski süreç 3 yoklama yanıt verdi, sonra soket kapandı -> beklenip başlanır
    _SahteSoket.kalan = 3
    assert th._mevcut_ornek(0.0) == "tamam"                   # bekleme yoksa (normal giriş) gerçekten açık sayılır


def test_main_eski_pid_bekler_ve_log_yazar(kok, monkeypatch, qtbot):
    monkeypatch.setattr(th, "QLocalSocket", _SahteSoket); monkeypatch.setattr(th.time, "sleep", lambda s: None)
    _SahteSoket.kalan = 2; olay = []
    monkeypatch.setattr(th, "_eski_bitsin", lambda pid, bekle_sn=12.0: olay.append(("bekle", pid)) or True)
    class _T:
        def __init__(self, *a, **k): olay.append("tepsi")
    monkeypatch.setattr(th, "Tepsi", _T)
    app = th.main(["x", "--tepside", "--eski-pid=4242"], test=True)
    assert olay == [("bekle", "4242"), "tepsi"], olay
    log = (kok / "logs" / "tepsi.log").read_text(encoding="utf-8")
    assert "eski_pid=4242" in log and "tek örnek denetimi geçti" in log and "tepsi simgesi gösteriliyor" in log
    if hasattr(app, "sunucu"): app.sunucu.close()


def test_hala_acik_ornek_varsa_cikar_ve_loglar(kok, monkeypatch):
    monkeypatch.setattr(th, "QLocalSocket", _SahteSoket); monkeypatch.setattr(th.time, "sleep", lambda s: None)
    _SahteSoket.kalan = 10 ** 6
    t = iter([0, 0, 0, 11, 11, 11, 11, 11, 11, 11]); monkeypatch.setattr(th.time, "time", lambda: next(t, 99))
    monkeypatch.setattr(th, "_eski_bitsin", lambda *a, **k: True)
    assert th.main(["x", "--tepside", "--eski-pid=1"], test=True) == 0
    assert "başka örnek var" in (kok / "logs" / "tepsi.log").read_text(encoding="utf-8")


def test_eski_bitsin_olu_pid_hemen_doner(monkeypatch):
    monkeypatch.setattr(th, "_pid_canli", lambda p: False)
    assert th._eski_bitsin(123) is True and th._eski_bitsin("yok") is True


def test_eski_bitsin_zaman_asimi(monkeypatch):
    monkeypatch.setattr(th, "_pid_canli", lambda p: True); monkeypatch.setattr(th.time, "sleep", lambda s: None)
    t = iter([0, 0, 5, 20]); monkeypatch.setattr(th.time, "time", lambda: next(t, 99))
    assert th._eski_bitsin(123, 12) is False


@pytest.mark.skipif(os.name == "nt", reason="Unix kolu; Windows'ta os.name taklidi pathlib'i bozar (Windows kolu ayrı test)")
def test_uygulamayi_baslat_log_ve_unix_bayragi(kok, monkeypatch):
    cagri = {}
    class P:
        def __init__(self, *a, **k): cagri.update(k)
    monkeypatch.setattr(subprocess, "Popen", P)
    monkeypatch.delenv("OLAYANI_SUREC_ACMA", raising=False); th.uygulamayi_baslat(["--tepside"])
    assert cagri["start_new_session"] is True and cagri["stdout"] not in (subprocess.DEVNULL, None) and cagri["stderr"] == subprocess.STDOUT
    assert "başlatılıyor: --tepside" in (kok / "logs" / "tepsi.log").read_text(encoding="utf-8")


def test_kod_veri_klasorunden_ayriyken_dogru_dosya_acilir(kok, monkeypatch, tmp_path):
    """Kurulu düzen: OLAYANI_KOK=veri, kod app/ içinde. Tepsi süreci veri/uygulama.py arayıp açılamıyordu."""
    import subprocess
    from pathlib import Path
    import arayuz.tepsi_hafif as th
    gelen = []
    monkeypatch.setattr(th, "KOK", tmp_path)
    monkeypatch.setattr(subprocess, "Popen", lambda a, **k: gelen.append(a))
    monkeypatch.delenv("OLAYANI_SUREC_ACMA", raising=False); th.uygulamayi_baslat(["--tepside"])
    assert Path(gelen[0][1]).is_file()


def test_uygulamayi_baslat_windows_bayraklari(kok, monkeypatch):
    cagri = {}
    class P:
        def __init__(self, *a, **k): cagri.update(k)
    monkeypatch.setattr(subprocess, "Popen", P); monkeypatch.setattr(th.os, "name", "nt")
    monkeypatch.delenv("OLAYANI_SUREC_ACMA", raising=False); th.uygulamayi_baslat(["--tepside"])
    assert cagri["creationflags"] & 0x200 and cagri["creationflags"] & 0x8 and "start_new_session" not in cagri


def test_hafife_gec_eski_pid_arguman_verir(monkeypatch):
    import arayuz.pencere as pw
    ar = []; monkeypatch.delenv("OLAYANI_TEPSI_LOG", raising=False)
    monkeypatch.setattr(th, "uygulamayi_baslat", lambda a=None: ar.append(a))
    pw._hafif_baslat(True)
    assert ar == [["--tepside", f"--eski-pid={os.getpid()}", "--balon"]]


def test_closeevent_tepsi_yokken_de_tepsiye_iner_ve_loglar(pencere_yap, gercek_kok, monkeypatch, qtbot):
    import arayuz.pencere as pw
    p = pencere_yap(); hafif = []; cikis = []; kayit = []
    p.tepsi = None
    monkeypatch.setattr(p, "_arka_planda_mi", lambda: True)
    monkeypatch.setattr(pw, "_hafif_baslat", lambda balon=False: hafif.append(balon)); monkeypatch.setattr(pw, "_log", kayit.append)
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: cikis.append(1)))
    p.close(); qtbot.wait(50)
    assert hafif and cikis and any("tepsiye iniliyor" in k for k in kayit), kayit


def test_closeevent_ayar_kapaliysa_tamamen_cikar(pencere_yap, monkeypatch, qtbot):
    import arayuz.pencere as pw
    p = pencere_yap(); hafif = []; kayit = []
    monkeypatch.setattr(p, "_arka_planda_mi", lambda: False)
    monkeypatch.setattr(pw, "_hafif_baslat", lambda balon=False: hafif.append(1)); monkeypatch.setattr(pw, "_log", kayit.append)
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: None))
    p.close(); qtbot.wait(50)
    assert not hafif and any("TAMAMEN" in k for k in kayit)


def test_arka_planda_mi_kurulu_config_yolunu_okur(pencere_yap, tmp_path, monkeypatch):
    from olayani import sistem
    p = pencere_yap()
    (tmp_path / "config.yaml").write_text("baslangic:\n  arka_planda: false\n", encoding="utf-8")
    monkeypatch.setattr(sistem, "ayar_klasoru", lambda: tmp_path)
    assert p._arka_planda_mi() is False
    (tmp_path / "config.yaml").write_text("baslangic:\n  arka_planda: true\n", encoding="utf-8")
    assert p._arka_planda_mi() is True
    (tmp_path / "config.yaml").write_text("baska: 1\n", encoding="utf-8")
    assert p._arka_planda_mi() is True                         # ayar yoksa varsayılan: tepsiye in
