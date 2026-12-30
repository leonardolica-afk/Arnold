"""How a Qt object that is over leaves without taking its owner along.

A child process, a request or a server belongs to the object that started it, and slots connected to it often hold that
owner. When such a connection holds the *last* reference, a bare ``deleteLater()`` ends in a double delete: the child's
destructor drops the connection, the owner dies there and then, and deletes its children, the dying one among them. The
process aborts, rarely (only when the delete stays queued past the owner's last other reference) and far from the cause."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QCoreApplication, QObject

_hall: Optional[QObject] = None              # where objects wait for the event loop to delete them


def _waiting_room() -> Optional[QObject]:
    global _hall
    import shiboken6

    app = QCoreApplication.instance()
    if app is None:
        return None
    if _hall is None or not shiboken6.isValid(_hall) or _hall.parent() is not app:
        _hall = QObject(app)
    return _hall


def retire(obj: QObject) -> None:
    """Delete ``obj`` as soon as the event loop runs, and never through its owner.

    It moves to a parent of its own instead of having none: without a parent it would belong to Python and could be
    deleted at once, in the middle of its own signal."""
    obj.setParent(_waiting_room())
    obj.deleteLater()
