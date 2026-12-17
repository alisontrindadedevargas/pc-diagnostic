"""Report projections and file publication, without GUI or live providers."""

import os
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime

import pytest

from pc_diagnostic.inventory.models import Board, measured
from pc_diagnostic.monitoring.models import Metrics, Sample
from pc_diagnostic.monitoring.session import Session
from pc_diagnostic.reports import presentation as fmt
from pc_diagnostic.reports.destination import destination, fingerprint, save
from pc_diagnostic.reports.models import Topic
from pc_diagnostic.reports.snapshot import Results
from pc_diagnostic.sensors.models import Category, Kind, Reading, Source, State
from pc_diagnostic.sensors.models import Sample as SensorSample
from pc_diagnostic.sensors.session import Session as SensorSession
from pc_diagnostic.storage_health import parser
from pc_diagnostic.storage_health.models import Device, Health, Operation, Result

NOW = datetime(2026, 1, 3, 4, 5, 6, tzinfo=UTC)
DATA = b"%PDF-test\n%%EOF\n"


def test_selection_and_frozen_history(sample_report, inventory_report):
    results = Results()
    with pytest.raises(ValueError):
        results.select([])
    with pytest.raises(ValueError):
        results.select([Topic.SENSORS])
    results.record(fmt.inventory(inventory_report))
    results.record(fmt.general(sample_report))
    snapshot = results.select([Topic.GENERAL])
    assert len(snapshot.sections) == 1 and snapshot.generated_at.tzinfo is UTC
    assert snapshot.sections[0].timestamp == sample_report.collected_at
    with pytest.raises(FrozenInstanceError):
        snapshot.sections = ()
    with pytest.raises(TypeError):
        snapshot.sections[0].tables[0].rows[0][0] = "bad"
    results.retain(Topic.GENERAL)
    assert results.get(Topic.GENERAL).previous
    assert not snapshot.sections[0].previous
    assert [
        s.topic for s in results.select([Topic.INVENTORY, Topic.GENERAL]).sections
    ] == [Topic.GENERAL, Topic.INVENTORY]


@pytest.mark.parametrize(
    "value",
    [
        "DESKTOP-AA11111",
        "C:\\Users\\Private",
        "/home/secret",
        "<img src='x'>",
        "usuario@example.net",
        "00:11:22:33:44:55",
        "10.0.1.1",
        "fe80::dead",
        "UUID aa132",
        "serial 123",
        "userName User",
        "HOSTNAME Box",
        "token ABC",
        "password=ABC",
        "aaa\nbbb",
        "e01fef92-0cdd-4edc-a893-61b1f67caceb",
    ],
)
def test_projection_privacy(sample_report, inventory_report, value):
    report = replace(sample_report, cpu=replace(sample_report.cpu, model=value))
    inventory = replace(
        inventory_report, boards=measured((Board(value, value, value),))
    )
    assert dict(fmt.general(report).tables[0].rows)["Processador"] == "Indisponível"
    assert value not in str(fmt.inventory(inventory))
    assert "DEMO-16" not in str(fmt.inventory(inventory))


def test_partial_and_skipped(sample_report):
    cpu = replace(sample_report.cpu, usage_percent=0)
    report = fmt.general(
        replace(sample_report, cpu=cpu, memory=None, storage_skipped=True, storage=None)
    )
    data = dict(report.tables[0].rows)
    assert data["Uso da CPU"] == "0%" and data["RAM total"] == "Indisponível"
    assert data["Volumes"] == "Coleta omitida" and "parciais" in report.status
    assert "16,00 GiB" in str(fmt.general(sample_report))


def test_inventory(inventory_report):
    values = str(fmt.inventory(inventory_report))
    for text in (
        "BIOS",
        "Placa-mãe",
        "CPU de teste",
        "GPU de teste",
        "DDR5",
        "WMI",
        "Bateria",
        "76,5%",
        "5200",
        "18/10/2025",
    ):
        assert text in values


