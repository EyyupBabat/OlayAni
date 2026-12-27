"""medya/arac: ffmpeg takılmaz, öksüz kalmaz; log döner; apad'li kısa parça biter (sentetik, ağsız, kısa)."""
import importlib
import os
import shutil
import subprocess
import sys
import textwrap
import time

import pytest

pytestmark = [pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg yok")]
KOD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def A(kok):
    return importlib.import_module("olayani.medya.arac")


@pytest.fixture
def klip(tmp_path):
    y = tmp_path / "k.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30:duration=2",
                        "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(y)],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return y


def _canli_ffmpeg(pid):
    try:
        return open(f"/proc/{pid}/stat").read().split()[2] != "Z"
    except OSError:
        return False


def test_calistir_sure_asimi_oldurur(A):
    t0 = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        A.calistir([sys.executable, "-c", "import time; time.sleep(60)"], timeout=1)
    assert time.time() - t0 < 10 and not A._CANLI


def test_calistir_varsayilan_sure_var(A):
    assert 0 < A.VARSAYILAN_SURE_SN <= 3600 and 0 < A.DURAKLAMA_SN and 0 < A.UST_SURE_SN


def test_ffmpeg_ust_sure_oldurur(A, monkeypatch):
    """Bitmeyen/çok yavaş ffmpeg ust süre aşılınca öldürülür, RuntimeError (takıldı)."""
    monkeypatch.setattr(A, "UST_SURE_SN", 2)
    t0 = time.time()
    with pytest.raises(RuntimeError, match="takıldı"):
        A.ffmpeg_calistir(["-re", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10", "-f", "null", "-"], "test_takili")
    assert time.time() - t0 < 15 and not A._CANLI


def test_apad_kisa_parca_biter(A, klip, tmp_path):
    """Kare süresinden kısa parça + apad: whole_dur ile sonlanma garantili (eski apad,atrim kilitlenmesi)."""
    for d in (0.03, 0.05, 0.1):
        fc = (f"[0:v]setpts=PTS-STARTPTS,fps=10,trim=duration={d},setpts=PTS-STARTPTS,crop=100:80[v];"
              f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS,"
              f"apad=whole_dur={d},atrim=duration={d},asetpts=PTS-STARTPTS[a]")
        r = A.calistir(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", "0", "-t", "0.13", "-i", str(klip), "-filter_complex", fc,
                        "-map", "[v]", "-map", "[a]", "-t", f"{d}", str(tmp_path / "o.mp4")], timeout=20)
        assert r.returncode == 0, r.stderr


def test_kaynakta_apad_sinirli():
    import re
    for f in ("edit_render.py", "oto_edit.py", "taslak.py"):
        s = open(os.path.join(KOD, "olayani", "medya", f), encoding="utf-8").read()
        assert not re.search(r"apad,", s), f"{f}: sınırsız apad"


@pytest.mark.skipif(os.name == "nt", reason="PDEATHSIG yalnız Linux; Windows'ta job nesnesi")
def test_ust_surec_olunce_cocuk_olur(tmp_path):
    kod = textwrap.dedent(f"""
        import os, sys
        sys.path.insert(0, {KOD!r})
        from olayani.medya import arac
        p = arac._popen([sys.executable, "-c", "import time; time.sleep(120)"])
        print(p.pid, flush=True)
        os._exit(0)          # atexit/finally çalışmaz: üst süreç aniden ölür
    """)
    env = dict(os.environ, OLAYANI_KOK=str(tmp_path))
    r = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, env=env, timeout=30)
    pid = int(r.stdout.split()[-1])
    for _ in range(200):         # yüklü bilgisayarda geç kapanabilir; gerçek öksüz 120 sn yaşar
        if not _canli_ffmpeg(pid):
            break
        time.sleep(0.1)
    assert not _canli_ffmpeg(pid), "çocuk süreç öksüz kaldı"


def test_bellek_logunda_dogru_ad(A, monkeypatch):
    monkeypatch.setattr(A, "_rss_mb", lambda pid: 9999)
    r = A.calistir([sys.executable, "-c", "import time; time.sleep(30)"], timeout=20)
    assert r.bellek
    log = A.LOG.read_text(encoding="utf-8")
    assert "bellek —" in log and "sleep RSS" not in log and os.path.basename(sys.executable) in log


def test_medya_log_doner(A):
    for i in range(40):
        A.log("x" * 100_000)
    ad = A.LOG.name
    dosyalar = sorted(p.name for p in A.LOG.parent.glob(ad + "*"))
    assert len(dosyalar) >= 2 and A.LOG.stat().st_size <= 3_100_000, dosyalar
