"""Bounded, versioned JSON used only between the local worker and its parent."""

import json
import re
from dataclasses import asdict, fields
from datetime import datetime, timedelta

from pc_diagnostic.models import (
    CpuInfo,
    DiagnosticIssue,
    DiagnosticReport,
    IssueKind,
    MemoryInfo,
    StorageVolume,
    SystemInfo,
)

VERSION = 1
MAX_BYTES = 256 * 1024
MAX_VOLUMES = 128
MAX_ISSUES = 512


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("Invalid diagnostic response")


def _unique(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _record(data: dict, model: type) -> None:
    _require(isinstance(data, dict) and data.keys() == {f.name for f in fields(model)})


def _safe(value: object) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 256
        and value.isprintable()
        and "/" not in value
        and "\\" not in value
    )


def _count(value: int) -> None:
    _require(type(value) is int and 0 <= value < 2**64)


def _percent(value: float) -> None:
    _require(type(value) in (int, float) and 0 <= value <= 100)


def _volume(data: dict, index: int) -> StorageVolume:
    _record(data, StorageVolume)
    _require(data["volume_id"] == f"volume_{index}")
    _require(_safe(data["filesystem"]))
    label = data["display_label"]
    _require(label is None or isinstance(label, str))
    volume = StorageVolume(**data)
    for amount in (volume.total_bytes, volume.used_bytes, volume.available_bytes):
        if amount is not None:
            _count(amount)
            _require(volume.total_bytes is None or amount <= volume.total_bytes)
    if volume.usage_percent is not None:
        _percent(volume.usage_percent)
    return volume


def _issue(data: dict) -> DiagnosticIssue:
    _record(data, DiagnosticIssue)
    field = data["field"]
    _require(_safe(field) and bool(re.fullmatch(r"[a-z0-9_.]+", field)))
    _require(isinstance(data["kind"], str))
    return DiagnosticIssue(field, IssueKind(data["kind"]))


def _report(data: dict) -> DiagnosticReport:
    _record(data, DiagnosticReport)
    _require(isinstance(data["collected_at"], str))
    timestamp = datetime.fromisoformat(data["collected_at"])
    _require(timestamp.utcoffset() == timedelta(0))

    system = data["system"]
    if system is not None:
        _record(system, SystemInfo)
        system = SystemInfo(**system)
        for text in (system.name, system.version, system.architecture):
            _require(text is None or _safe(text))
        if system.uptime_seconds is not None:
            _count(system.uptime_seconds)

    cpu = data["cpu"]
    if cpu is not None:
        _record(cpu, CpuInfo)
        cpu = CpuInfo(**cpu)
        _require(cpu.model is None or _safe(cpu.model))
        for count in (cpu.physical_cores, cpu.logical_processors):
            if count is not None:
                _count(count)
                _require(count > 0)
        if cpu.frequency_mhz is not None:
            freq = cpu.frequency_mhz
            _require(type(freq) in (int, float) and 0 < freq < 2**64)
        if cpu.usage_percent is not None:
            _percent(cpu.usage_percent)

    memory = data["memory"]
    if memory is not None:
        _record(memory, MemoryInfo)
        memory = MemoryInfo(**memory)
        _count(memory.total_bytes)
        _count(memory.available_bytes)
        _require(memory.available_bytes <= memory.total_bytes)
        _percent(memory.usage_percent)

    skipped = data["storage_skipped"]
    storage = data["storage"]
    _require(type(skipped) is bool and (not skipped or storage is None))
    if storage is not None:
        _require(isinstance(storage, list) and len(storage) <= MAX_VOLUMES)
        storage = tuple(_volume(item, i) for i, item in enumerate(storage, 1))
    issues = data["issues"]
    _require(isinstance(issues, list) and len(issues) <= MAX_ISSUES)
    return DiagnosticReport(
        timestamp, system, cpu, memory, storage, tuple(map(_issue, issues)), skipped
    )


def decode(payload: bytes) -> DiagnosticReport:
    _require(len(payload) <= MAX_BYTES)
    try:
        message = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError:
        raise ValueError("Excessive JSON nesting") from None
    _require(isinstance(message, dict) and message.keys() == {"version", "report"})
    _require(type(message["version"]) is int and message["version"] == VERSION)
    return _report(message["report"])


def encode(report: DiagnosticReport) -> bytes:
    data = asdict(report)
    data["collected_at"] = report.collected_at.isoformat()
    # A driver can supply unexpected text. Keep the other measurements.
    if report.cpu and not _safe(report.cpu.model):
        data["cpu"]["model"] = None
    payload = json.dumps({"version": VERSION, "report": data}, allow_nan=False).encode(
        "utf-8"
    )
    decode(payload)  # Validate before writing anything to the pipe.
    return payload
