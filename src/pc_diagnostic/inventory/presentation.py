"""Shared Portuguese field names and units for inventory views."""

from datetime import date

from .models import Battery, Bios, Board, Graphics, MemoryModule, Processor, Status

TITLES = {
    "processors": "Processadores",
    "memory": "Módulos de memória",
    "boards": "Placa-mãe",
    "bios": "BIOS",
    "graphics": "Adaptadores gráficos",
    "battery": "Bateria",
}
NOTICES = {
    Status.OK: "",
    Status.PARTIAL: "Dados parciais",
    Status.UNSUPPORTED: "Recurso não suportado nesta plataforma.",
    Status.MISSING: "Dependência ausente. Instale o extra inventory.",
    Status.UNAVAILABLE: "Informação indisponível.",
    Status.ABSENT: "Bateria ausente.",
    Status.FAILED: "Falha na consulta.",
}
DDR = {
    0x12: "DDR",
    0x13: "DDR2",
    0x14: "DDR2 FB-DIMM",
    0x18: "DDR3",
    0x1A: "DDR4",
    0x1B: "LPDDR",
    0x1C: "LPDDR2",
    0x1D: "LPDDR3",
    0x1E: "LPDDR4",
    0x22: "DDR5",
    0x23: "LPDDR5",
}
MISSING = "Indisponível"
MEMORY_SPEED = "Velocidade informada pelo WMI"
MEMORY_NOTE = (
    "O WMI documenta ConfiguredClockSpeed em MHz. "
    "O valor informado não confirma o clock físico nem a taxa efetiva em MT/s."
)


def _number(value, unit=""):
    return MISSING if value is None else str(value).replace(".", ",") + unit


def _battery_time(battery: Battery):
    if battery.plugged:
        return "Em alimentação externa"
    if battery.seconds is None:
        return "Desconhecida"
    hours, rest = divmod(battery.seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def rows(item, *, summary=False) -> dict[str, str]:
    if isinstance(item, Processor):
        data = {
            "Nome": item.name or MISSING,
            "Núcleos": _number(item.cores),
            "Processadores lógicos": _number(item.logical),
        }
        if not summary:
            data.update(
                {
                    "Fabricante": item.manufacturer or MISSING,
                    "Soquete": item.socket or MISSING,
                    "Frequência máxima": _number(item.max_mhz, " MHz"),
                    "Cache L2": _number(item.l2_kb, " KB"),
                    "Cache L3": _number(item.l3_kb, " KB"),
                }
            )
        return data
    if isinstance(item, Board):
        return {
            "Fabricante": item.manufacturer or MISSING,
            "Modelo": item.product or MISSING,
            "Versão": item.version or MISSING,
        }
    if isinstance(item, Bios):
        released = date.fromisoformat(item.release_date) if item.release_date else None
        return {
            "Fabricante": item.manufacturer or MISSING,
            "Versão": item.version or MISSING,
            "Lançamento": released.strftime("%d/%m/%Y") if released else MISSING,
        }
    if isinstance(item, MemoryModule):
        size = item.capacity_bytes
        capacity = MISSING
        if size:
            capacity = (
                f"{size / 2**30:.2f} GiB".replace(".", ",")
                if size >= 2**30 / 100
                else "< 0,01 GiB"
            )
        kind = item.smbios_type
        return {
            "Slot": item.slot or MISSING,
            "Capacidade": capacity,
            "Fabricante": item.manufacturer or MISSING,
            "Código da peça": item.part_number or MISSING,
            "Tipo SMBIOS": DDR.get(kind, f"Código {kind}") if kind else MISSING,
            MEMORY_SPEED: _number(item.configured_mhz),
        }
    if isinstance(item, Graphics):
        return {
            "Nome": item.name or MISSING,
            "Fabricante": item.manufacturer or MISSING,
            "Versão do driver": item.driver_version or MISSING,
        }
    if isinstance(item, Battery):
        return {
            "Carga": _number(item.percent, "%"),
            "Alimentação": {True: "Externa", False: "Bateria", None: MISSING}[
                item.plugged
            ],
            "Autonomia estimada": _battery_time(item),
        }
    raise TypeError("Unknown inventory record")


def memory_note(values: dict[str, str]) -> str:
    return MEMORY_NOTE if values.get(MEMORY_SPEED, MISSING) != MISSING else ""


def sections(report):
    for key, title in TITLES.items():
        group = getattr(report, key)
        aggregate = group.status not in (Status.OK, Status.PARTIAL)
        for index, item in enumerate(group.items or (None,), 1):
            heading = title
            if len(group.items) > 1:
                heading += f" · {index}"
            notice = NOTICES[group.status]
            if item and aggregate:
                notice += " Resumo do sistema disponível abaixo."
            yield (
                key,
                heading,
                notice,
                (rows(item, summary=aggregate) if item is not None else {}),
            )
