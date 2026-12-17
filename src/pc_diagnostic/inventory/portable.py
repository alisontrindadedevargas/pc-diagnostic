"""Portable aggregate CPU and battery readings, never per-socket estimates."""

import psutil

from pc_diagnostic.collectors import cpu

from .models import Battery, Processor, Section, Status, measured
from .normalize import normalize, text


def cpu_summary(status: Status) -> Section[Processor]:
    model, physical, threads = cpu.cpu_identity([])
    name = text(model)
    cores = normalize("cores", physical)
    logical = normalize("logical", threads)
    if name is None and cores is None and logical is None:
        return Section(status)
    return Section(
        status, (Processor(name, None, cores, logical, None, None, None, None),)
    )


def battery_status() -> Section[Battery]:
    query = getattr(psutil, "sensors_battery", None)
    if query is None:
        return Section(Status.UNSUPPORTED)
    try:
        result = query()
    except (OSError, psutil.Error, NotImplementedError):
        return Section(Status.FAILED)
    if result is None:
        # psutil cannot distinguish no battery from missing measurements.
        return Section(Status.UNAVAILABLE)
    plugged = normalize("plugged", result.power_plugged)
    seconds = None if plugged else normalize("seconds", result.secsleft)
    return measured((Battery(normalize("percent", result.percent), plugged, seconds),))
