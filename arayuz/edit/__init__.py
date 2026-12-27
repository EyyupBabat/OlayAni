"""Edit Konsolu (CapCut benzeri, tam ekran). Kullanım: from arayuz.edit import EditPenceresi; EditPenceresi(olay_klasoru).show()"""


def __getattr__(ad):
    if ad == "EditPenceresi":
        from arayuz.edit.edit_penceresi import EditPenceresi
        return EditPenceresi
    raise AttributeError(ad)
