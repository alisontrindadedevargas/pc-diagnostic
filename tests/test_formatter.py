from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from pc_diagnostic.cli.formatter import format_report
from pc_diagnostic.models import (
    CpuInfo,
    DiagnosticIssue,
    DiagnosticReport,
    IssueKind,
    MemoryInfo,
    StorageVolume,
    SystemInfo,
)

GIB = 1024**3


@pytest.fixture
def report():
    return DiagnosticReport(
        collected_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        system=SystemInfo("Windows", "10.0", "AMD64", 93784),
        cpu=CpuInfo("Exemplo", 4, 8, 3200.0, 12.5),
        memory=MemoryInfo(16 * GIB, 10 * GIB, 37.5),
        storage=(
            StorageVolume(
                "volume_1", "NTFS", 256 * GIB, 64 * GIB, 192 * GIB, 25.0, "C:"
            ),
        ),
        issues=(),
    )


def render(report):
    return format_report(report, version="1.2.3", python_version="3.11.0")


def test_complete_report(report):
    text = render(report)
    for expected in (
        "PC Diagnostic 1.2.3",
        "02/01/2026 03:04:05 UTC",
        "Diagnóstico completo",
        "Windows",
        "10.0",
        "AMD64",
        "3.11.0",
        "1 dia e 02:03:04",
        "Exemplo",
        "3200,0 MHz",
        "12,5%",
        "16,00 GiB",
        "10,00 GiB",
        "37,5%",
        "Volume 1 (C:)",
        "NTFS",
        "256,00 GiB",
        "64,00 GiB",
        "192,00 GiB",
        "25,0%",
        "não indicam a saúde física",
        "Nenhuma ocorrência",
    ):
        assert expected in text
    assert "Indisponível" not in text
    assert all(c.isprintable() or c == "\n" for c in text)


def test_timestamp_is_rendered_in_utc(report):
    timestamp = datetime(2026, 1, 1, 23, 0, tzinfo=timezone(timedelta(hours=-3)))
    assert "02/01/2026 02:00:00 UTC" in render(replace(report, collected_at=timestamp))


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "00:00:00"),
        (3661, "01:01:01"),
        (172803, "2 dias e 00:00:03"),
        (None, "Indisponível"),
    ],
)
def test_uptime(report, seconds, expected):
    assert expected in render(
        replace(report, system=replace(report.system, uptime_seconds=seconds))
    )


def test_bytes_and_supplied_percentages(report):
    volume = StorageVolume("volume_1", "ext4", 2 * GIB, GIB // 2, GIB, 33.3)
    memory = MemoryInfo(2 * GIB, GIB // 4, 87.6)
    text = render(replace(report, memory=memory, storage=(volume,)))
    for expected in ("2,00 GiB", "0,50 GiB", "0,25 GiB", "33,3%", "87,6%"):
        assert expected in text
    assert "25,0%" not in text and "87,5%" not in text


def test_small_capacity_and_zero_remain_distinct(report):
    empty = StorageVolume("volume_1", "ext4", 1, 0, 1, 0.0)
    cpu = replace(report.cpu, usage_percent=0.0)
    text = render(replace(report, cpu=cpu, storage=(empty,)))
    assert text.count("0,0%") == 2 and "0,00 GiB" in text
    assert "< 0,01 GiB" in text and "Indisponível" not in text


@pytest.mark.parametrize("field", ["system", "cpu", "memory", "storage"])
def test_missing_section_is_partial(report, field):
    text = render(replace(report, **{field: None}))
    assert "Diagnóstico parcial" in text
    assert "Indisponível" in text and "None" not in text
    assert "ignorada" not in text


def test_missing_fields_are_not_zero(report):
    cpu = replace(report.cpu, physical_cores=None, frequency_mhz=None)
    volume = StorageVolume("volume_1", "ext4")
    text = render(replace(report, cpu=cpu, storage=(volume,)))
    assert text.count("Indisponível") == 6
    assert "  0,00 GiB" not in text and "  0 MHz" not in text
    assert "Diagnóstico parcial" in text


def test_empty_storage_is_not_intentional_omission(report):
    text = render(replace(report, storage=()))
    assert "Nenhum volume local elegível" in text and "Diagnóstico parcial" in text


def test_omission_can_coexist_with_unrelated_issues(report):
    issue = DiagnosticIssue("cpu.model", IssueKind.UNAVAILABLE)
    text = render(replace(report, storage=None, storage_skipped=True, issues=(issue,)))
    assert "Diagnóstico parcial" in text and "Coleta ignorada" in text
    assert "Modelo da CPU - informação indisponível" in text


def test_repeated_issues_are_grouped_without_changing_the_report(report):
    denied = DiagnosticIssue("storage.volume_1.usage", IssueKind.ACCESS_DENIED)
    issues = (denied, denied, DiagnosticIssue("cpu", IssueKind.OPERATIONAL_ERROR))
    partial = replace(report, issues=issues)
    text = render(partial)
    assert "Uso do volume 1 - acesso negado (2 vezes)" in text
    assert text.count("acesso negado") == 1
    assert "Processador - falha operacional" in text
    assert partial.issues == issues


@pytest.mark.parametrize(
    "label",
    ["C:\\", "C:\\Users\\private", "/home/private", "label", "AB:", "\x1bD:", "D:\n"],
)
def test_unsafe_labels_are_rejected(label):
    with pytest.raises(ValueError, match="drive letter") as exc:
        StorageVolume("volume_1", "NTFS", display_label=label)
    assert label not in str(exc.value)


def test_paths_identifiers_and_controls_are_not_printed(report):
    volumes = (
        StorageVolume("/home/private", "ext4"),
        StorageVolume("serial-private", "xfs"),
    )
    issues = (DiagnosticIssue("/private/dir", IssueKind.UNAVAILABLE),)
    cpu = replace(report.cpu, model="private\x1b[31m\nforged")
    text = render(replace(report, storage=volumes, issues=issues, cpu=cpu))
    assert "Volume 1" in text and "Volume 2" in text
    assert "private" not in text and "forged" not in text and "\x1b" not in text
    assert "C:" not in text and "serial" not in text
