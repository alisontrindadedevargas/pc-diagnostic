"""Portuguese display strings. All measurements come from the report."""

import re
from collections import Counter
from dataclasses import astuple

from pc_diagnostic.models import DiagnosticReport, IssueKind

MISSING = "Indisponível"
EMPTY = "—"
_REASONS = {
    IssueKind.ACCESS_DENIED: "acesso negado",
    IssueKind.UNAVAILABLE: "informação indisponível",
    IssueKind.OPERATIONAL_ERROR: "falha operacional",
}
_NAMES = {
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
    "memory": "Memória RAM",
    "storage": "Armazenamento",
    "storage.type": "Tipo de unidade",
    "storage.volumes": "Volumes elegíveis",
    "storage.filesystem": "Sistema de arquivos",
    "storage.mount": "Identificação da montagem",
}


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


def occurrences(report: DiagnosticReport) -> str:
    lines = []
    for issue, count in Counter(report.issues).items():
        name = _NAMES.get(issue.field, "Consulta")
        volume = re.fullmatch(r"storage\.volume_([1-9][0-9]*)\.usage", issue.field)
        if volume:
            name = f"Uso do volume {volume[1]}"
        times = f" ({count} vezes)" if count > 1 else ""
        lines.append(f"{name} — {_REASONS[issue.kind]}{times}")
    if not lines and partial(report):
        return "Alguns dados estão indisponíveis."
    return "\n".join(lines) or "Nenhuma ocorrência registrada."
