from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from pc_diagnostic.collectors import cpu, memory, storage, system
from pc_diagnostic.models import (
    CpuInfo,
    DiagnosticIssue,
    IssueKind,
    MemoryInfo,
    StorageVolume,
    SystemInfo,
)
from pc_diagnostic.services.diagnostic import run_diagnostic


@pytest.fixture
def probes(monkeypatch):
    probes = [
        (system, "collect_system", SystemInfo("Linux", "6.8", "x86_64", 0)),
        (cpu, "collect_cpu", CpuInfo("Example", 2, 4, 800, 0.0)),
        (memory, "collect_memory", MemoryInfo(1000, 1000, 0.0)),
        (
            storage,
            "collect_storage",
            (StorageVolume("volume_1", "ext4", 100, 0, 100, 0.0),),
        ),
    ]
    for module, name, result in probes:
        monkeypatch.setattr(module, name, Mock(return_value=result))
    return [getattr(module, name) for module, name, _ in probes]


def test_consolidation_and_utc(probes):
    start = datetime.now(UTC)
    report = run_diagnostic()
    assert report.collected_at.tzinfo is UTC
    assert start <= report.collected_at <= datetime.now(UTC)
    assert (report.system, report.cpu, report.memory, report.storage) == tuple(
        probe.return_value for probe in probes
    )
    assert not report.issues
    for probe in probes:
        probe.assert_called_once()


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (psutil.AccessDenied(msg="private"), IssueKind.ACCESS_DENIED),
        (PermissionError("private"), IssueKind.ACCESS_DENIED),
        (FileNotFoundError("private"), IssueKind.UNAVAILABLE),
        (NotImplementedError("private"), IssueKind.UNAVAILABLE),
        (OSError("/home/private"), IssueKind.OPERATIONAL_ERROR),
    ],
)
def test_partial_report_and_safe_messages(probes, error, kind):
    probes[2].side_effect = error
    report = run_diagnostic()
    assert report.memory is None
    assert report.system and report.cpu and report.storage
    assert report.issues == (DiagnosticIssue("memory", kind),)
    assert "private" not in repr(report) + report.issues[0].message


def test_storage_enumeration_failure(probes):
    probes[3].side_effect = OSError("private")
    report = run_diagnostic()
    assert report.storage is None
    assert report.system and report.cpu and report.memory
    assert report.issues == (DiagnosticIssue("storage", IssueKind.OPERATIONAL_ERROR),)


def test_programming_errors_propagate(probes):
    probes[0].side_effect = TypeError("programming error")
    with pytest.raises(TypeError, match="programming error"):
        run_diagnostic()


def test_linux_missing_btime_keeps_the_complete_partial_report(monkeypatch):
    monkeypatch.setattr(system, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(system, "_version", lambda: "6.8")
    monkeypatch.setattr(system, "_architecture", lambda: "x86_64")
    error = RuntimeError("line 'btime' not found in /private/stat")
    monkeypatch.setattr(psutil, "boot_time", Mock(side_effect=error))
    expected = (
        CpuInfo("Example", 2, 4, 800, 0.0),
        MemoryInfo(1000, 1000, 0.0),
        (StorageVolume("volume_1", "ext4", 100, 0, 100, 0.0),),
    )
    monkeypatch.setattr(cpu, "collect_cpu", lambda issues: expected[0])
    monkeypatch.setattr(memory, "collect_memory", lambda: expected[1])
    monkeypatch.setattr(storage, "collect_storage", lambda issues: expected[2])

    report = run_diagnostic()
    assert report.collected_at.tzinfo is UTC
    assert report.system == SystemInfo("Linux", "6.8", "x86_64", None)
    assert (report.cpu, report.memory, report.storage) == expected
    assert report.issues == (
        DiagnosticIssue("system.uptime_seconds", IssueKind.UNAVAILABLE),
    )
    assert "private" not in repr(report) + report.issues[0].message


@pytest.mark.parametrize(("index", "field"), [(0, "system"), (1, "cpu")])
def test_operational_failure_is_limited_to_one_section(probes, index, field):
    probes[index].side_effect = OSError("private")
    report = run_diagnostic()
    expected = [probe.return_value for probe in probes]
    expected[index] = None
    assert [report.system, report.cpu, report.memory, report.storage] == expected
    assert report.issues == (DiagnosticIssue(field, IssueKind.OPERATIONAL_ERROR),)
    for probe in probes:
        probe.assert_called_once()


def test_unrelated_runtime_error_propagates(probes):
    probes[1].side_effect = RuntimeError("unexpected")
    with pytest.raises(RuntimeError, match="unexpected"):
        run_diagnostic()
