"""Reasoning (System 2) access: one OpenAI-compatible pipeline for local and API models.

protocol   request/response shapes        sse       streaming parser
endpoints  explicit backend resolution    context   context-window budgeting
client     cancellable streaming client
"""
