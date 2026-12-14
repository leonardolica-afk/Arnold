from __future__ import annotations

from typing import Any


def build_chat_request(model_id: str, messages: list[dict[str, Any]], stream: bool = False) -> dict[str, Any]:
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("Model ID must be a non-empty string.")
    if not isinstance(messages, list):
        raise ValueError("Messages must be a list of dictionaries.")
    if not isinstance(stream, bool):
        raise ValueError("Stream must be a boolean.")

    validated_messages = []
    for msg in messages:
        if not isinstance(msg, dict):
            raise ValueError("Each message must be a dictionary.")
        if "role" not in msg or "content" not in msg:
            raise ValueError("Each message must contain 'role' and 'content' keys.")
        if not isinstance(msg["role"], str) or not isinstance(msg["content"], str):
            raise ValueError("Message 'role' and 'content' must be strings.")
        validated_messages.append({"role": msg["role"], "content": msg["content"]})

    return {
        "model": model_id.strip(),
        "messages": validated_messages,
        "stream": stream,
    }


def extract_assistant_text(response: dict[str, Any]) -> str:
    if not isinstance(response, dict):
        raise ValueError("Response must be a dictionary.")
    
    choices = response.get("choices")
    if not isinstance(choices, list):
        raise ValueError("Response missing 'choices' list.")
    if not choices:
        raise ValueError("Response choices list is empty.")
    
    first_choice = choices[0]
    if not isinstance(first_choice, dict):
        raise ValueError("Response choice must be a dictionary.")
    
    message = first_choice.get("message")
    if not isinstance(message, dict):
        raise ValueError("Choice missing 'message' dictionary.")
    
    content = message.get("content")
    if content is None or not isinstance(content, str):
        raise ValueError("Message missing or invalid 'content' string.")
    
    return content
