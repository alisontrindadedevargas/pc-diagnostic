"""Coordinate a single diagnostic run."""

from datetime import UTC, datetime

from pc_diagnostic.models import DiagnosticIssue, DiagnosticReport


def run_diagnostic(*, skip_storage: bool = False) -> DiagnosticReport:
    """Load the system probes only when the caller requests a report."""
    from pc_diagnostic.collectors import cpu, memory, system
    from pc_diagnostic.collectors._read import read

    issues: list[DiagnosticIssue] = []
    collected_at = datetime.now(UTC)
    system_info = read(issues, "system", lambda: system.collect_system(issues))
    cpu_info = read(issues, "cpu", lambda: cpu.collect_cpu(issues))
    memory_info = read(issues, "memory", memory.collect_memory)
    volumes = None
    if not skip_storage:
        from pc_diagnostic.collectors import storage

        volumes = read(issues, "storage", lambda: storage.collect_storage(issues))

    return DiagnosticReport(
        collected_at=collected_at,
        system=system_info,
        cpu=cpu_info,
        memory=memory_info,
        storage=volumes,
        issues=tuple(issues),
        storage_skipped=skip_storage,
    )
