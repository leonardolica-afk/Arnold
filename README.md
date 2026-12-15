# Arnold

A local-first personal AI assistant for Windows. Arnold can:
- chat with a model running on your own GPU (llama.cpp) or with an OpenAI-compatible API you
  choose;
- download and manage GGUF models from Hugging Face;
- carry out browser tasks you authorise, in an isolated browser, with a fast decision model
  (Laya) handling the easy steps and your reasoning model the rest.

Nothing goes to a remote provider unless you selected it.

## Run

```powershell
.venv\Scripts\python.exe main.py
```

The first time (from the repository root, with Python 3.14 at `C:\Python314`):

```powershell
C:\Python314\python.exe -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements\app.txt
.venv\Scripts\python.exe scripts\setup_runtimes.py --all      # llama.cpp, browser worker, Laya runtime (~4 GB)
.venv\Scripts\python.exe scripts\setup_runtimes.py --check    # what is installed
```

Then, in the app:
1. **Models â†’ Discover**: download a GGUF model, then use it in Chat.
2. **Settings â†’ Decision model â†’ Download / Start** for the fast browser decisions.
3. **Settings â†’ Reasoning â†’ API profiles** if you want an API model; keys can be remembered in
   the Windows Credential Manager.

## Where things are

| what | where |
|---|---|
| settings, library, chats, tasks, logs, `.Brain/arnold.brain` (identity) | `%LOCALAPPDATA%\Arnold` |
| model weights | the standard Hugging Face cache (`%USERPROFILE%\.cache\huggingface\hub`) |
| runtimes (llama.cpp, `venv-browser`, `venv-laya`) | `runtimes\` (Git-ignored) |
| API keys | Windows Credential Manager, only if you tick "Remember", otherwise memory only |

## Develop

```powershell
.venv\Scripts\python.exe -m pip install -r requirements\dev.txt
.venv\Scripts\python.exe -m pytest tests -q                       # 322 tests, ~65 s
.venv\Scripts\python.exe scripts\benchmark_browser.py --model <path-to.gguf> --decision --repeats 3
.venv\Scripts\python.exe scripts\gui_acceptance.py main           # real models; then: ... reopen
```

Read next: `docs/ARCHITECTURE.md` (how it works), `docs/UPSTREAMS.md` (third-party components,
pinned versions, licences), `docs/PHASE1_ACCEPTANCE.md` (measured results), `docs/STATUS.md`,
`AGENTS.md` / `CLAUDE.md` (rules for contributors and coding agents). `HANDOFF.md` is the
original project brief, kept as history.
