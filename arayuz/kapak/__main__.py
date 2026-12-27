"""Tek başına aç: python -m arayuz.kapak <olay_klasoru> [video.mp4]"""
import sys

from PySide6.QtWidgets import QApplication

from arayuz.ortak import tema as T
from . import KapakAdimi


def main():
    app = QApplication(sys.argv)
    T.font_kur(app)
    app.setStyleSheet(T.qss())
    if len(sys.argv) < 2:
        print("Kullanım: python -m arayuz.kapak <olay_klasoru> [video.mp4]")
        return 2
    w = KapakAdimi(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    w.kapak_secildi.connect(lambda y: (print("Kapak:", y), app.quit()))
    w.kapaksiz_devam.connect(app.quit)
    w.geri_istendi.connect(app.quit)
    w.resize(1280, 720)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
