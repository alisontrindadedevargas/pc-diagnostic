"""Project structured local results onto closed, read-only tables."""

import re
from datetime import datetime

from pc_diagnostic.formatting import MISSING, capacity, number, partial, uptime
from pc_diagnostic.inventory.models import InventoryReport
from pc_diagnostic.inventory.normalize import text
from pc_diagnostic.inventory.presentation import MEMORY_NOTE, sections
from pc_diagnostic.models import DiagnosticReport
from pc_diagnostic.monitoring.session import Session as MonitorSession
from pc_diagnostic.sensors.models import Kind
from pc_diagnostic.sensors.session import Session as SensorSession
from pc_diagnostic.storage_health.models import Health, Result

from .models import Section, Table, Topic

_STATS = ("Indicador", "Último", "Mínimo", "Máximo")
_PRIVATE = re.compile(
    r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)|"
    r"(?:password|passwd|senha|token|secret|credential|api[ _-]?key|bearer|"
    r"serial|host[ _-]?name|user[ _-]?name|computador|desktop-|laptop-|"
    r"\bsn\b|(?:[0-9a-f]{2}[-:]){5}[0-9a-f]{2}|"
    r"\b[0-9a-f]{12,}\b)|[=<>]",
    re.I,
)


def safe(value: str | None) -> str:
    cleaned = text(value)
    if not cleaned or _PRIVATE.search(cleaned):
        return MISSING
    return cleaned


def general(report: DiagnosticReport) -> Section:
    system, cpu, memory = report.system, report.cpu, report.memory
    rows = [
        ("Sistema operacional", safe(system.name) if system else MISSING),
        ("Versão", safe(system.version) if system else MISSING),
        ("Arquitetura do Python", safe(system.architecture) if system else MISSING),
        ("Tempo de atividade", uptime(system.uptime_seconds) if system else MISSING),
        ("Processador", safe(cpu.model) if cpu else MISSING),
        ("Núcleos físicos", number(cpu.physical_cores) if cpu else MISSING),
        ("Processadores lógicos", number(cpu.logical_processors) if cpu else MISSING),
        ("Frequência informada", number(cpu.frequency_mhz, " MHz") if cpu else MISSING),
        ("Uso da CPU", number(cpu.usage_percent, "%") if cpu else MISSING),
        ("RAM total", capacity(memory.total_bytes) if memory else MISSING),
        ("RAM disponível", capacity(memory.available_bytes) if memory else MISSING),
        ("Uso da RAM", number(memory.usage_percent, "%") if memory else MISSING),
    ]
    if not report.storage:
        rows.append(
            ("Volumes", "Coleta omitida" if report.storage_skipped else MISSING)
        )
    tables = [Table("Sistema e recursos", tuple(rows))]
    for i, volume in enumerate(report.storage or (), 1):
        tables.append(
            Table(
                f"Volume {i}",
                (
                    ("Sistema de arquivos", safe(volume.filesystem)),
                    ("Capacidade", capacity(volume.total_bytes)),
                    ("Utilizado", capacity(volume.used_bytes)),
                    ("Disponível", capacity(volume.available_bytes)),
                    ("Uso", number(volume.usage_percent, "%")),
                ),
            )
        )
    incomplete = partial(report) or any(
        value == MISSING for table in tables for _, value in table.rows
    )
    return Section(
        Topic.GENERAL,
        report.collected_at,
        "Dados parciais" if incomplete else "Coleta concluída",
        tuple(tables),
        "Uso e capacidade descrevem a coleta. "
        "O uso de um volume não avalia a saúde física do disco.",
    )


def inventory(report: InventoryReport) -> Section:
    tables = []
    incomplete = report.partial
    for _, heading, notice, values in sections(report):
        rows = [("Estado", notice)] if notice else []
        for label, value in values.items():
            if label == "Código da peça":
                continue
            if label in {
                "Nome",
                "Fabricante",
                "Modelo",
                "Versão",
                "Soquete",
                "Slot",
                "Versão do driver",
            }:
                value = safe(value)
            incomplete |= value == MISSING
            rows.append((label, value))
        tables.append(Table(heading, tuple(rows)))
    return Section(
        Topic.INVENTORY,
        report.collected_at,
        "Dados parciais" if incomplete else "Coleta concluída",
        tuple(tables),
        MEMORY_NOTE,
    )


def _history(cancelled: bool, incomplete: bool) -> str:
    end = "interrompida pelo usuário" if cancelled else "encerrada por falha"
    return f"Histórico · sessão {end}" + (" · dados parciais" if incomplete else "")


