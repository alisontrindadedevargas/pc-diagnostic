import sys
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pc_diagnostic.cli import main as cli
from pc_diagnostic.cli.inventory import format_inventory
from pc_diagnostic.inventory import portable, windows
from pc_diagnostic.inventory.models import (
    MAX_ITEMS,
    Battery,
    Section,
    Status,
    measured,
)
from pc_diagnostic.inventory.normalize import normalize, text
from pc_diagnostic.inventory.presentation import DDR
from pc_diagnostic.inventory.protocol import decode, encode
from pc_diagnostic.services import inventory

EXPECTED = {
    "Win32_Processor": "Name Manufacturer NumberOfCores NumberOfLogicalProcessors "
    "SocketDesignation MaxClockSpeed L2CacheSize L3CacheSize",
    "Win32_BaseBoard": "Manufacturer Product Version",
    "Win32_BIOS": "Manufacturer SMBIOSBIOSVersion ReleaseDate",
    "Win32_PhysicalMemory": "Capacity Manufacturer PartNumber SMBIOSMemoryType "
    "ConfiguredClockSpeed DeviceLocator",
    "Win32_VideoController": "Name AdapterCompatibility DriverVersion",
}


class QueryError(Exception):
    pass


def row(**properties):
    def item(name):
        value = properties.get(name)
        if isinstance(value, Exception):
            raise value
        return SimpleNamespace(Value=value)

    return SimpleNamespace(Properties_=SimpleNamespace(Item=item))


@pytest.fixture
def wmi(monkeypatch):
    data = {
        "Win32_Processor": [
            row(Name=f"Sample CPU {i}", NumberOfCores=4, MaxClockSpeed=3200)
            for i in (1, 2)
        ],
        "Win32_BaseBoard": [row(Manufacturer="Board", Product="Test", Version="1")],
        "Win32_BIOS": [
            row(
                Manufacturer="Sample",
                SMBIOSBIOSVersion="V1",
                ReleaseDate="20240229000000.000000+000",
            )
        ],
        "Win32_PhysicalMemory": [
            row(
                Capacity=str(2**33),
                SMBIOSMemoryType=26,
                Manufacturer="OEM",
                ConfiguredClockSpeed=3200,
                DeviceLocator=f"DIMM_A{i}",
            )
            for i in (1, 2)
        ],
        "Win32_VideoController": [
            row(Name=f"Graphics {i}", DriverVersion="1.2", AdapterCompatibility="Test")
            for i in (1, 2)
        ],
    }
    calls = []

    def query(sql, language, flags):
        table = sql.split()[-1]
        assert sql == f"SELECT {', '.join(EXPECTED[table].split())} FROM {table}"
        assert (language, flags) == ("WQL", 0x30)
        calls.append(table)
        records = data[table]
        if isinstance(records, Exception):
            raise records
        return records

    locator = Mock()
    locator.ConnectServer.return_value.ExecQuery.side_effect = query
    dispatch = Mock(return_value=locator)
    com = Mock(com_error=QueryError, COINIT_APARTMENTTHREADED=2)
    monkeypatch.setattr(windows, "_bindings", lambda: (com, dispatch))
    return data, calls, com, dispatch, locator


def test_local_allowlist_and_multiple_devices(wmi):
    _, calls, com, dispatch, locator = wmi
    result = windows.collect_windows()
    dispatch.assert_called_once_with("WbemScripting.SWbemLocator")
    locator.ConnectServer.assert_called_once_with(".", r"root\CIMV2")
    com.CoInitializeEx.assert_called_once_with(2)
    com.CoUninitialize.assert_called_once_with()
    assert calls == list(EXPECTED)
    assert result["bios"].items[0].release_date == "2024-02-29"
    assert result["processors"].items[1].name == "Sample CPU 2"
    assert result["graphics"].items[1].name == "Graphics 2"
    memory = result["memory"].items
    assert len(memory) == 2 and memory[0].capacity_bytes == 2**33
    assert memory[1].slot == "DIMM_A2" and memory[1].manufacturer is None
    assert result["memory"].status == Status.PARTIAL


def test_com_failure_does_not_discard_other_fields(wmi):
    data, *_ = wmi
    data["Win32_BaseBoard"] = QueryError("private")
    data["Win32_Processor"] = [row(Name="Example", NumberOfCores=QueryError("private"))]
    data["Win32_PhysicalMemory"] = []
    result = windows.collect_windows()
    assert result["boards"].status == Status.FAILED
    assert result["memory"].status == Status.UNAVAILABLE
    assert result["processors"].items[0].name == "Example"
    assert result["graphics"].status == Status.OK
    assert "private" not in repr(result)


def test_interrupted_iterator_keeps_first_record(wmi):
    def stream():
        yield row(Name="GPU", DriverVersion="1", AdapterCompatibility="Test")
        raise QueryError()

    wmi[0]["Win32_VideoController"] = stream()
    group = windows.collect_windows()["graphics"]
    assert group.status == Status.PARTIAL and group.items[0].name == "GPU"


