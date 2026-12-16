import os
import subprocess
import sys
from datetime import UTC, datetime
from importlib import metadata
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pc_diagnostic.cli import main as cli
from pc_diagnostic.models import (
    CpuInfo,
    DiagnosticIssue,
    DiagnosticReport,
    IssueKind,
    MemoryInfo,
    StorageVolume,
    SystemInfo,
)


@pytest.fixture
def report():
    return DiagnosticReport(
        datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        SystemInfo("Windows", "10.0", "AMD64", 3600),
        CpuInfo("Example CPU", 2, 4, 2400.0, 0.0),
        MemoryInfo(2**30, 2**30, 0.0),
        (StorageVolume("volume_1", "NTFS", 2**30, 0, 2**30, 0.0),),
        (),
    )


def test_default_warns_before_collection_and_redirects_clean_text(
    monkeypatch, capsys, report
):
    def collect(*, skip_storage):
        assert not skip_storage
        notice = capsys.readouterr()
        assert not notice.out
        assert "somente leitura" in notice.err
        assert "bloquear" in notice.err
        assert "--skip-storage" in notice.err
        return report

    monkeypatch.setattr(cli, "run_diagnostic", collect)
    assert cli.main([]) == 0
    result = capsys.readouterr()
    assert not result.err
    assert "Diagnóstico completo" in result.out
    assert metadata.version("pc-diagnostic") in result.out
    assert ".".join(map(str, sys.version_info[:3])) in result.out
    assert all(c.isprintable() or c == "\n" for c in result.out)


def test_skip_storage_does_not_start_the_collector(monkeypatch, capsys, report):
    from pc_diagnostic.collectors import cpu, memory, storage, system

    for module, name, value in (
        (system, "collect_system", report.system),
        (cpu, "collect_cpu", report.cpu),
        (memory, "collect_memory", report.memory),
    ):
        monkeypatch.setattr(module, name, Mock(return_value=value))
    forbidden = Mock(side_effect=AssertionError("Storage must not run"))
    monkeypatch.setattr(storage, "collect_storage", forbidden)

    assert cli.main(["--skip-storage"]) == 0
    result = capsys.readouterr()
    assert "somente leitura" in result.err
    assert "Coleta ignorada por solicitação" in result.out
    assert "Diagnóstico sem armazenamento" in result.out
    assert "Diagnóstico parcial" not in result.out
    forbidden.assert_not_called()
    system.collect_system.assert_called_once()
    cpu.collect_cpu.assert_called_once()
    memory.collect_memory.assert_called_once()
    skipped = cli.run_diagnostic(skip_storage=True)
    assert skipped.storage_skipped and skipped.storage is None and not skipped.issues
    forbidden.assert_not_called()


def test_partial_report_exits_successfully(monkeypatch, capsys, report):
    from dataclasses import replace

    issue = DiagnosticIssue("storage", IssueKind.OPERATIONAL_ERROR)
    partial = replace(report, storage=None, issues=(issue,))
    monkeypatch.setattr(cli, "run_diagnostic", Mock(return_value=partial))
    assert cli.main([]) == 0
    output = capsys.readouterr().out
    assert "Diagnóstico parcial" in output
    assert "falha operacional" in output
    assert "ignorada" not in output


@pytest.mark.parametrize("option", ["--help", "-h", "--version"])
def test_information_options_leave_collectors_unloaded(option):
    # Use a fresh interpreter because other tests import collectors directly.
    code = """
import sys
from pc_diagnostic.cli.main import main
try:
    main([sys.argv[1]])
except SystemExit as stop:
    assert stop.code == 0
else:
    raise AssertionError("Expected argparse to exit")
assert "psutil" not in sys.modules
assert "pc_diagnostic.collectors" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, option],
        capture_output=True,
        check=True,
        encoding="utf-8",
        env={**os.environ, "FORCE_COLOR": "1"},
    )
    assert not result.stderr
    assert "\x1b" not in result.stdout
    if option == "--version":
        assert (
            result.stdout.strip()
            == f"PC Diagnostic {metadata.version('pc-diagnostic')}"
        )
    else:
        assert "--skip-storage" in result.stdout
        assert "Opções" in result.stdout


@pytest.mark.parametrize("option", ["--skip", "--bad=\x1b[31mprivate", "/home/private"])
def test_invalid_arguments_are_safe(monkeypatch, capsys, option):
    probe = Mock(side_effect=AssertionError("Unexpected diagnostic"))
    monkeypatch.setattr(cli, "run_diagnostic", probe)
    with pytest.raises(SystemExit) as stop:
        cli.main([option])
    assert stop.value.code == 2
    probe.assert_not_called()
    result = capsys.readouterr()
    assert not result.out and "--help" in result.err
    assert "private" not in result.err and "\x1b" not in result.err


@pytest.mark.parametrize(
    "error",
    [
        OSError("private"),
        ModuleNotFoundError("private", name="psutil"),
    ],
)
def test_known_fatal_errors_are_safe(monkeypatch, capsys, error):
    monkeypatch.setattr(cli, "run_diagnostic", Mock(side_effect=error))
    assert cli.main([]) == 1
    result = capsys.readouterr()
    assert not result.out
    assert "Falha" in result.err and "private" not in result.err
    assert "Traceback" not in result.err


def test_package_metadata_missing(monkeypatch, capsys):
    monkeypatch.setattr(
        cli.metadata,
        "version",
        Mock(side_effect=metadata.PackageNotFoundError("private")),
    )
    monkeypatch.setattr(cli, "run_diagnostic", Mock(side_effect=AssertionError))
    assert cli.main(["--version"]) == 1
    result = capsys.readouterr()
    assert not result.out and "Reinstale" in result.err and "private" not in result.err


@pytest.mark.parametrize("error", [TypeError("bug"), ModuleNotFoundError(name="other")])
def test_unexpected_errors_propagate(monkeypatch, error):
    monkeypatch.setattr(cli, "run_diagnostic", Mock(side_effect=error))
    with pytest.raises(type(error)):
        cli.main([])


def test_installed_entry_point():
    (entry,) = (
        item
        for item in metadata.distribution("pc-diagnostic").entry_points
        if item.group == "console_scripts" and item.name == "pc-diagnostic"
    )
    assert entry.load() is cli.main


def test_module_execution():
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "pc_diagnostic", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert not result.stderr
    assert result.stdout.strip() == f"PC Diagnostic {metadata.version('pc-diagnostic')}"


def test_windows_letter_survives_without_location_or_identity_leak(monkeypatch):
    from pc_diagnostic.collectors import storage

    kernel = Mock()
    kernel.GetLogicalDrives.return_value = 1 << 3
    kernel.GetDriveTypeW.return_value = 3
    monkeypatch.setattr(storage, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(storage, "_windows_kernel", lambda: kernel)
    monkeypatch.setattr(storage, "_windows_filesystem", lambda *_: "NTFS")
    usage = Mock(side_effect=PermissionError("private"))
    monkeypatch.setattr(storage.psutil, "disk_usage", usage)
    issues = []
    (volume,) = storage.collect_storage(issues)
    assert volume.volume_id == "volume_1" and volume.display_label == "D:"
    assert volume.total_bytes is None
    assert issues == [
        DiagnosticIssue("storage.volume_1.usage", IssueKind.ACCESS_DENIED)
    ]
    assert "private" not in repr((volume, issues))
    usage.assert_called_once_with("D:\\")
