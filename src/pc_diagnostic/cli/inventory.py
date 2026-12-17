"""Render inventory text without Qt or provider imports."""

from pc_diagnostic.inventory.models import InventoryReport
from pc_diagnostic.inventory.presentation import memory_note, sections


def format_inventory(report: InventoryReport) -> str:
    lines = [
        "PC Diagnostic • Inventário de hardware",
        f"Consulta em {report.collected_at:%d/%m/%Y %H:%M:%S} UTC",
        "Inventário parcial" if report.partial else "Inventário completo",
    ]
    for _, heading, notice, rows in sections(report):
        lines.extend(["", f"[{heading}]"])
        if notice:
            lines.append(f"  {notice}")
        width = max(23, max(map(len, rows), default=0))
        lines.extend(f"  {key:<{width}}  {value}" for key, value in rows.items())
        if note := memory_note(rows):
            lines.append(f"  {note}")
    return "\n".join(lines)
