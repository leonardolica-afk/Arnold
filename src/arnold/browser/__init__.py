"""Browser automation.

``policy`` (pure) and ``worker/`` (runs in the isolated venv-browser runtime)
must not import Qt; ``controller`` is the GUI-side owner of the worker.
"""
