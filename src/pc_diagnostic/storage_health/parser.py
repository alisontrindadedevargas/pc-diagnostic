"""Bounded smartctl JSON 1.0 decoding. Never return provider messages."""

import json
import math
import re

from .assessment import SECTORS, assess, operation
from .commands import MAX_DEVICES, physical
from .models import (
    Attribute,
    Device,
    Discovery,
    Health,
    Nvme,
    Operation,
    Reading,
    Result,
)

MAX_BYTES = 256 * 1024
MAX_ATTRIBUTES = 64
MAX_COUNTER = 2**128 - 1

_NAMES = {
    **SECTORS,
    1: "Raw_Read_Error_Rate",
    3: "Spin_Up_Time",
    4: "Start_Stop_Count",
    7: "Seek_Error_Rate",
    9: "Power_On_Hours",
    10: "Spin_Retry_Count",
    12: "Power_Cycle_Count",
    177: "Wear_Leveling_Count",
    179: "Used_Rsvd_Blk_Cnt_Tot",
    181: "Program_Fail_Cnt_Total",
    182: "Erase_Fail_Count_Total",
    183: "Runtime_Bad_Block",
    184: "End-to-End_Error",
    187: "Reported_Uncorrect",
    188: "Command_Timeout",
    190: "Airflow_Temperature_Cel",
    192: "Power-Off_Retract_Count",
    193: "Load_Cycle_Count",
    194: "Temperature_Celsius",
    196: "Reallocated_Event_Count",
    199: "UDMA_CRC_Error_Count",
    241: "Total_LBAs_Written",
    242: "Total_LBAs_Read",
}
_PRIVATE = re.compile(
    r"serial|wwn|eui|nguid|uuid|hostname|desktop-|laptop-|(?:^|[ _-])sn\b|"
    r"[0-9a-f]{12,}|[0-9a-f]{8}-[0-9a-f]{4}-|(?:[0-9a-f]{2}[-.]){5}",
    re.I,
)


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _bounded(root):
    stack = [(root, 0)]
    nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        if nodes > 8192 or depth > 12:
            raise ValueError
        if isinstance(value, dict):
            if len(value) > 256 or any(len(key) > 128 for key in value):
                raise ValueError
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            if len(value) > 256:
                raise ValueError
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, str):
            if len(value) > 1024:
                raise ValueError
        elif type(value) is float and not math.isfinite(value):
            raise ValueError
        elif type(value) is int and abs(value) > MAX_COUNTER:
            raise ValueError


def _object(value):
    if not isinstance(value, dict):
        raise ValueError
    return value


def _rows(value):
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise ValueError
    return value


def _integer(value, maximum=MAX_COUNTER, minimum=0):
    if type(value) is int and minimum <= value <= maximum:
        return value
    return None


def _document(data: bytes, code: int):
    if (
        not isinstance(data, bytes)
        or not data
        or len(data) > MAX_BYTES
        or _integer(code, 255) is None
    ):
        raise ValueError
    doc = _object(json.loads(data.decode("utf-8"), object_pairs_hook=_unique))
    _bounded(doc)
    version = doc.get("json_format_version")
    if version != [1, 0] or not all(type(v) is int for v in version):
        raise ValueError
    meta = _object(doc.get("smartctl"))
    if _integer(meta.get("exit_status"), 255) != code:
        raise ValueError
    denied = False
    reported_error = False
    for msg in _rows(meta.get("messages", [])):
        text = msg.get("string")
        if not isinstance(text, str):
            raise ValueError
        reported_error |= msg.get("severity") == "error"
        if re.search(
            r"permission denied|access (?:is )?denied|operation not permitted"
            r"|administrator privileges|requires admin",
            text,
            re.I,
        ):
            denied = True
    return doc, denied, reported_error


def _device(obj):
    name, kind, protocol = (obj.get(k) for k in ("name", "type", "protocol"))
    if not all(isinstance(v, str) and 0 < len(v) <= 64 for v in (name, kind, protocol)):
        raise ValueError
    device = Device(name, kind, protocol)
    if not physical(device):
        raise ValueError
    if not device.supported:
        if (kind, protocol) != ("scsi", "SCSI"):
            raise ValueError
    return device


def discovery(data: bytes, code: int) -> Discovery:
    try:
        doc, denied, reported_error = _document(data, code)
        if "device" in doc:
            raise ValueError
        devices = []
        partial = bool(code) or reported_error
        for row in _rows(doc.get("devices", [])):
            try:
                device = _device(row)
            except ValueError:
                partial = True
                continue
            if device in devices:
                continue
            if len(devices) >= MAX_DEVICES:
                partial = True
                break
            devices.append(device)
        state = operation(code, denied)
        if state not in (Operation.COMPLETE, Operation.PARTIAL):
            return Discovery(state)
        if partial and state == Operation.COMPLETE:
            state = Operation.PARTIAL
        return Discovery(state, tuple(devices))
    except (ValueError, RecursionError):
        return Discovery(Operation.INVALID)


