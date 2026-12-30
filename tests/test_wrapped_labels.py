"""A wrapped label takes the height its text needs at its real width (0.44).

In Settings the grey notes under a field sat in rows four to six times taller than their text (measured: 78 px
for a note that needs 13 px at its width): a word-wrapped label reports the height of a narrow guess, and inside
a scrolling column nothing asks it again at the width it got."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QLabel

from helpers import pump


@pytest.fixture
def services(qapp, keyring_backend):
    from arnold.core.credentials import CredentialStore
    from arnold.services import Services

    s = Services(credentials=CredentialStore(backend=keyring_backend))
    yield s
    s.cortex.server._set_state("stopped")
    s.shutdown()
    pump(qapp, 0.1)


@pytest.mark.parametrize("width", [1500, 900])
def test_the_notes_in_settings_are_as_tall_as_their_text(qapp, services, width):
    from arnold.ui.settings_page import SettingsPage

    page = SettingsPage(services)
    page.resize(width, 900)
    page.show()
    pump(qapp, 0.2)
    notes = [lab for lab in page.findChildren(QLabel) if lab.isVisible() and lab.wordWrap() and len(lab.text()) > 120]
    assert len(notes) >= 2
    for lab in notes:
        need = lab.heightForWidth(lab.width())
        assert need > 0 and lab.height() <= need + 8, (lab.height(), need, lab.text()[:40])
    page.close()
    page.deleteLater()


def test_a_wrapped_label_still_grows_when_it_gets_narrow(qapp):
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from arnold.ui.widgets import label

    host = QWidget()
    lay = QVBoxLayout(host)
    note = label("words " * 80, "faint")
    lay.addWidget(note)
    lay.addStretch(1)
    host.resize(900, 600)
    host.show()
    pump(qapp, 0.1)
    wide = note.height()
    host.resize(300, 600)
    pump(qapp, 0.1)
    assert note.height() > wide * 2 and note.height() >= note.heightForWidth(note.width()) - 2
    host.close()
