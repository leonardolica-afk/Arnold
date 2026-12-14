"""Hardware detection used for model-fit estimates and runtime defaults.

Everything here is best effort and *blocking*; call :func:`probe` from a
background thread (see ``arnold.core.background``). Nothing is installed or
changed: only read-only queries are made (registry, ``GlobalMemoryStatusEx``,
``nvidia-smi`` when the NVIDIA driver provides it).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class GpuInfo:
    name: str
    vram_total_mb: int
    vram_free_mb: int
    driver: str = ""
    compute_capability: str = ""
    backend: str = "cuda"


@dataclass
class HardwareInfo:
    cpu_name: str = "unknown CPU"
    logical_cpus: int = 1
    ram_total_mb: int = 0
    ram_free_mb: int = 0
    gpus: list[GpuInfo] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def best_gpu(self) -> Optional[GpuInfo]:
        return max(self.gpus, key=lambda g: g.vram_total_mb, default=None)

    def to_dict(self) -> dict:
        return asdict(self)

    def summary(self) -> str:
        parts = [f"{self.cpu_name} ({self.logical_cpus} threads)",
                 f"{self.ram_total_mb / 1024:.1f} GB RAM"]
        gpu = self.best_gpu
        if gpu:
            parts.append(f"{gpu.name} ({gpu.vram_total_mb / 1024:.1f} GB VRAM)")
        else:
            parts.append("no CUDA GPU detected (CPU inference only)")
        return " · ".join(parts)


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    import platform

    return platform.processor() or "unknown CPU"


def _memory_mb() -> tuple[int, int]:
    if sys.platform == "win32":
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullTotalPhys // 2**20, status.ullAvailPhys // 2**20
        return 0, 0
    try:  # pragma: no cover - non-Windows
        pages = os.sysconf("SC_PHYS_PAGES")
        avail = os.sysconf("SC_AVPHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
        return pages * size // 2**20, avail * size // 2**20
    except (ValueError, OSError, AttributeError):
        return 0, 0


def parse_nvidia_smi(text: str) -> list[GpuInfo]:
    """Parse ``--query-gpu=name,memory.total,memory.free,driver_version,compute_cap``."""
    gpus: list[GpuInfo] = []
    for line in (text or "").splitlines():
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < 4:
            continue
        try:
            total = int(float(cells[1]))
            free = int(float(cells[2]))
        except ValueError:
            continue
        gpus.append(GpuInfo(name=cells[0], vram_total_mb=total, vram_free_mb=free,
                            driver=cells[3], compute_capability=cells[4] if len(cells) > 4 else ""))
    return gpus


def _nvidia_gpus(notes: list[str]) -> list[GpuInfo]:
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        candidate = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        exe = str(candidate) if candidate.is_file() else None
    if not exe:
        notes.append("nvidia-smi not found: no NVIDIA driver detected.")
        return []
    query = "--query-gpu=name,memory.total,memory.free,driver_version,compute_cap"
    try:
        out = subprocess.run([exe, query, "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=10, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as exc:
        notes.append(f"nvidia-smi failed: {exc}")
        return []
    if out.returncode != 0:
        # Older drivers do not know compute_cap; retry without it.
        try:
            out = subprocess.run([exe, query.rsplit(",", 1)[0], "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            return []
    return parse_nvidia_smi(out.stdout)


def probe() -> HardwareInfo:
    info = HardwareInfo()
    info.cpu_name = _cpu_name()
    info.logical_cpus = os.cpu_count() or 1
    info.ram_total_mb, info.ram_free_mb = _memory_mb()
    info.gpus = _nvidia_gpus(info.notes)
    return info


def disk_free_bytes(path: Path) -> Optional[int]:
    """Free bytes on the volume holding ``path`` (or its nearest existing parent)."""
    p = Path(path)
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return None
