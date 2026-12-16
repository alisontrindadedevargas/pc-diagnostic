"""Physical memory available to applications."""

import psutil

from pc_diagnostic.models import MemoryInfo


def collect_memory() -> MemoryInfo:
    memory = psutil.virtual_memory()
    return MemoryInfo(
        total_bytes=memory.total,
        available_bytes=memory.available,
        usage_percent=memory.percent,
    )