def test_enumeration_limit(wmi):
    wmi[0]["Win32_VideoController"] *= MAX_ITEMS
    group = windows.collect_windows()["graphics"]
    assert len(group.items) == MAX_ITEMS and group.status == Status.PARTIAL


def test_com_cleanup(wmi):
    wmi[4].ConnectServer.side_effect = QueryError("private")
    assert {s.status for s in windows.collect_windows().values()} == {Status.FAILED}
    wmi[2].CoUninitialize.assert_called_once_with()


def test_missing_optional_package(monkeypatch):
    monkeypatch.setitem(sys.modules, "pythoncom", None)
    monkeypatch.setattr(inventory, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(portable.cpu, "cpu_identity", lambda issues: ("CPU", 4, 8))
    monkeypatch.setattr(windows, "battery_status", lambda: Section(Status.ABSENT))
    result = inventory.run_inventory()
    assert result.boards.status == Status.MISSING
    assert result.processors.items[0].logical == 8
    assert result.battery.status == Status.ABSENT
    output = format_inventory(result)
    assert "extra inventory" in output and "Resumo do sistema" in output


def test_non_windows_without_wmi(monkeypatch):
    monkeypatch.setattr(inventory, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(windows, "_bindings", Mock(side_effect=AssertionError()))
    monkeypatch.setattr(portable.cpu, "cpu_identity", lambda issues: ("Example", 4, 8))
    monkeypatch.setattr(portable.psutil, "sensors_battery", lambda: None, raising=False)
    result = inventory.run_inventory()
    assert result.partial and result.processors.items[0].name == "Example"
    assert result.boards.status == Status.UNSUPPORTED
    assert result.battery.status == Status.UNAVAILABLE


@pytest.mark.parametrize(
    "unsafe",
    [
        None,
        True,
        34,
        "unknown",
        "To Be Filled By O.E.M.",
        "Default String",
        "000000",
        "C:\\private",
        "/home/test",
        "bad\nname",
        "name@example.org",
        "00:11:22:33:44:55",
        "ABCDE-FGHIJ-KLMNO-PQRST-UVWXY",
        "11223344-1234-5678-9101-aabbccddeeff",
        "a" * 129,
        "serial 1234",
    ],
)
def test_privacy_and_placeholders(unsafe):
    assert text(unsafe) is None


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("cores", True),
        ("cores", 0),
        ("configured_mhz", 65535),
        ("max_mhz", -1),
        ("capacity_bytes", "1e9"),
        ("capacity_bytes", 2**64),
        ("percent", float("nan")),
        ("seconds", -1),
        ("slot", "private label"),
        ("release_date", "20230229000000.000000+000"),
        ("release_date", "invalid"),
        ("smbios_type", 2),
    ],
)
def test_invalid_values(name, value):
    assert windows._value(name, value) is None


def test_ddr_and_zero():
    assert [DDR[n] for n in (18, 19, 24, 26, 34, 35)] == [
        "DDR",
        "DDR2",
        "DDR3",
        "DDR4",
        "DDR5",
        "LPDDR5",
    ]
    assert normalize("percent", 0) == 0
    assert normalize("seconds", 0) == 0
    assert text("CPU Example @ 2.50GHz") == "CPU Example 2.50GHz"


def test_windows_battery_states():
    raw = SimpleNamespace(ac=255, flags=128, percent=255, seconds=0xFFFFFFFF)
    assert windows._battery(raw).status == Status.ABSENT
    raw.flags = 255
    assert windows._battery(raw).status == Status.UNAVAILABLE
    raw.flags = 0
    assert windows._battery(raw).items == (Battery(None, None, None),)
    raw.ac, raw.percent, raw.seconds = 0, 0, 0
    assert windows._battery(raw).items == (Battery(0, False, 0),)


@pytest.mark.parametrize(
    ("ac", "percent", "seconds", "expected"),
    [
        (255, 42, 0xFFFFFFFF, Battery(42, None, None)),
        (255, 255, 1800, Battery(None, None, 1800)),
        (0, 255, 0xFFFFFFFF, Battery(None, False, None)),
        (1, 255, 0xFFFFFFFF, Battery(None, True, None)),
        (255, 0, 0xFFFFFFFF, Battery(0, None, None)),
        (255, 255, 0, Battery(None, None, 0)),
        (0, 75, 3600, Battery(75, False, 3600)),
        (1, 75, 3600, Battery(75, True, None)),
    ],
)
def test_unknown_battery_flag(ac, percent, seconds, expected, inventory_report):
    raw = SimpleNamespace(flags=255, ac=ac, percent=percent, seconds=seconds)
    section = windows._battery(raw)
    assert section == Section(Status.PARTIAL, (expected,))
    report = replace(inventory_report, battery=section)
    assert report.partial and decode(encode(report)) == report


