"""Strict inventory envelope independent of the diagnostic protocol."""

import json
from dataclasses import asdict, fields
from datetime import datetime, timedelta

from .models import (
    GROUPS,
    MAX_ITEMS,
    Battery,
    InventoryReport,
    Processor,
    Section,
    Status,
    measured,
)
from .normalize import normalize

VERSION = 1
MAX_BYTES = 256 * 1024


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("Invalid inventory response")


def _unique(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    _require(len(pairs) == len(result))
    return result


def _item(model, data):
    _require(isinstance(data, dict) and data.keys() == {f.name for f in fields(model)})
    for field, value in data.items():
        if value is not None:
            canonical = normalize(field, value)
            _require(canonical is not None and canonical == value)
    item = model(**data)
    if model is Battery:
        _require(not item.plugged or item.seconds is None)
    return item


def _section(model, data: dict) -> Section:
    _require(isinstance(data, dict) and data.keys() == {"status", "items"})
    _require(isinstance(data["status"], str))
    status = Status(data["status"])
    rows = data["items"]
    _require(isinstance(rows, list) and len(rows) <= MAX_ITEMS)
    items = tuple(_item(model, row) for row in rows)
    if model is Battery:
        _require(len(items) <= 1 and status != Status.MISSING)
    else:
        _require(status != Status.ABSENT)
    if status in (Status.OK, Status.PARTIAL):
        _require(bool(items))
        if status == Status.OK:
            _require(measured(items).status == Status.OK)
    elif items:
        # Only a portable aggregate can accompany a failed WMI section.
        _require(model is Processor and len(items) == 1)
        cpu = items[0]
        _require(
            not any((cpu.manufacturer, cpu.socket, cpu.max_mhz, cpu.l2_kb, cpu.l3_kb))
        )
    return Section(status, items)


def decode(payload: bytes) -> InventoryReport:
    _require(len(payload) <= MAX_BYTES)
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError:
        raise ValueError("Excessive JSON nesting") from None
    _require(isinstance(data, dict) and data.keys() == {"kind", "version", "report"})
    _require(data["kind"] == "inventory")
    _require(type(data["version"]) is int and data["version"] == VERSION)
    report = data["report"]
    _require(isinstance(report, dict) and report.keys() == {*GROUPS, "collected_at"})
    _require(isinstance(report["collected_at"], str))
    timestamp = datetime.fromisoformat(report["collected_at"])
    _require(timestamp.utcoffset() == timedelta(0))
    sections = {key: _section(model, report[key]) for key, model in GROUPS.items()}
    return InventoryReport(timestamp, **sections)


def encode(report: InventoryReport) -> bytes:
    data = asdict(report)
    data["collected_at"] = report.collected_at.isoformat()
    payload = json.dumps(
        {"kind": "inventory", "version": VERSION, "report": data},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")
    decode(payload)
    return payload
