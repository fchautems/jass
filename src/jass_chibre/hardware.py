"""Échantillon système facultatif. Aucun accès réseau ni dépendance GPU."""

import ctypes
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_stamp = -100.0
_prev = None
_last = {}


def _cpu():
    if os.name == "nt":
        fields = [ctypes.c_uint64() for _ in range(3)]
        if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(i) for i in fields)):
            raise OSError("GetSystemTimes")
        idle, kernel, user = (i.value for i in fields)
        return idle, kernel + user
    vals = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return vals[3] + vals[4], sum(vals)


def hardware():
    global _stamp, _prev, _last
    with _lock:
        now = time.monotonic()
        if now - _stamp < 5:
            return _last
        result = {}
        try:
            idle, total = _cpu()
            if _prev and total > _prev[1]:
                result["cpu"] = max(0, min(100, round(100 * (1 - (idle - _prev[0]) / (total - _prev[1])))))
            _prev = idle, total
        except (ValueError, OSError, IndexError):
            pass
        exe = shutil.which("nvidia-smi")
        if exe:
            try:
                line = subprocess.check_output(
                    [
                        exe,
                        "--query-gpu=utilization.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits",
                        "-i",
                        "0",
                    ],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=1.5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                gpu, used, capacity = map(int, line.strip().split(","))
                result.update(gpu=gpu, used=used, capacity=capacity)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        _stamp = now
        _last = result
        return result
