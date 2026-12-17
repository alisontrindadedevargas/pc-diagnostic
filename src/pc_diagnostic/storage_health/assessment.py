"""Keep transport errors and the evidence of device failure independent."""

from .models import Health, Operation, Reading, Result

SECTORS = {
    5: "Reallocated_Sector_Ct",
    197: "Current_Pending_Sector",
    198: "Offline_Uncorrectable",
}

_ATA_BITS = {
    16: "O provedor indicou falha atual em atributo de pré-falha.",
    32: "Houve atributo no limite ou abaixo dele no passado.",
    64: "O provedor indicou registros de erros do dispositivo.",
    128: "O provedor indicou falhas registradas em autotestes anteriores.",
}
_NVME_BITS = {
    1: "Reserva inferior ao limite.",
    2: "Temperatura fora dos limites do controlador.",
    4: "Confiabilidade degradada.",
    8: "Mídia em modo somente leitura.",
    16: "Falha na proteção da memória volátil.",
    32: "Região de memória persistente não confiável.",
}


def operation(code: int, denied: bool, unsupported: bool = False) -> Operation:
    if denied:
        return Operation.DENIED
    if code & 1 or unsupported:
        return Operation.UNSUPPORTED
    if code & 2:
        return Operation.UNAVAILABLE
    if code & 4:
        return Operation.PARTIAL
    return Operation.COMPLETE


def assess(
    reading: Reading, code: int, state: Operation, *, incomplete: bool, warning: int = 0
) -> Result:
    notices = []
    critical = bool(code & 8) or reading.passed is False
    attention = False
    if critical:
        notices.append("O dispositivo ou o provedor sinalizou falha SMART.")
    if code & 7 and reading.model:
        notices.append("O provedor não concluiu todas as leituras.")
    if reading.nvme is not None:
        log = reading.nvme
        if code & 0xF0:
            incomplete = True  # ATA-only meanings cannot be assumed for NVMe.
        if warning:
            critical = True
            notices.extend(text for mask, text in _NVME_BITS.items() if warning & mask)
            if warning & 0xC0:
                notices.append("O controlador emitiu aviso crítico não reconhecido.")
        if (
            log.spare is not None
            and log.threshold is not None
            and log.spare < log.threshold
        ):
            attention = True
            if not warning & 1:
                notices.append("Reserva reportada abaixo do limite.")
        if log.used is not None and log.used >= 100:
            attention = True
            notices.append("A estimativa de resistência foi atingida ou excedida.")
        if log.media_errors:
            attention = True
            notices.append("Há erros de mídia ou integridade registrados.")
    else:
        critical |= bool(code & 16)
        attention = bool(code & 0xE0)
        notices.extend(text for mask, text in _ATA_BITS.items() if code & mask)
        for attr in reading.attributes:
            if attr.failure == "now":
                critical = True
                notices.append(f"Atributo {attr.identifier} em falha atual.")
            elif attr.failure == "past":
                attention = True
                notices.append(f"Falha anterior no atributo {attr.identifier}.")
            if (
                attr.threshold
                and attr.failure == ""
                and any(
                    n is not None and n <= attr.threshold
                    for n in (attr.value, attr.worst)
                )
            ):
                incomplete = True
                attention = True
                notices.append(f"Confira os limites do atributo {attr.identifier}.")
            if (
                attr.identifier in SECTORS
                and attr.name == SECTORS[attr.identifier]
                and attr.raw
            ):
                attention = True
                notices.append(
                    f"{attr.name} com leitura bruta positiva. "
                    "Confirme o significado com o fabricante."
                )
    if critical and reading.passed is True:
        incomplete = True
        notices.append("Há sinais contraditórios no resultado SMART.")
    if incomplete and state == Operation.COMPLETE:
        state = Operation.PARTIAL
    if critical:
        health = Health.CRITICAL
    elif attention:
        health = Health.WARNING
    elif reading.passed is True and state == Operation.COMPLETE:
        health = Health.PASSED
    else:
        health = Health.UNKNOWN
    return Result(state, health, reading, tuple(notices))