def test_entire_session_not_only_chart():
    session = Session()
    for i in range(1, 150):
        metrics = Metrics(0 if i == 1 else 75, None if i == 1 else 1234, 2**30, 0, 100)
        session.add(Sample(i, NOW, i, metrics))
    assert len(session.history) < 149
    result = fmt.monitoring(session, cancelled=True)
    assert dict(result.tables[0].rows)["Amostras recebidas"] == "149"
    assert result.tables[1].rows[0] == ("Uso da CPU", "75%", "0%", "75%")
    assert "parciais" in result.status and "interrompida" in result.status
    session.add(Sample(160, NOW, 170, Metrics(99, 4200, 2**30, 0, 100)))
    assert result.tables[1].rows[0][-1] == "75%"
    assert (
        dict(fmt.monitoring(session, cancelled=False).tables[0].rows)[
            "Lacunas detectadas"
        ]
        == "Sim"
    )


def test_sensor_limits_and_gaps():
    session = SensorSession()
    temp = Reading(1, Category.CPU, "Core 0", Kind.TEMPERATURE, 0, 80, 90)
    fan = Reading(2, Category.OTHER, "Fan", Kind.FAN, 700)
    session.add(SensorSample(1, NOW, 1, Source.LINUX, State.ACTIVE, (temp, fan)))
    session.add(
        SensorSample(2, NOW, 3, Source.LINUX, State.PARTIAL, (replace(temp, value=24),))
    )
    section = fmt.sensors(session, cancelled=False)
    assert "falha" in section.status and "parciais" in section.status
    rows = section.tables[0].rows
    assert "Alto 80 °C" in rows[0][0] and "Crítico 90 °C" in rows[0][0]
    assert rows[0][1:] == ("24 °C", "0 °C", "24 °C")
    assert "ausente" in rows[1][0] and rows[1][1:] == (
        "Indisponível",
        "700 RPM",
        "700 RPM",
    )


@pytest.mark.parametrize("kind", ["ata", "nvme"])
def test_alerts_preserved(kind, smart_data):
    import json

    doc = smart_data(kind, 8)
    doc["smart_status"]["passed"] = False
    doc["serial_number"] = "TST-PRIVATE"
    if kind == "nvme":
        doc["nvme_smart_health_information_log"]["critical_warning"] = 2
    device = parser.discovery(json.dumps(smart_data("scan")).encode(), 0).devices[
        int(kind == "nvme")
    ]
    assert isinstance(device, Device)
    result = parser.result(json.dumps(doc).encode(), 8, device)
    report = fmt.storage(result, NOW)
    assert report.critical and "Crítico" in str(report)
    assert all(message in str(report) for message in result.notices)
    assert "TST-PRIVATE" not in str(report) and device.name not in str(report)
    assert ("0x02" if kind == "nvme" else "Atributo 197") in str(report)


def test_critical_without_reading():
    section = fmt.storage(Result(Operation.PARTIAL, Health.CRITICAL))
    assert section.critical and section.timestamp is None
    assert "Dados parciais" in str(section)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "out.pdf",
        "https://example.com/report",
        "//share/folder/test.pdf",
        r"\\remote\folder\out.pdf",
    ],
)
def test_invalid_destination(name):
    with pytest.raises(ValueError):
        destination(name)


def test_explicit_overwrite_and_stale_consent(tmp_path):
    path = destination(str(tmp_path / "Report"))
    assert path.name == "Report.pdf"
    save(path, DATA)
    with pytest.raises(FileExistsError):
        save(path, DATA + b"\n")
    approved = fingerprint(path)
    path.write_bytes(b"Changed")
    with pytest.raises(FileExistsError):
        save(path, DATA, approved)
    assert path.read_bytes() == b"Changed"
    save(path, DATA, fingerprint(path))
    assert path.read_bytes() == DATA
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("method", ["fsync", "replace"])
def test_write_failure_preserves_existing(tmp_path, method, monkeypatch):
    path = tmp_path / "report.pdf"
    path.write_bytes(b"existing")

    def fail(*args):
        raise PermissionError("private")

    monkeypatch.setattr(os, method, fail)
    with pytest.raises(PermissionError):
        save(path, DATA, fingerprint(path))
    assert path.read_bytes() == b"existing" and list(tmp_path.iterdir()) == [path]


def test_no_incomplete_document(tmp_path):
    with pytest.raises(ValueError):
        save(tmp_path / "report.pdf", b"%PDF-")
    assert not list(tmp_path.iterdir())
