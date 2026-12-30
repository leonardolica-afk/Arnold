"""What was said before, in other conversations: whether a message asks for it, where it stands, and what the turn is told.

``search`` reads the question and finds the exchanges in the event log (``core/memory.py``); ``turn`` is what the chat calls. No
model decides whether, when or what to look up. A chat off the record is not in the log, so it cannot be found."""
