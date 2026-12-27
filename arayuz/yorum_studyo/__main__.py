"""Tek başına aç: python -m arayuz.yorum_studyo <olay_klasoru>"""
import sys

from PySide6.QtWidgets import QApplication

from arayuz.ortak import tema as T
from . import StudyoPenceresi


def main():
    app = QApplication(sys.argv)
    T.font_kur(app)
    app.setStyleSheet(T.qss())
    if len(sys.argv) < 2:
        print("Kullanım: python -m arayuz.yorum_studyo <olay_klasoru>")
        return 2
    p = StudyoPenceresi(sys.argv[1])
    p.yorumlar_guncellendi.connect(lambda d: print(f"{len(d['ogeler'])} yorum kutusu döndü"))
    p.kapandi.connect(app.quit)
    p.goster()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
