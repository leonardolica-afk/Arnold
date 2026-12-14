"""The browser worker: a separate process that owns one isolated Chromium.

It runs in its own environment (``runtimes/venv-browser``, browser-use
0.13.14) and talks to Arnold through JSON lines on stdin/stdout. Only typed,
validated actions are executed; model output is never run as code.

pages     observation -> candidate list, System 1 page format, System 2 text
rules     deterministic routing rules
reasoner  System 2 (the configured reasoning model) via an OpenAI-compatible API
decider   System 1 (Laya decision server) client
session   browser-use session wrapper: observe / execute / verify
agent     the task loop and two-speed router
main      the stdin/stdout protocol
"""
