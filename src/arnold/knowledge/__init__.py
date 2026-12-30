"""The owner's knowledge vault: a folder of Markdown notes that Arnold reads, searches, links and, by strict rules, extends.

The files are the only truth. Everything else here is derived from them and may be deleted at any time.

* ``note.py``: one note read (front matter, headings, sections, ``[[links]]``, tags, how sure it is). Runs nothing it finds.
* ``files.py``: the only code that touches the folder: paths that cannot leave it, atomic writes, conflicts, earlier versions.
* ``index.py``: search, links and backlinks (SQLite FTS5 in Arnold's data folder), brought up to date note by note.
* ``watch.py``: notices every change in the folder, whoever made it.
* ``graph.py``: notes and links as a picture with places and groups.
* ``service.py``: all of it together for the app (Qt signals).

Nothing in the vault is ever written to the log, and nothing of it belongs into the repository.
"""
