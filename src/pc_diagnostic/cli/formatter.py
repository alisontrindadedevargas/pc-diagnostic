"""Render a diagnostic report without loading any system probes."""

import re
from collections import Counter
from datetime import UTC

from pc_diagnostic.models import DiagnosticReport, IssueKind

_MISSING = "Indisponível"
_GIB = 1024**3
_REASONS = {
    IssueKind.ACCESS_DENIED: "acesso negado",
    IssueKind.UNAVAILABLE: "informação indisponível",
    IssueKind.OPERATIONAL_ERROR: "falha operacional",
}
_FIELDS = {
    "system": "Sistema",
    "system.name": "Sistema operacional",
    "system.version": "Versão do sistema",
    "system.architecture": "Arquitetura do Python",
    "system.uptime_seconds": "Tempo de atividade",
    "cpu": "Processador",
    "cpu.model": "Modelo da CPU",
    "cpu.physical_cores": "Núcleos físicos",
    "cpu.logical_processors": "Processadores lógicos",
    "cpu.frequency_mhz": "Frequência da CPU",
    "cpu.usage_percent": "Uso da CPU",
    "memory": "Memória",
    "storage": "Armazenamento",
    "storage.volumes": "Volumes elegíveis",
    "storage.type": "Tipo de unidade",
    "storage.filesystem": "Sistema de arquivos",
    "storage.mount": "Identificação da montagem",
}


def _text(value: str | None) -> str:
    if not value or not value.isprintable() or "/" in value or "\\" in value:
        return _MISSING
    return value


def _number(value: int | float | None, unit: str = "") -> str:
    if value is None:
        return _MISSING
    return str(value).replace(".", ",") + unit


def _capacity(value: int | None) -> str:
    if value is None:
        return _MISSING
    if 0 < value < _GIB / 100:
        return "< 0,01 GiB"
    return f"{value / _GIB:.2f} GiB".replace(".", ",")


def _uptime(seconds: int | None) -> str:
    if seconds is None:
        return _MISSING
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)
    clock = f"{hours:02}:{minutes:02}:{seconds:02}"
    if not days:
        return clock
    return f"{days} {'dia' if days == 1 else 'dias'} e {clock}"


def _issue_label(field: str) -> str:
    match = re.fullmatch(r"storage\.volume_([1-9][0-9]*)\.usage", field)
    if match:
        return f"Uso do volume {match[1]}"
    return _FIELDS.get(field, "Consulta")


def format_report(
    report: DiagnosticReport, *, version: str, python_version: str
) -> str:
    """Format only supplied values. No collector or environment access."""
    lines: list[str] = []
    partial = bool(report.issues)

    def row(label: str, value: str) -> None:
        nonlocal partial
        if value == _MISSING:
            partial = True
        lines.append(f"  {label:<23}  {value}")

    system = report.system
    lines.append("[Sistema]")
    row("Sistema operacional", _text(system.name if system else None))
    row("Versão do sistema", _text(system.version if system else None))
    row("Versão do Python", _text(python_version))
    row("Arquitetura do Python", _text(system.architecture if system else None))
    row("Tempo de atividade", _uptime(system.uptime_seconds if system else None))

    cpu = report.cpu
    lines.extend(["", "[Processador]"])
    row("Modelo", _text(cpu.model if cpu else None))
    row("Núcleos físicos", _number(cpu.physical_cores if cpu else None))
    row("Processadores lógicos", _number(cpu.logical_processors if cpu else None))
    row("Frequência", _number(cpu.frequency_mhz if cpu else None, " MHz"))
    row("Uso da CPU", _number(cpu.usage_percent if cpu else None, "%"))

    memory = report.memory
    lines.extend(["", "[Memória]"])
    row("Total", _capacity(memory.total_bytes if memory else None))
    row("Disponível", _capacity(memory.available_bytes if memory else None))
    row("Uso da memória", _number(memory.usage_percent if memory else None, "%"))

    lines.extend(["", "[Armazenamento]"])
    if report.storage_skipped:
        lines.append("  Coleta ignorada por solicitação (--skip-storage).")
    elif report.storage is None:
        row("Armazenamento", _MISSING)
    elif not report.storage:
        partial = True
        lines.append("  Nenhum volume local elegível.")
    else:
        for index, volume in enumerate(report.storage, start=1):
            if index > 1:
                lines.append("")
            label = f" ({volume.display_label})" if volume.display_label else ""
            lines.append(f"  Volume {index}{label}")
            row("Sistema de arquivos", _text(volume.filesystem))
            row("Total", _capacity(volume.total_bytes))
            row("Utilizado", _capacity(volume.used_bytes))
            row("Disponível", _capacity(volume.available_bytes))
            row("Uso do volume", _number(volume.usage_percent, "%"))
        lines.append("  Capacidade e uso não indicam a saúde física do disco.")

    lines.extend(["", "[Ocorrências]"])
    counts = Counter(report.issues)
    if not counts:
        lines.append("  Nenhuma ocorrência registrada.")
    for issue, count in counts.items():
        times = f" ({count} vezes)" if count > 1 else ""
        lines.append(f"  {_issue_label(issue.field)} - {_REASONS[issue.kind]}{times}")

    if partial:
        status = "Diagnóstico parcial"
    elif report.storage_skipped:
        status = "Diagnóstico sem armazenamento"
    else:
        status = "Diagnóstico completo"
    timestamp = report.collected_at.astimezone(UTC)
    return "\n".join(
        [
            f"PC Diagnostic {_text(version)}",
            f"Coleta em {timestamp:%d/%m/%Y %H:%M:%S} UTC",
            status,
            "",
            *lines,
        ]
    )