def monitoring(session: MonitorSession, *, cancelled: bool) -> Section:
    sample = session.latest
    if not sample:
        raise ValueError("Empty session")
    rows = []
    for key, label, suffix in (
        ("cpu_percent", "Uso da CPU", "%"),
        ("frequency_mhz", "Frequência", " MHz"),
        ("memory_percent", "Uso da RAM", "%"),
        ("total_bytes", "RAM total", ""),
        ("available_bytes", "RAM disponível", ""),
    ):
        stat = session.statistics[key]
        rows.append(
            (
                label,
                *(
                    number(v, suffix) if suffix else capacity(v)
                    for v in (stat.current, stat.minimum, stat.maximum)
                ),
            )
        )
    summary = Table(
        "Sessão de recursos",
        (
            ("Duração observada", number(round(sample.elapsed, 3), " s")),
            ("Amostras recebidas", str(session.count)),
            ("Lacunas detectadas", "Sim" if session.gaps else "Não"),
        ),
    )
    return Section(
        Topic.MONITORING,
        sample.collected_at,
        _history(cancelled, session.partial or session.gaps),
        (summary, Table("CPU e memória", tuple(rows), _STATS)),
        "Horário da última amostra. Extremos da sessão sem preencher lacunas. "
        "A frequência informada pode ser nominal.",
    )


def storage(result: Result, finished: datetime | None = None) -> Section:
    data = result.reading
    overview = [
        ("Operação", result.operation.value),
        ("Condição SMART", result.health.value),
    ]
    overview.extend(("Alerta", safe(notice)) for notice in result.notices)
    tables = [Table("Consulta SMART", tuple(overview))]
    note = "SMART não garante ausência de falhas nem determina vida útil restante."
    if data:
        tables.append(
            Table(
                "Disco físico",
                (
                    (
                        "Tipo",
                        {"ata": "ATA / SATA", "sat": "ATA via SAT", "nvme": "NVMe"}.get(
                            data.device.kind, MISSING
                        ),
                    ),
                    ("Modelo", safe(data.model)),
                    ("Firmware", safe(data.firmware)),
                    (
                        "Estado reportado",
                        {True: "Aprovado", False: "Falha"}.get(data.passed, MISSING),
                    ),
                    ("Capacidade", capacity(data.capacity)),
                    ("Temperatura", number(data.temperature, " °C")),
                    ("Horas de uso", number(data.hours, " h")),
                    ("Ciclos", number(data.cycles)),
                ),
            )
        )
        log = data.nvme
        if log:
            tables.append(
                Table(
                    "Indicadores NVMe",
                    (
                        (
                            "Avisos críticos",
                            f"0x{log.warning:02X}"
                            if log.warning is not None
                            else MISSING,
                        ),
                        ("Reserva disponível", number(log.spare, "%")),
                        ("Limite da reserva", number(log.threshold, "%")),
                        ("Vida útil consumida", number(log.used, "%")),
                        ("Erros de mídia e integridade", number(log.media_errors)),
                        ("Desligamentos inseguros", number(log.unsafe_shutdowns)),
                    ),
                )
            )
            note += " O desgaste informado pode superar 100%."
        else:
            note += " Os valores brutos ATA dependem do fabricante."
            for attr in data.attributes:
                failure = {"now": "Atual", "past": "Anterior", "": "Nenhuma"}.get(
                    attr.failure, MISSING
                )
                tables.append(
                    Table(
                        f"Atributo {attr.identifier} · {safe(attr.name)}",
                        (
                            (
                                number(attr.value),
                                number(attr.worst),
                                number(attr.threshold),
                                number(attr.raw),
                                failure,
                            ),
                        ),
                        ("Valor", "Pior", "Limite", "Bruto", "Falha"),
                    )
                )
    return Section(
        Topic.STORAGE,
        finished,
        result.operation.value,
        tuple(tables),
        note,
        result.health == Health.CRITICAL,
    )


def sensors(session: SensorSession, *, cancelled: bool) -> Section:
    sample = session.latest
    if not sample:
        raise ValueError("Empty session")
    types = {
        Kind.TEMPERATURE: "Temperatura",
        Kind.FAN: "Ventoinha",
        Kind.VOLTAGE: "Tensão",
        Kind.POWER: "Potência",
    }
    rows = []
    for row in session.rows.values():
        item = row.reading
        name = (
            f"#{item.identifier:02} · {item.category} · "
            f"{item.name} · {types[item.kind]}"
        )
        if not row.present:
            name += " (ausente)"
        for title, value in (("Alto", item.high), ("Crítico", item.critical)):
            if value is not None:
                name += f" · {title} {number(value, ' °C')}"
        rows.append(
            (
                name,
                *(
                    number(v, " " + item.unit)
                    for v in (row.stats.current, row.stats.minimum, row.stats.maximum)
                ),
            )
        )
    return Section(
        Topic.SENSORS,
        sample.collected_at,
        _history(cancelled, session.partial),
        (
            Table(
                f"{sample.source} · {number(round(sample.elapsed, 3), ' s')}",
                tuple(rows),
                _STATS,
            ),
        ),
        "Horário da última amostra. Identificadores temporários e extremos locais. "
        "Os limites térmicos são do provedor. Não há limiar universal.",
    )
