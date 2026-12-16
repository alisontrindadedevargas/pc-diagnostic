"""Coordinate a single diagnostic run."""

from datetime import UTC, datetime

from pc_diagnostic.models import DiagnosticIssue, DiagnosticReport


def run_diagnostic() -> DiagnosticReport:
    """Load the system probes only when the caller requests a report."""
    from pc_diagnostic.collectors import cpu, memory, storage, system
    from pc_diagnostic.collectors._read import read

    issues: list[DiagnosticIssue] = []
    return DiagnosticReport(
        collected_at=datetime.now(UTC),
        system=read(issues, "system", lambda: system.collect_system(issues)),
        cpu=read(issues, "cpu", lambda: cpu.collect_cpu(issues)),
        memory=read(issues, "memory", memory.collect_memory),
        storage=read(issues, "storage", lambda: storage.collect_storage(issues)),
        issues=tuple(issues),
    )
