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
def smart_data():
    """Synthetic smartctl 1.0 documents. No external provider or device."""

    def build(kind="ata", code=0):
        nvme = kind == "nvme"
        header = {"json_format_version": [1, 0], "smartctl": {"exit_status": code}}
        if kind == "scan":
            return {
                **header,
                "devices": [build(key)["device"] for key in ("ata", "nvme")],
            }
        doc = {
            **header,
            "device": {
                "name": "/dev/nvme0" if nvme else "/dev/sda",
                "type": kind,
                "protocol": "NVMe" if nvme else "ATA",
            },
            "model_name": "Demo NVMe 2 TB" if nvme else "Demo SSD SATA 1 TB",
            "firmware_version": "DEMO.1",
            "user_capacity": {
                "bytes": 2_000_000_000_000 if nvme else 1_000_000_000_000
            },
            "temperature": {"current": 34},
            "power_on_time": {"hours": 1250},
            "power_cycle_count": 86,
            "smart_status": {"passed": True},
        }
        if nvme:
            doc["smart_status"]["nvme"] = {"value": 0}
            doc["nvme_smart_health_information_log"] = {
                "critical_warning": 0,
                "available_spare": 99,
                "available_spare_threshold": 10,
                "percentage_used": 7,
                "media_errors": 0,
                "unsafe_shutdowns": 2,
                "temperature": 34,
                "power_on_hours": 1250,
                "power_cycles": 86,
            }
        else:
            doc["smart_support"] = {"available": True, "enabled": True}
            doc["ata_smart_attributes"] = {
                "table": [
                    {
                        "id": i,
                        "name": name,
                        "value": 100,
                        "worst": 99,
                        "thresh": threshold,
                        "raw": {"value": raw},
                        "when_failed": "",
                    }
                    for i, name, threshold, raw in (
                        (5, "Reallocated_Sector_Ct", 10, 0),
                        (9, "Power_On_Hours", 0, 1250),
                        (12, "Power_Cycle_Count", 0, 86),
                        (194, "Temperature_Celsius", 0, 34),
                        (197, "Current_Pending_Sector", 0, 0),
                        (198, "Offline_Uncorrectable", 0, 0),
                    )
                ]
            }
        return doc

    return build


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
