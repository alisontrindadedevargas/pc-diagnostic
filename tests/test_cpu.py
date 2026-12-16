import sys
from contextlib import nullcontext
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from pc_diagnostic.collectors import cpu
from pc_diagnostic.models import CpuInfo, IssueKind


def test_global_cpu_sample(monkeypatch):
    count = Mock(side_effect=[4, 8])
    percent = Mock(return_value=0.0)
    monkeypatch.setattr(cpu, "_model", lambda: "Example CPU")
    monkeypatch.setattr(cpu.psutil, "cpu_count", count)
    monkeypatch.setattr(cpu.psutil, "cpu_freq", lambda: SimpleNamespace(current=1800.5))
    monkeypatch.setattr(cpu.psutil, "cpu_percent", percent)
    issues = []
    assert cpu.collect_cpu(issues) == CpuInfo("Example CPU", 4, 8, 1800.5, 0.0)
    assert count.call_args_list == [call(logical=False), call(logical=True)]
    percent.assert_called_once_with(interval=0.1)
    assert not issues


@pytest.mark.parametrize("freq", [None, SimpleNamespace(current=0)])
def test_optional_metrics_missing(monkeypatch, freq):
    monkeypatch.setattr(cpu, "_model", Mock(side_effect=FileNotFoundError("private")))
    monkeypatch.setattr(cpu.psutil, "cpu_count", lambda logical: 8 if logical else None)
    monkeypatch.setattr(cpu.psutil, "cpu_freq", lambda: freq)
    monkeypatch.setattr(cpu.psutil, "cpu_percent", lambda interval: 73.5)
    issues = []
    assert cpu.collect_cpu(issues) == CpuInfo(None, None, 8, None, 73.5)
    assert {issue.field for issue in issues} == {
        "cpu.model",
        "cpu.physical_cores",
        "cpu.frequency_mhz",
    }
    assert all(issue.kind == IssueKind.UNAVAILABLE for issue in issues)


def test_linux_model_does_not_include_other_cpuinfo_fields(monkeypatch):
    data = StringIO("model name : Example CPU  \nSerial : PRIVATE\n")
    monkeypatch.setattr(cpu, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(cpu.Path, "open", lambda *a, **kw: data)
    assert cpu._model() == "Example CPU"


def test_windows_reads_only_processor_name(monkeypatch):
    registry = Mock()
    registry.OpenKey.return_value = nullcontext("processor")
    registry.QueryValueEx.return_value = (" Sample processor ", 1)
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(cpu, "sys", SimpleNamespace(platform="win32"))
    assert cpu._model() == "Sample processor"
    registry.QueryValueEx.assert_called_once_with("processor", "ProcessorNameString")
