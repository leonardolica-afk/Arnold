"""Voice: speech recognition (faster-whisper) and synthesis (Kokoro), audio I/O and levels.

The models run in an isolated child process (``voice/worker``, inside ``runtimes/venv-voice``);
the GUI process owns the microphone and the speaker (QtMultimedia), so the light can follow
the audio that actually reaches playback.
"""
