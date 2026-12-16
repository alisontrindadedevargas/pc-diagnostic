from types import SimpleNamespace

from pc_diagnostic.collectors import memory
from pc_diagnostic.models import MemoryInfo


def test_memory_uses_available_and_psutil_percent(monkeypatch):
    sample = SimpleNamespace(total=4096, free=128, available=3072, percent=25.0)
    monkeypatch.setattr(memory.psutil, "virtual_memory", lambda: sample)
    assert memory.collect_memory() == MemoryInfo(4096, 3072, 25.0)
