"""The application-wide event filter (ui/polish.py) sees every event of every object."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent

from arnold.ui import polish


class Probe:
    """Stands for an object in the middle of being destroyed: asking what it is must not happen."""
    touched = 0

    @property
    def __class__(self):  # isinstance() falls back to __class__
        Probe.touched += 1
        return object


@pytest.mark.parametrize("kind", [QEvent.Type.ChildRemoved, QEvent.Type.Destroy if hasattr(QEvent.Type, "Destroy")
                                  else QEvent.Type.DeferredDelete, QEvent.Type.Paint, QEvent.Type.Timer,
                                  QEvent.Type.Hide, QEvent.Type.UpdateRequest])
def test_events_it_does_not_handle_never_touch_the_object(qapp, kind):
    # Deleting a window sends ChildRemoved and the like for half-destroyed widgets; the filter asked each
    # one whether it was a scroll bar, and the test suite's native abort happened right there
    finish = polish.install(qapp)
    Probe.touched = 0
    assert finish.eventFilter(Probe(), QEvent(kind)) is False
    assert Probe.touched == 0
