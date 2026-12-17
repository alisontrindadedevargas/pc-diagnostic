"""Portuguese display strings. All measurements come from the report."""

import re
from collections import Counter

from pc_diagnostic.formatting import MISSING, capacity, number, partial, uptime
from pc_diagnostic.models import DiagnosticReport, IssueKind

__all__ = ["EMPTY", "MISSING", "capacity", "number", "occurrences", "partial", "uptime"]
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
