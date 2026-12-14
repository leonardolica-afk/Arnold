from __future__ import annotations

import json
from uuid import uuid4
from typing import Any, Optional
from PySide6.QtCore import QObject, QUrl, QTimer, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from .protocol import build_chat_request, extract_assistant_text


class ChatApiTransport(QObject):
    response_received = Signal(str, dict)  # request_id, result_dict

    def __init__(self, manager: Optional[QNetworkAccessManager] = None, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.manager = manager if manager is not None else QNetworkAccessManager(self)

    def send_chat_completion(
        self,
        base_url: str,
        model_id: str,
        messages: list[dict[str, Any]],
        api_key: Optional[str] = None,
        timeout_ms: int = 30000,
        request_id: Optional[str] = None,
    ) -> str:
        req_id = request_id if request_id is not None else str(uuid4())

        try:
            payload = build_chat_request(model_id=model_id, messages=messages, stream=False)
        except Exception as e:
            self.response_received.emit(req_id, {"success": False, "error": f"Invalid request: {str(e)}"})
            return req_id

        base = base_url.strip().rstrip("/")
        if base.endswith("/chat/completions"):
            endpoint = base
        else:
            endpoint = f"{base}/chat/completions"

        url = QUrl(endpoint)
        request = QNetworkRequest(url)
        request.setHeader(QNetworkRequest.ContentTypeHeader, "application/json")

        if api_key and api_key.strip():
            request.setRawHeader(b"Authorization", f"Bearer {api_key.strip()}".encode("utf-8"))

        try:
            data = json.dumps(payload).encode("utf-8")
        except Exception as e:
            self.response_received.emit(req_id, {"success": False, "error": f"Failed to serialize payload: {str(e)}"})
            return req_id

        reply = self.manager.post(request, data)

        timer = QTimer(self)
        timer.setSingleShot(True)

        def handle_timeout() -> None:
            if reply.isRunning():
                reply.abort()
                self.response_received.emit(req_id, {"success": False, "error": "Request timed out."})
            timer.deleteLater()

        timer.timeout.connect(handle_timeout)
        timer.start(timeout_ms)

        def handle_finished() -> None:
            timer.stop()
            timer.deleteLater()
            reply.deleteLater()

            if reply.error() != QNetworkReply.NoError:
                error_str = reply.errorString()
                self.response_received.emit(req_id, {"success": False, "error": f"Network error: {error_str}"})
                return

            try:
                raw_bytes = reply.readAll()
                response_text = bytes(raw_bytes).decode("utf-8")
                response_dict = json.loads(response_text)
            except Exception as e:
                self.response_received.emit(req_id, {"success": False, "error": f"Malformed response JSON: {str(e)}"})
                return

            try:
                assistant_text = extract_assistant_text(response_dict)
                self.response_received.emit(req_id, {"success": True, "text": assistant_text})
            except Exception as e:
                self.response_received.emit(req_id, {"success": False, "error": f"Invalid response format: {str(e)}"})

        reply.finished.connect(handle_finished)
        return req_id
