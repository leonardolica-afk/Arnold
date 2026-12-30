"""Arnold Updates: the record Arnold keeps of its own development, since its first version and the months before it.

* ``story.py``, ``decisions.py``, ``parts.py``, ``ahead.py``: the entries, written by hand in Arnold's own voice. Each says
  a thing twice, once for somebody who has never seen Arnold and once in technical depth, and brings its own diagrams.
* ``anatomy.py``: which parts Arnold had when, so that any version can be drawn as it was (``anatomy.at``).
* ``entries.py``: all of them together, the versions of ``core.about.CHANGELOG`` included.
* ``reports/``: one file per version since 0.68 with a summary, how it works, why, how it was checked and its own diagrams.
* ``library.py``: the database (SQLite with full-text search, ``record.db`` in the data folder), rebuilt from the entries when
  they change. It can be plugged to the reasoning model (``record.core``) and to the small one (``record.cortex``).
* ``speak.py``: what is given to a model that is asked about Arnold, how deep, and which diagrams go with it.

Adding to it: an entry in one of the four files, with a visual from ``draw.py``. ``tests/test_record.py`` checks that every
visual is valid, every file named exists and every link leads somewhere.
"""
