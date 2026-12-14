"""Local models: discovery (hub), downloads, the installed library and the runtime.

hub         pure Hugging Face helpers (validation, quantization, shaping)
hub_cli     helper *process* doing all Hugging Face network/disk work
hub_client  asynchronous Qt wrapper for search/details requests
downloads   the single download pipeline (jobs, cancel, retry, verify)
registry    installed models (models.json) + Hugging Face cache scan
gguf        GGUF header reader (architecture, context, parameters)
compat      architecture support + memory-fit estimates
runtime     the llama-server process (load/unload, readiness)
"""
