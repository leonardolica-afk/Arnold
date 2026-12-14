## Model Library Rules

1. Implement only the explicitly requested M-step.
2. Extend the existing GUI stack; do not migrate frameworks.
3. Reuse the working downloader, runtime, and chat controller.
4. Browsing/selecting/downloading never changes the active backend.
5. Only an explicit "Use in Chat" action can request activation.
6. Keep API settings, credentials, conversation history, streaming, Stop, and process ownership unchanged.
7. This catalog initially supports public GGUF chat-model candidates. Do not assume every listed candidate is runtime-compatible.
8. Laya/decision models remain a separate integration boundary.
9. No real weight downloads or inference calls during automated tests.
10. After each step, run focused checks, update status, and stop.
