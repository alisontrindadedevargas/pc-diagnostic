"""Coordinate an independent, one-shot inventory."""

import sys
from datetime import UTC, datetime

from pc_diagnostic.inventory.models import GROUPS, InventoryReport, Section, Status


def run_inventory() -> InventoryReport:
    collected_at = datetime.now(UTC)
    if sys.platform == "win32":
        from pc_diagnostic.inventory.windows import battery_status, collect_windows

        sections = collect_windows()
    else:
        from pc_diagnostic.inventory.portable import battery_status

        sections = {
            name: Section(Status.UNSUPPORTED) for name in GROUPS if name != "battery"
        }
    if not sections["processors"].items:
        from pc_diagnostic.inventory.portable import cpu_summary

        sections["processors"] = cpu_summary(sections["processors"].status)
    try:
        sections["battery"] = battery_status()
    except OSError:
        sections["battery"] = Section(Status.FAILED)
    return InventoryReport(collected_at, **sections)