def _text(doc, key, limit):
    value = doc.get(key)
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        return None
    if value.strip().casefold() in ("unknown", "none", "unavailable", "not available"):
        return None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]*", value) or _PRIVATE.search(
        value
    ):
        return None
    for private in ("serial_number", "wwn", "eui64", "nguid", "hostname"):
        token = doc.get(private)
        if isinstance(token, str) and token and token.casefold() in value.casefold():
            return None
    return value.rstrip()


def _attributes(doc):
    table = _object(doc.get("ata_smart_attributes", {}))
    rows = _rows(table.get("table", []))
    if len(rows) > MAX_ATTRIBUTES:
        raise ValueError
    attributes = []
    ids = set()
    for row in rows:
        identifier = _integer(row.get("id"), 255, 1)
        if identifier is None or identifier in ids:
            raise ValueError
        ids.add(identifier)
        name = _NAMES.get(identifier)
        failed = row.get("when_failed")
        attributes.append(
            Attribute(
                identifier,
                name if name == row.get("name") else None,
                _integer(row.get("value"), 255),
                _integer(row.get("worst"), 255),
                _integer(row.get("thresh"), 255),
                _integer(_object(row.get("raw", {})).get("value"), 2**64 - 1),
                failed if failed in ("", "now", "past") else None,
            )
        )
    return tuple(attributes)


def _parse(doc, code, denied, device, reported_error):
    support = _object(doc.get("smart_support", {}))
    unsupported = any(support.get(k) is False for k in ("available", "enabled"))
    state = operation(code, denied, unsupported)
    if "devices" in doc:
        raise ValueError
    if "device" not in doc:
        if state == Operation.COMPLETE:
            raise ValueError
        mask = 8 if device.protocol == "NVMe" else 24
        health = Health.CRITICAL if code & mask else Health.UNKNOWN
        return Result(state, health)
    if _device(_object(doc["device"])) != device or not device.supported:
        raise ValueError

    status = _object(doc.get("smart_status", {}))
    passed = status.get("passed")
    if type(passed) is not bool:
        passed = None
    general = [
        _integer(_object(doc.get("temperature", {})).get("current"), 1000, -273),
        _integer(_object(doc.get("power_on_time", {})).get("hours")),
        _integer(doc.get("power_cycle_count")),
    ]
    capacity = _integer(
        _object(doc.get("user_capacity", {})).get("bytes"), MAX_COUNTER, 1
    )
    attrs = ()
    nvme = None
    warning = 0
    incomplete = reported_error or any(
        type(support[k]) is not bool for k in ("available", "enabled") if k in support
    )
    if device.protocol == "NVMe":
        incomplete |= "ata_smart_attributes" in doc
        log = _object(doc.get("nvme_smart_health_information_log", {}))
        critical = _integer(log.get("critical_warning"), 255)
        other = _integer(_object(status.get("nvme", {})).get("value"), 255)
        warning = (critical or 0) | (other or 0)
        nvme = Nvme(
            warning if critical is not None or other is not None else None,
            _integer(log.get("available_spare"), 100),
            _integer(log.get("available_spare_threshold"), 100),
            _integer(log.get("percentage_used"), 255),
            _integer(log.get("media_errors")),
            _integer(log.get("unsafe_shutdowns")),
        )
        incomplete |= (
            critical is None
            or ("nvme" in status and other != critical)
            or None
            in (
                nvme.spare,
                nvme.threshold,
                nvme.used,
                nvme.media_errors,
                nvme.unsafe_shutdowns,
            )
        )
        if capacity is None:
            incomplete |= "user_capacity" in doc
            capacity = _integer(doc.get("nvme_total_capacity"), MAX_COUNTER, 1)
        for index, field in enumerate(
            ("temperature", "power_on_hours", "power_cycles")
        ):
            value = (
                _integer(log.get(field), 1000, -273)
                if index == 0
                else _integer(log.get(field))
            )
            if value is not None:
                incomplete |= general[index] not in (None, value)
                general[index] = value
            elif field in log:
                incomplete = True
    else:
        incomplete |= "nvme_smart_health_information_log" in doc or "nvme" in status
        attrs = _attributes(doc)
        incomplete |= not attrs or any(
            None in (a.name, a.value, a.worst, a.threshold, a.raw, a.failure)
            for a in attrs
        )
    model = _text(doc, "model_name", 64)
    firmware = _text(doc, "firmware_version", 24)
    if (
        state in (Operation.UNAVAILABLE, Operation.DENIED, Operation.UNSUPPORTED)
        and not (code & 0xF8)
        and not attrs
        and not warning
        and all(v is None for v in (model, firmware, capacity, passed, *general))
        and "nvme_smart_health_information_log" not in doc
    ):
        return Result(state)
    incomplete |= None in (model, passed, capacity, *general) or (
        "firmware_version" in doc and firmware is None
    )
    reading = Reading(device, model, firmware, capacity, passed, *general, attrs, nvme)
    return assess(reading, code, state, incomplete=incomplete, warning=warning)


def result(data: bytes, code: int, device: Device) -> Result:
    try:
        doc, denied, reported_error = _document(data, code)
        return _parse(doc, code, denied, device, reported_error)
    except (ValueError, RecursionError):
        return Result(Operation.INVALID)
