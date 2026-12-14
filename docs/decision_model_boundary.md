# Decision-Model Boundary

- The current API transport implements chat/reasoning requests.
  It is not the mandatory interface for every model in Arnold.

- Browser decisions will have a separate adapter.
  Its conceptual input is:
  task goal + observed browser state + permitted action candidates.
  Its output is a typed selection or abstention, with optional
  probability metadata—not an assistant chat message.

- Laya is the leading candidate to evaluate, not a permanent dependency.
  Its integration must use its documented decision interface.
  Do not assume chat-completions, token streaming, GGUF, or llama.cpp
  compatibility for decision models.

- Reasoning and browser‑decision models must have independent
  configuration and state. Browser decisions must not depend on
  chat widgets or reuse chat conversation history automatically.
  The chat's single‑request restriction is not an application‑wide
  scheduling rule.

- Browser code owns observation, permitted‑action validation,
  execution, and verification. Model output proposes a decision;
  it does not grant permission or execute arbitrary code.
  Deterministic browser actions remain possible with models disabled.

