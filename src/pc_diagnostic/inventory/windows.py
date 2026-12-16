"""Read only approved local WMI properties through COM, with no shell."""

import re
from dataclasses import fields

from .models import GROUPS, MAX_ITEMS, Battery, Section, Status, measured
from .normalize import normalize

# Ordered like the corresponding immutable records. No caller-supplied WQL.
_QUERIES = {
    "processors": (
        "Win32_Processor",
        (
            "Name",
            "Manufacturer",
            "NumberOfCores",
            "NumberOfLogicalProcessors",
            "SocketDesignation",
            "MaxClockSpeed",
            "L2CacheSize",
            "L3CacheSize",
        ),
    ),
    "boards": ("Win32_BaseBoard", ("Manufacturer", "Product", "Version")),
    "bios": ("Win32_BIOS", ("Manufacturer", "SMBIOSBIOSVersion", "ReleaseDate")),
    "memory": (
        "Win32_PhysicalMemory",
        (
            "Capacity",
            "Manufacturer",
            "PartNumber",
            "SMBIOSMemoryType",
            "ConfiguredClockSpeed",
            "DeviceLocator",
        ),
    ),
    "graphics": (
        "Win32_VideoController",
        ("Name", "AdapterCompatibility", "DriverVersion"),
    ),
}


def _value(field: str, raw: object):
    # COM automation returns CIM_UINT64 as a decimal string.
    if field == "capacity_bytes" and isinstance(raw, str):
        raw = int(raw) if re.fullmatch(r"[0-9]{1,20}", raw) else None
    if field == "release_date" and isinstance(raw, str):
        # Retain the firmware calendar date, without timezone conversion.
        if not re.fullmatch(
            r"[0-9]{8}(?:[01][0-9]|2[0-3]|\*\*)(?:[0-5][0-9]|\*\*){2}"
            r"\.(?:[0-9]{6}|\*{6})[+-](?:[0-9]{3}|\*{3})",
            raw,
        ):
            return None
        raw = raw[:8]
    return normalize(field, raw)


def _query(service, group, errors) -> Section:
    model = GROUPS[group]
    table, columns = _QUERIES[group]
    query = f"SELECT {', '.join(columns)} FROM {table}"
    items = []
    incomplete = False
    try:
        for row in service.ExecQuery(query, "WQL", 0x30):
            if len(items) >= MAX_ITEMS:
                incomplete = True
                break
            values = {}
            for field, column in zip(fields(model), columns, strict=True):
                try:
                    raw = row.Properties_.Item(column).Value
                except errors:
                    raw = None
                values[field.name] = _value(field.name, raw)
            items.append(model(**values))
    except errors:
        incomplete = True
    return measured(tuple(items), incomplete=incomplete)


def _collect(dispatch, errors):
    locator = dispatch("WbemScripting.SWbemLocator")
    service = locator.ConnectServer(".", r"root\CIMV2")
    return {name: _query(service, name, errors) for name in _QUERIES}


def _bindings():
    import pythoncom
    from win32com.client.dynamic import Dispatch

    return pythoncom, Dispatch


def collect_windows() -> dict[str, Section]:
    try:
        com, dispatch = _bindings()
    except ImportError:
        return {name: Section(Status.MISSING) for name in _QUERIES}
    except OSError:
        return {name: Section(Status.FAILED) for name in _QUERIES}
    errors = (com.com_error, OSError, AttributeError, OverflowError, UnicodeError)
    try:
        com.CoInitializeEx(com.COINIT_APARTMENTTHREADED)
        try:
            return _collect(dispatch, errors)
        finally:
            com.CoUninitialize()
    except errors:
        return {name: Section(Status.FAILED) for name in _QUERIES}


def battery_status() -> Section:
    """Keep AC / battery unknown distinct from offline / absent on Windows."""
    import ctypes
    from ctypes import wintypes

    class PowerStatus(ctypes.Structure):
        _fields_ = [
            ("ac", ctypes.c_ubyte),
            ("flags", ctypes.c_ubyte),
            ("percent", ctypes.c_ubyte),
            ("saver", ctypes.c_ubyte),
            ("seconds", wintypes.DWORD),
            ("full", wintypes.DWORD),
        ]

    status = PowerStatus()
    read = ctypes.WinDLL("kernel32", use_last_error=True).GetSystemPowerStatus
    read.argtypes = [ctypes.POINTER(PowerStatus)]
    read.restype = wintypes.BOOL
    if not read(ctypes.byref(status)):
        return Section(Status.FAILED)
    return _battery(status)


def _battery(status) -> Section[Battery]:
    # BatteryFlag 255 is a sentinel, not a combination of all flags.
    flags = None if status.flags == 255 else status.flags
    if flags is not None and flags & 0x80:
        return Section(Status.ABSENT)
    plugged = {0: False, 1: True}.get(status.ac)
    percent = normalize("percent", status.percent)
    charging = flags is not None and flags & 0x08
    seconds = None if plugged or charging else normalize("seconds", status.seconds)
    if flags is None and percent is None and plugged is None and seconds is None:
        return Section(Status.UNAVAILABLE)
    return measured((Battery(percent, plugged, seconds),), incomplete=flags is None)
