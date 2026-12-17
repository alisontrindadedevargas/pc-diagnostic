import sys
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from pc_diagnostic.cli.formatter import format_report
from pc_diagnostic.collectors import system
from pc_diagnostic.models import DiagnosticIssue, IssueKind, SystemInfo
from pc_diagnostic.reports.presentation import general

REG_DWORD = 4
REG_SZ = 1


@pytest.fixture
def registry(monkeypatch):
    windows = SimpleNamespace(platform_version=(10, 0, 12000), build=12001)
    monkeypatch.setattr(
        system,
        "sys",
        SimpleNamespace(platform="win32", getwindowsversion=lambda: windows),
    )
    monkeypatch.setattr(system.sysconfig, "get_platform", lambda: "win-amd64")
    monkeypatch.setattr(system.psutil, "boot_time", lambda: 40.5)
    monkeypatch.setattr(system, "time", SimpleNamespace(time=lambda: 50.9))
    values = {
        "CurrentMajorVersionNumber": (10, REG_DWORD),
        "CurrentMinorVersionNumber": (0, REG_DWORD),
        "CurrentBuildNumber": ("12345", REG_SZ),
    }

    def query(key, name):
        if name not in key:
            raise FileNotFoundError(name)
        return key[name]

    module = SimpleNamespace(
        HKEY_LOCAL_MACHINE=object(),
        KEY_QUERY_VALUE=1,
        KEY_WOW64_64KEY=256,
        REG_DWORD=REG_DWORD,
        REG_SZ=REG_SZ,
        OpenKey=Mock(return_value=nullcontext(values)),
        QueryValueEx=Mock(side_effect=query),
    )
    monkeypatch.setitem(sys.modules, "winreg", module)
    return module, values


def test_windows_system(registry):
    module, values = registry
    issues = []
    assert system.collect_system(issues) == SystemInfo(
        "Windows", "10.0.12345", "AMD64", 10
    )
    assert not issues
    module.OpenKey.assert_called_once_with(
        module.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
        0,
        module.KEY_QUERY_VALUE | module.KEY_WOW64_64KEY,
    )
    assert module.QueryValueEx.call_args_list == [call(values, name) for name in values]


def test_windows_build_not_kernel32(registry, sample_report):
    issues = []
    info = system.collect_system(issues)
    assert info.version == "10.0.12345"
    report = replace(sample_report, system=info)
    cli = format_report(report, version="test", python_version="3.11")
    assert "Versão do sistema 10.0.12345" in " ".join(cli.split())
    assert ("Versão", info.version) in general(report).tables[0].rows


@pytest.mark.parametrize(
    ("major", "minor", "build", "expected"),
    [(6, 3, "9600", "6.3.9600"), (10, 0, "19045", "10.0.19045")],
)
def test_windows_version_components(registry, major, minor, build, expected):
    module, values = registry
    values["CurrentMajorVersionNumber"] = (major, module.REG_DWORD)
    values["CurrentMinorVersionNumber"] = (minor, module.REG_DWORD)
    values["CurrentBuildNumber"] = (build, module.REG_SZ)
    assert system._version() == expected


def assert_version_failure(kind):
    issues = []
    assert system.collect_system(issues) == SystemInfo("Windows", None, "AMD64", 10)
    assert issues == [DiagnosticIssue("system.version", kind)]


@pytest.mark.parametrize(
    "field",
    ["CurrentMajorVersionNumber", "CurrentMinorVersionNumber", "CurrentBuildNumber"],
)
def test_missing_windows_version_field(registry, field):
    _, values = registry
    del values[field]
    assert_version_failure(IssueKind.UNAVAILABLE)


@pytest.mark.parametrize(
    ("field", "value", "kind"),
    [
        ("CurrentMajorVersionNumber", 10, REG_SZ),
        ("CurrentMinorVersionNumber", 0, REG_SZ),
        ("CurrentBuildNumber", "12345", REG_DWORD),
        ("CurrentMajorVersionNumber", "10", REG_DWORD),
        ("CurrentMajorVersionNumber", True, REG_DWORD),
        ("CurrentMajorVersionNumber", 0, REG_DWORD),
        ("CurrentMajorVersionNumber", 2**32, REG_DWORD),
        ("CurrentMinorVersionNumber", False, REG_DWORD),
        ("CurrentMinorVersionNumber", -1, REG_DWORD),
        ("CurrentMinorVersionNumber", 2**32, REG_DWORD),
        ("CurrentBuildNumber", 12345, REG_SZ),
        ("CurrentBuildNumber", "", REG_SZ),
        ("CurrentBuildNumber", "0", REG_SZ),
        ("CurrentBuildNumber", "01234", REG_SZ),
        ("CurrentBuildNumber", "123.4", REG_SZ),
        ("CurrentBuildNumber", "12345\n", REG_SZ),
        ("CurrentBuildNumber", "1２3", REG_SZ),
        ("CurrentBuildNumber", "4294967296", REG_SZ),
        ("CurrentBuildNumber", "9" * 5000, REG_SZ),
    ],
)
def test_invalid_windows_version(registry, field, value, kind):
    _, values = registry
    values[field] = (value, kind)
    assert_version_failure(IssueKind.UNAVAILABLE)


@pytest.mark.parametrize(
    ("error", "kind"),
    [
        (PermissionError, IssueKind.ACCESS_DENIED),
        (FileNotFoundError, IssueKind.UNAVAILABLE),
        (OSError, IssueKind.OPERATIONAL_ERROR),
    ],
)
@pytest.mark.parametrize("operation", ["OpenKey", "QueryValueEx"])
def test_windows_registry_error(registry, operation, error, kind):
    module, _ = registry
    getattr(module, operation).side_effect = error("private")
    assert_version_failure(kind)


def test_missing_winreg(registry, monkeypatch):
    monkeypatch.setitem(sys.modules, "winreg", None)
    assert_version_failure(IssueKind.UNAVAILABLE)


def test_linux_excludes_local_build_label_and_handles_clock_skew(monkeypatch):
    monkeypatch.setattr(system, "_windows_version", Mock(side_effect=AssertionError))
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
