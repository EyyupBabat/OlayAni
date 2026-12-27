"""`Son halini dosya olarak gör` penceresi (v5.2f): hızlı render'ın çıkardığı dosya AYRI küçük pencerede, kendi oynatıcısında açılır.
Ana Edit oynatıcısına, seçime ve oynatma çizgisine dokunmaz; kapatınca ana pencere olduğu gibi kalır (Esc / [Kapat])."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from arayuz.edit.edit_depo import ik
from arayuz.ortak import tema as T

log = logging.getLogger("olayani.arayuz.edit.dosya")
try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from arayuz.ortak.ses_cikisi import ses_cikisi
    from arayuz.ortak.video_yuzey import VideoYuzey
    MM_VAR = True
except Exception:       # noqa
    MM_VAR = False


class DosyaOnizleme(QWidget):
    kapandi = Signal()

    def __init__(self, yol, parent=None):
        super().__init__(None)
        self.setWindowFlag(Qt.Window, True)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setObjectName("DosyaOnizleme")
        self.setWindowTitle("Son hali (hızlı önizleme)")
        self.setStyleSheet(f"QWidget#DosyaOnizleme {{ background:{T.tok('zemin')}; }}")
        self.yol = Path(yol)
        ekran = (QGuiApplication.primaryScreen().availableGeometry().height() if QGuiApplication.primaryScreen() else 1000)
        h = min(960, int(ekran * 0.85))
        self.resize(int(h * 9 / 16) + 24, h + 76)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        self.player = self.video = self.ses = None
        if MM_VAR:
            try:
                self.video = VideoYuzey()
                self.player = QMediaPlayer(self)
                self.ses = ses_cikisi(self)
                self.player.setAudioOutput(self.ses)
                self.player.setVideoOutput(self.video.cikis)
                self.player.setSource(QUrl.fromLocalFile(str(self.yol)))
            except Exception as ex:      # noqa
                log.warning("dosya önizleme oynatıcısı kurulamadı: %s", ex)
                self.video = self.player = None
        if self.video is not None:
            v.addWidget(self.video, 1)
        else:
            et = QLabel("Video bu pencerede oynatılamadı. Dosyayı klasöründen açabilirsin:\n" + str(self.yol))
            et.setWordWrap(True)
            et.setAlignment(Qt.AlignCenter)
            et.setStyleSheet(f"{T.tip_qss('govde')} color:{T.tok('metin2')}; background:transparent;")
            v.addWidget(et, 1)
        alt = QHBoxLayout()
        alt.setSpacing(8)
        self.b_oynat = QPushButton(" Oynat")
        self.b_oynat.setIcon(ik("play", 16, T.tok("vurgu_ustu")))
        self.b_oynat.setProperty("tur", "birincil")
        self.b_oynat.setMinimumHeight(40)
        self.b_oynat.clicked.connect(self.oynat_duraklat)
        self.b_oynat.setEnabled(self.player is not None)
        self.b_kapat = QPushButton("Kapat")
        self.b_kapat.setProperty("tur", "ikincil")
        self.b_kapat.setMinimumHeight(40)
        self.b_kapat.clicked.connect(self.close)
        alt.addWidget(self.b_oynat)
        alt.addStretch(1)
        alt.addWidget(self.b_kapat)
        v.addLayout(alt)
        QShortcut(QKeySequence("Esc"), self, activated=self.close)
        if self.player is not None:
            self.player.playbackStateChanged.connect(self._durum)

    def oynat_duraklat(self):
        if self.player is None:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _durum(self, st):
        oy = st == QMediaPlayer.PlayingState
        self.b_oynat.setText(" Duraklat" if oy else " Oynat")
        self.b_oynat.setIcon(ik("pause" if oy else "play", 16, T.tok("vurgu_ustu")))

    def closeEvent(self, e):
        try:
            if self.player is not None:
                self.player.stop()
                self.player.setSource(QUrl())
        except Exception:       # noqa
            pass
        e.accept()
        self.kapandi.emit()
        self.deleteLater()
