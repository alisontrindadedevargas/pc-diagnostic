"""Provider validation and the discovery boundary, without executing smartctl."""

import json
import os
from dataclasses import FrozenInstanceError

import pytest

from pc_diagnostic.storage_health.commands import (
    MAX_DEVICES,
    executable,
    query_command,
    scan_command,
)
from pc_diagnostic.storage_health.models import Device, Discovery, Operation
from pc_diagnostic.storage_health.parser import discovery


@pytest.fixture
def provider(tmp_path):
    fake = tmp_path / ("smartctl.exe" if os.name == "nt" else "smartctl")
    fake.write_bytes(b"placeholder")
    fake.chmod(0o700)
    return str(fake.resolve())


def scan(rows):
    return discovery(
        json.dumps(
            {
                "json_format_version": [1, 0],
                "smartctl": {"exit_status": 0},
                "devices": rows,
            }
        ).encode(),
        0,
    )


def test_closed_commands(provider, smart_data):
    devices = scan(smart_data("scan")["devices"] + [smart_data("sat")["device"]])
    assert scan_command(provider) == (provider, ["-j", "--scan"])
    base = ["-j", "-q", "noserial", "-i", "-H", "-A", "-d"]
    for index, kind in ((0, "ata"), (2, "sat")):
        assert query_command(provider, devices, index) == (
            provider,
            [*base, kind, "-n", "standby", "/dev/sda"],
        )
    assert query_command(provider, devices, 1) == (
        provider,
        [*base, "nvme", "/dev/nvme0"],
    )
    with pytest.raises(FrozenInstanceError):
        devices.devices[0].kind = "other"


def test_no_search_or_alternate_binary(provider, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))
    wrong = tmp_path / "other.exe"
    wrong.write_bytes(b"")
    wrong.chmod(0o700)
    for path in (
        "",
        "smartctl",
        "smartctl.exe",
        "./smartctl",
        str(wrong),
        provider + " extra",
        str(tmp_path),
        provider + "\x00",
        r"\\server\share\smartctl.exe",
        str(tmp_path / "missing" / "smartctl.exe"),
    ):
        with pytest.raises(ValueError):
            executable(path)


@pytest.mark.parametrize(
    "name",
    [
        "/dev/sda1",
        "/dev/sda\n",
        "/dev/sda -x",
        "/dev/../sda",
        "/dev/mapper/root",
        "C:",
        "C:\\",
        "/dev/sda;echo",
        "--help",
        "/dev/nvme0n1p1",
        "/dev/nvme0n1",
        "/dev/md0",
        "/dev/loop0",
        "/dev/disk/by-id/demo",
        "/dev/sdα",
        "-",
    ],
)
def test_reject_arbitrary_addresses(name, provider):
    kind, protocol = ("nvme", "NVMe") if "nvme" in name else ("ata", "ATA")
    found = scan([{"name": name, "type": kind, "protocol": protocol}])
    assert found.operation == Operation.PARTIAL and not found.devices
    with pytest.raises(ValueError):
        query_command(
            provider, Discovery(Operation.COMPLETE, (Device(name, kind, protocol),)), 0
        )


@pytest.mark.parametrize(
    "kind", ["ata -x", "sat,12", "auto", "raid", "megaraid,0", "nvme", "-j"]
)
def test_reject_unrecognized_or_wrong_protocol(kind, provider):
    device = Device("/dev/sda", kind, "ATA")
    assert not scan([{"type": kind, "name": device.name, "protocol": "ATA"}]).devices
    with pytest.raises(ValueError):
        query_command(provider, Discovery(Operation.COMPLETE, (device,)), 0)


def test_duplicate_scsi_and_index_validation(provider, smart_data):
    row = smart_data()["device"]
    found = scan([row, row, {"name": "/dev/sdb", "type": "scsi", "protocol": "SCSI"}])
    assert len(found.devices) == 2 and not found.devices[1].supported
    for bad in (-1, False, "/dev/sda", 0.0, 1, 2):
        with pytest.raises(ValueError):
            query_command(provider, found, bad)


def test_discovery_limit():
    results = scan(
        [
            {"name": f"/dev/nvme{i}", "type": "nvme", "protocol": "NVMe"}
            for i in range(MAX_DEVICES + 5)
        ]
    )
    assert (
        len(results.devices) == MAX_DEVICES and results.operation == Operation.PARTIAL
    )
    assert scan([]).devices == ()
