"""Synthetic service result shared by protocol and widget tests."""

from datetime import UTC, datetime

import pytest

from pc_diagnostic.inventory.models import (
    Battery,
    Bios,
    Board,
    Graphics,
    InventoryReport,
    MemoryModule,
    Processor,
    measured,
)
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


@pytest.fixture
def inventory_report():
    return InventoryReport(
        datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        measured(
            (Processor("CPU de teste A", "Exemplo", 8, 16, "AM5", 4300, 8192, 32768),)
        ),
        measured((Board("Exemplo", "Placa Aurora", "Rev. 2"),)),
        measured((Bios("Exemplo", "F12", "2025-10-18"),)),
        measured(
            (MemoryModule(16 * 2**30, "Exemplo", "DEMO-16", 34, 5200, "DIMM_A1"),)
        ),
        measured((Graphics("GPU de teste", "Exemplo", "31.0.1"),)),
        measured((Battery(76.5, False, 12540),)),
    )
