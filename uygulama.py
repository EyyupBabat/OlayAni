#!/usr/bin/env python3
"""Olay Anı masaüstü arayüzü. Çalıştır: python uygulama.py  [--tepside] [--taklit]"""
import os
import sys

if sys.platform.startswith("linux"):
    # Qt videoları (Edit Konsolu, oynatıcı, kapak) Intel/AMD kartında (VAAPI) çözülür: NVIDIA/CUDA kare indirmesi yavaştı, çökme yapıyordu
    # ve GPU'yu Whisper/Gemma ile paylaşıyordu. VAAPI yoksa Qt yazılımla çözer. Canlı önizleme (mpv) bundan etkilenmez.
    os.environ.setdefault("QT_FFMPEG_DECODING_HW_DEVICE_TYPES", "vaapi")

from arayuz.giris import main

if __name__ == "__main__":
    os.environ["OLAYANI_GERCEK_ACILIS"] = "1"       # gerçek açılış: kesit motoru ve önizleme köprüsü yalnız bununla başlar
    sys.exit(main())
