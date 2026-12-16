from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pc_diagnostic.collectors import system
from pc_diagnostic.models import DiagnosticIssue, IssueKind, SystemInfo


def test_windows_system(monkeypatch):
    windows = SimpleNamespace(platform_version=(10, 0, 12345))
    monkeypatch.setattr(
        system,
        "sys",
        SimpleNamespace(platform="win32", getwindowsversion=lambda: windows),
    )
    monkeypatch.setattr(system.sysconfig, "get_platform", lambda: "win-amd64")
    monkeypatch.setattr(system.psutil, "boot_time", lambda: 40.5)
    monkeypatch.setattr(system, "time", SimpleNamespace(time=lambda: 50.9))
    issues = []
    assert system.collect_system(issues) == SystemInfo(
        "Windows", "10.0.12345", "AMD64", 10
    )
    assert not issues


def test_linux_excludes_local_build_label_and_handles_clock_skew(monkeypatch):
    monkeypatch.setattr(system, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(system.Path, "read_text", lambda *a, **kw: "6.8.0-private")
    monkeypatch.setattr(
        system.sysconfig, "get_config_var", lambda _: "x86_64-linux-gnu"
    )
    monkeypatch.setattr(system.psutil, "boot_time", lambda: 200)
    monkeypatch.setattr(system, "time", SimpleNamespace(time=lambda: 100))
    issues = []
    assert system.collect_system(issues) == SystemInfo("Linux", "6.8.0", "x86_64", None)
    assert issues == [DiagnosticIssue("system.uptime_seconds", IssueKind.UNAVAILABLE)]


def test_failed_version_preserves_uptime(monkeypatch):
    def denied():
        raise PermissionError("private")

    monkeypatch.setattr(system, "_version", denied)
    monkeypatch.setattr(system, "_architecture", lambda: None)
    monkeypatch.setattr(system, "_uptime", lambda: 0)
    monkeypatch.setattr(system, "sys", SimpleNamespace(platform="linux"))
    issues = []
    assert system.collect_system(issues) == SystemInfo("Linux", None, None, 0)
    assert [issue.kind for issue in issues] == [
        IssueKind.ACCESS_DENIED,
        IssueKind.UNAVAILABLE,
    ]


@pytest.mark.parametrize(
    ("platform", "message"),
    [("linux", "unexpected bug"), ("win32", "line 'btime' not found in /proc/stat")],
)
def test_uptime_propagates_unrelated_failures(monkeypatch, platform, message):
    monkeypatch.setattr(system, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(
        system.psutil, "boot_time", Mock(side_effect=RuntimeError(message))
    )
    with pytest.raises(RuntimeError):
        system._uptime()