@pytest.mark.parametrize("flags", [128, 128 | 8])
def test_battery_absence_bit(flags):
    raw = SimpleNamespace(flags=flags, ac=1, percent=80, seconds=1200)
    assert windows._battery(raw) == Section(Status.ABSENT)


def test_battery_sentinels_and_external_power():
    raw = SimpleNamespace(flags=255, ac=255, percent=255, seconds=0xFFFFFFFF)
    assert windows._battery(raw) == Section(Status.UNAVAILABLE)
    raw.flags, raw.ac, raw.percent = 0, 1, 0
    expected = Section(Status.OK, (Battery(0, True, None),))
    assert windows._battery(raw) == expected
    raw.seconds = 900
    assert windows._battery(raw) == expected
    raw.ac, raw.flags = 255, 8
    assert windows._battery(raw).items == (Battery(0, None, None),)


def test_windows_battery_api(monkeypatch):
    import ctypes

    def fill(pointer):
        status = pointer._obj
        status.ac, status.flags, status.percent = 0, 128, 255
        return 1

    read = Mock(side_effect=fill)
    library = SimpleNamespace(GetSystemPowerStatus=read)
    monkeypatch.setattr(ctypes, "WinDLL", Mock(return_value=library), raising=False)
    assert windows.battery_status().status == Status.ABSENT
    read.side_effect = None
    read.return_value = 0
    assert windows.battery_status().status == Status.FAILED


def test_battery_failure_preserves_wmi(monkeypatch, wmi):
    monkeypatch.setattr(inventory, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(windows, "battery_status", Mock(side_effect=OSError("private")))
    report = inventory.run_inventory()
    assert report.battery.status == Status.FAILED
    assert report.boards.status == Status.OK
    assert "private" not in repr(report)


def test_portable_battery_unsupported_and_failed(monkeypatch):
    monkeypatch.delattr(portable.psutil, "sensors_battery", raising=False)
    assert portable.battery_status().status == Status.UNSUPPORTED
    monkeypatch.setattr(
        portable.psutil, "sensors_battery", Mock(side_effect=OSError()), raising=False
    )
    assert portable.battery_status().status == Status.FAILED


def test_portable_unknown_time(monkeypatch):
    state = SimpleNamespace(percent=0, power_plugged=False, secsleft=-1)
    monkeypatch.setattr(
        portable.psutil, "sensors_battery", lambda: state, raising=False
    )
    assert portable.battery_status().items == (Battery(0, False, None),)
    state.power_plugged = True
    assert portable.battery_status().status == Status.OK


def test_immutable_report(inventory_report):
    assert not inventory_report.partial
    with pytest.raises(FrozenInstanceError):
        inventory_report.memory.items[0].slot = "DIMM_2"
    with pytest.raises(FrozenInstanceError):
        inventory_report.boards = None


def test_cli(monkeypatch, capsys, inventory_report):
    monkeypatch.setattr(cli, "run_diagnostic", Mock(side_effect=AssertionError()))
    monkeypatch.setattr(inventory, "run_inventory", lambda: inventory_report)
    assert cli.main(["--inventory"]) == 0
    output = capsys.readouterr().out
    for term in ("Inventário completo", "DDR5", "5200", "18/10/2025", "03:29:00"):
        assert term in output
    assert "VRAM" not in output and "UEFI" not in output
    with pytest.raises(SystemExit) as exc:
        cli.main(["--skip-storage", "--inventory"])
    assert exc.value.code == 2


def test_memory_presentation_per_module(inventory_report):
    module = inventory_report.memory.items[0]
    modules = (module, replace(module, configured_mhz=3200, smbios_type=26))
    report = replace(inventory_report, memory=measured(modules))
    lines = format_inventory(report).splitlines()
    for speed, kind in ((5200, "DDR5"), (3200, "DDR4")):
        index = next(i for i, line in enumerate(lines) if line.endswith(str(speed)))
        assert kind in lines[index - 1]
        assert "Velocidade informada pelo WMI" in lines[index]
        assert "ConfiguredClockSpeed" in lines[index + 1]
        assert "não confirma o clock físico" in lines[index + 1]
        assert "MT/s" in lines[index + 1]
    assert decode(encode(report)) == report


def test_memory_speed_unavailable(inventory_report):
    module = replace(inventory_report.memory.items[0], configured_mhz=None)
    output = format_inventory(replace(inventory_report, memory=measured((module,))))
    line = next(line for line in output.splitlines() if "Velocidade informada" in line)
    assert line.endswith("Indisponível")
    assert "ConfiguredClockSpeed" not in output


def test_partial_format(inventory_report):
    report = replace(inventory_report, battery=measured((Battery(0, False, None),)))
    result = format_inventory(report)
    assert "Inventário parcial" in result and "Desconhecida" in result
    assert "0%" in result and "Placa Aurora" in result
