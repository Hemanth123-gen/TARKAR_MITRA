"""Reports GPU, memory and worker availability (sent to the server every few seconds)."""
from __future__ import annotations

import shutil
import subprocess


def gpu() -> dict:
    """GPU name, memory and load from nvidia-smi (empty if there is no NVIDIA GPU)."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run(  # noqa: S603 - fixed command, no user input
            [exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3, check=True).stdout
        name, used, total, util, temp = [p.strip() for p in out.splitlines()[0].split(",")]
        return {"name": name, "memory_used_mb": int(used), "memory_total_mb": int(total),
                "utilization_pct": int(util), "temperature_c": int(temp)}
    except (subprocess.SubprocessError, ValueError, IndexError, OSError):
        return {}
