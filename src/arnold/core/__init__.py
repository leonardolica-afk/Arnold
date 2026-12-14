"""Core services shared by every Arnold subsystem.

paths        filesystem locations (data dir, runtimes)
config       the single non-secret configuration store
credentials  API keys: session memory + opt-in OS credential store
identity     the durable identity/personality file (.Brain/arnold.brain)
conversations persisted chat conversations
tasks        the shared Chat <-> Browser task record
hardware     CPU/RAM/GPU detection
procjob      ties child processes to Arnold's lifetime (Windows Job Object)
logsetup     logging with secret redaction
background   run blocking work off the GUI thread
"""
