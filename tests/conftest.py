"""Synthetic service result shared by protocol and widget tests."""

from datetime import UTC, datetime

import pytest

from pc_diagnostic.models import (
    CpuInfo,
    DiagnosticReport,
    MemoryInfo,
    StorageVolume,
    SystemInfo,
)


@pytest.fixture
def sample_report():
    gib = 1024**3
    return DiagnosticReport(
        datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        SystemInfo("Windows", "10.0", "AMD64", 93784),
        CpuInfo("CPU de teste", 4, 8, 3200.0, 12.5),
        MemoryInfo(16 * gib, 10 * gib, 37.5),
        (StorageVolume("volume_1", "NTFS", 256 * gib, 64 * gib, 192 * gib, 25, "C:"),),
        (),
    )
