"""Canonical values shared by the local providers and protocol validator."""

import re
from datetime import date

_PLACEHOLDERS = {
    "unknown",
    "none",
    "null",
    "na",
    "n/a",
    "not applicable",
    "not available",
    "not specified",
    "not provided",
    "no dimm",
    "no module installed",
    "default",
    "default string",
    "system manufacturer",
    "system product name",
    "system version",
    "base board product name",
    "base board version",
    "base board manufacturer",
    "not present",
    "not defined",
    "not populated",
    "not installed",
    "oem",
    "manufacturer",
    "undefined",
    "invalid",
    "other",
    "empty",
}
_SENSITIVE = re.compile(
    r"[/\\:@<>]|(?:[a-z0-9]{5}-){4}[a-z0-9]{5}|[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}"
    r"[a-f0-9]{12}|(?:[a-f0-9]{2}-){5}[a-f0-9]{2}|\b[a-f0-9]{32}\b|"
    r"\b(?:serial|uuid|hostname|username|product key|s/n)\b|"
    r"\b(?:desktop|laptop)-[a-z0-9]{7}\b|\b(?:[a-f0-9]{4}\.){2}[a-f0-9]{4}\b",
    re.I,
)
_SLOT = re.compile(
    r"(?:(?:controller|channel|bank|node|cpu)[ _-]*[a-z0-9]{1,2}[ _-]*){0,3}"
    r"(?:dimm|sodimm|slot|bank)[ _-]*[a-z]?[0-9]{1,2}[a-z]?",
    re.I | re.ASCII,
)
_LIMITS = {
    "capacity_bytes": 2**64 - 1,
    "cores": 65535,
    "logical": 65535,
    "max_mhz": 2**32 - 1,
    "l2_kb": 2**32 - 1,
    "l3_kb": 2**32 - 1,
    "configured_mhz": 65534,
    "smbios_type": 254,
    "seconds": 2**32 - 2,
}


def text(value: object) -> str | None:
    if not isinstance(value, str) or not value.isprintable():
        return None
    value = " ".join(value.split())
    # Keep conventional CPU names such as "Example @ 2.40GHz".
    value = re.sub(r" @ (?=[0-9]+(?:[.,][0-9]+)? ?[MG]Hz$)", " ", value, flags=re.I)
    if not 0 < len(value) <= 128 or _SENSITIVE.search(value):
        return None
    key = value.casefold().replace(".", "").strip(" -_")
    if (
        key in _PLACEHOLDERS
        or key.startswith("to be filled")
        or re.fullmatch(r"(?:0x)?[0f _-]*", key)
        or not any(c.isalnum() for c in key)
    ):
        return None
    return value


def normalize(field: str, value: object) -> str | int | float | bool | None:
    if field in _LIMITS:
        minimum = 0 if field == "seconds" else 1
        if type(value) is not int or not minimum <= value <= _LIMITS[field]:
            return None
        if field == "smbios_type" and value in (1, 2):
            return None
        return value
    if field == "percent":
        if type(value) in (int, float) and 0 <= value <= 100:
            return float(value)
        return None
    if field == "plugged":
        return value if type(value) is bool else None
    value = text(value)
    if not value:
        return None
    if field == "slot" and not _SLOT.fullmatch(value):
        return None
    if field == "release_date":
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            return None
    return value
