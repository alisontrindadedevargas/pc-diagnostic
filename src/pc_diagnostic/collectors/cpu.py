"""Global processor metrics, with a blocking usage sample."""

import sys
from pathlib import Path

import psutil

from pc_diagnostic.models import CpuInfo, DiagnosticIssue

from ._read import read

SAMPLE_SECONDS = 0.1


def _model() -> str | None:
    if sys.platform == "win32":
        import winreg

        key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as processor:
            value, _ = winreg.QueryValueEx(processor, "ProcessorNameString")
            return value.strip() or None
    if sys.platform == "linux":
        with Path("/proc/cpuinfo").open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                key, _, value = line.partition(":")
                if key.strip() == "model name":
                    return value.strip() or None
    return None


def _frequency() -> float | None:
    frequency = psutil.cpu_freq()
    if frequency and frequency.current > 0:
        return frequency.current
    return None


def cpu_identity(
    issues: list[DiagnosticIssue],
) -> tuple[str | None, int | None, int | None]:
    """Return the aggregate identity without sampling usage or frequency."""
    return (
        read(issues, "cpu.model", _model),
        read(issues, "cpu.physical_cores", lambda: psutil.cpu_count(logical=False)),
        read(issues, "cpu.logical_processors", lambda: psutil.cpu_count(logical=True)),
    )


def collect_cpu(issues: list[DiagnosticIssue]) -> CpuInfo:
    model, cores, logical = cpu_identity(issues)
    return CpuInfo(
        model=model,
        physical_cores=cores,
        logical_processors=logical,
        frequency_mhz=read(issues, "cpu.frequency_mhz", _frequency),
        usage_percent=read(
            issues,
            "cpu.usage_percent",
            lambda: psutil.cpu_percent(interval=SAMPLE_SECONDS),
        ),
    )
