"""Shared diagnostic units and completeness rules for desktop and PDF."""

from dataclasses import astuple

from pc_diagnostic.models import DiagnosticReport

MISSING = "Indisponível"


def number(value: int | float | None, suffix: str = "") -> str:
    if value is None:
        return MISSING
    return str(value).replace(".", ",") + suffix


def capacity(value: int | None) -> str:
    if value is None:
        return MISSING
    gib = value / 1024**3
    if 0 < gib < 0.01:
        return "< 0,01 GiB"
    return f"{gib:.2f} GiB".replace(".", ",")


def uptime(value: int | None) -> str:
    if value is None:
        return MISSING
    days, rest = divmod(value, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)
    clock = f"{hours:02}:{minutes:02}:{seconds:02}"
    if not days:
        return clock
    return f"{days} {'dia' if days == 1 else 'dias'} e {clock}"


def partial(report: DiagnosticReport) -> bool:
    return (
        bool(report.issues)
        or any(
            section is None or None in astuple(section)
            for section in (report.system, report.cpu, report.memory)
        )
        or (not report.storage_skipped and not report.storage)
        or any(
            None
            in (
                volume.total_bytes,
                volume.used_bytes,
                volume.available_bytes,
                volume.usage_percent,
            )
            for volume in report.storage or ()
        )
    )
