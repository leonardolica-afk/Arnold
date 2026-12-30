"""How Arnold asks a server that gets a key or a conversation.

Qt follows a redirect by itself and takes every header along: a provider that was taken over, or a mistyped address, could send the key
and the whole conversation on to anybody (measured: both arrived). A request made here goes where it was sent and nowhere else; a server
that answers "go there" gets an error in words. The only place in Arnold where such a request is made (``tests/test_attacks.py``)."""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QUrl
from PySide6.QtNetwork import QNetworkRequest

ELSEWHERE = ("The server wants to send this request on to another address (HTTP {}). Arnold does not follow it: your key and your words would go "
             "there. Check the base URL.")


def request(url: str, headers: Optional[dict[str, str]] = None, timeout_ms: int = 0) -> QNetworkRequest:
    req = QNetworkRequest(QUrl(url))
    req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
    for name, value in (headers or {}).items():
        req.setRawHeader(name.encode(), value.encode())
    if timeout_ms:
        req.setTransferTimeout(timeout_ms)
    return req


def sent_on(status: Optional[int]) -> str:
    """The words for a redirect, "" for any other answer."""
    return ELSEWHERE.format(status) if status and 300 <= status < 400 else ""


__all__ = ["request", "sent_on"]
