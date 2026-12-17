"""Synthetic device reports and documented exit bit combinations."""

import json

import pytest

from pc_diagnostic.storage_health.models import Device, Health, Operation
from pc_diagnostic.storage_health.parser import MAX_BYTES, discovery, result

ATA = Device("/dev/sda", "ata", "ATA")
NVME = Device("/dev/nvme0", "nvme", "NVMe")
LOG = "nvme_smart_health_information_log"


def read(doc, device=ATA):
    return result(json.dumps(doc).encode(), doc["smartctl"]["exit_status"], device)


def test_sata_optional_firmware_and_zeros(smart_data):
    doc = smart_data()
    del doc["firmware_version"]
    doc["temperature"]["current"] = 0
    doc["power_on_time"]["hours"] = 0
    doc["power_cycle_count"] = 0
    report = read(doc)
    assert report.operation == Operation.COMPLETE and report.health == Health.PASSED
    r = report.reading
    assert r.firmware is None and (r.hours, r.cycles, r.temperature) == (0, 0, 0)
    assert r.model == "Demo SSD SATA 1 TB" and r.capacity == 10**12
    a = r.attributes[0]
    assert (a.identifier, a.name, a.value, a.worst, a.threshold, a.raw, a.failure) == (
        5,
        "Reallocated_Sector_Ct",
        100,
        99,
        10,
        0,
        "",
    )


@pytest.mark.parametrize(
    ("failure", "health"), [("now", Health.CRITICAL), ("past", Health.WARNING)]
)
def test_ata_hdd_failures(smart_data, failure, health):
    doc = smart_data()
    doc.update(model_name="Demo HDD", rotation_rate=7200)
    row = doc["ata_smart_attributes"]["table"][0]
    row["when_failed"] = failure
    report = read(doc)
    assert report.health == health
    assert report.reading.attributes[0].failure == failure


@pytest.mark.parametrize("index", [0, 4, 5])
def test_only_known_sector_pairs(smart_data, index):
    doc = smart_data()
    row = doc["ata_smart_attributes"]["table"][index]
    row["raw"]["value"] = 3
    assert read(doc).health == Health.WARNING
    row["name"] = "Vendor_private"
    report = read(doc)
    assert report.health == Health.UNKNOWN
    assert "Vendor_private" not in repr(report)
    assert report.reading.attributes[index].raw == 3


def test_contradictory_threshold(smart_data):
    doc = smart_data()
    doc["ata_smart_attributes"]["table"][0]["worst"] = 4
    assert read(doc).health == Health.WARNING
    assert read(doc).operation == Operation.PARTIAL


@pytest.mark.parametrize(
    ("code", "health"),
    [
        (1, Health.UNKNOWN),
        (2, Health.UNKNOWN),
        (4, Health.UNKNOWN),
        (8, Health.CRITICAL),
        (16, Health.CRITICAL),
        (32, Health.WARNING),
        (64, Health.WARNING),
        (128, Health.WARNING),
        (4 | 8 | 32, Health.CRITICAL),
        (2 | 4 | 16, Health.CRITICAL),
        (4 | 64, Health.WARNING),
    ],
)
def test_bitmask(smart_data, code, health):
    doc = smart_data(code=code)
    report = read(doc)
    assert report.health == health
    assert report.reading.temperature == 34
    if code & 7:
        assert report.operation != Operation.COMPLETE


def test_partial_failure_and_absent_fields(smart_data):
    doc = smart_data(code=4)
    doc["smart_status"]["passed"] = False
    del doc["ata_smart_attributes"], doc["temperature"]
    r = read(doc)
    assert (r.operation, r.health) == (Operation.PARTIAL, Health.CRITICAL)
    assert r.reading.temperature is None and r.reading.hours == 1250
    del doc["smart_status"]
    assert read(doc).health == Health.UNKNOWN


def test_disabled_smart(smart_data):
    doc = smart_data()
    doc["smart_support"]["enabled"] = False
    assert read(doc).operation == Operation.UNSUPPORTED
    assert read(doc).health == Health.UNKNOWN


@pytest.mark.parametrize(
    ("msg", "state"),
    [
        ("Permission denied", Operation.DENIED),
        ("Access is denied", Operation.DENIED),
        ("Device not found", Operation.UNAVAILABLE),
        ("STANDBY mode", Operation.UNAVAILABLE),
    ],
)
def test_open_errors_and_sleep(msg, state):
    doc = {
        "json_format_version": [1, 0],
        "smartctl": {
            "exit_status": 2,
            "messages": [{"string": msg + " private", "severity": "error"}],
        },
    }
    report = read(doc)
    assert report.operation == state and report.reading is None
    assert "private" not in repr(report)
    doc["device"] = {"name": "/dev/sda", "type": "ata", "protocol": "ATA"}
    assert read(doc).reading is None


@pytest.mark.parametrize(
    ("used", "health"),
    [
        (0, Health.PASSED),
        (99, Health.PASSED),
        (100, Health.WARNING),
        (123, Health.WARNING),
        (255, Health.WARNING),
    ],
)
def test_nvme_wear(smart_data, used, health):
    doc = smart_data("nvme")
    doc[LOG]["percentage_used"] = used
    doc["nvme_total_capacity"] = doc.pop("user_capacity")["bytes"]
    report = read(doc, NVME)
    assert report.health == health and report.reading.nvme.used == used
    assert report.reading.nvme.media_errors == 0
    assert report.reading.capacity == 2 * 10**12
    assert not report.reading.attributes


@pytest.mark.parametrize("mask", [1, 2, 4, 8, 16, 32, 64, 128, 15])
def test_critical_nvme(smart_data, mask):
    doc = smart_data("nvme", 4)
    doc[LOG]["critical_warning"] = mask
    report = read(doc, NVME)
    assert report.health == Health.CRITICAL and report.operation == Operation.PARTIAL
    assert report.notices
    doc["smart_status"]["nvme"]["value"] = mask
    del doc[LOG]
    assert read(doc, NVME).health == Health.CRITICAL


def test_no_ata_bit_or_generic_temperature_threshold_on_nvme(smart_data):
    doc = smart_data("nvme", 16)
    assert read(doc, NVME).health == Health.UNKNOWN
    doc["smartctl"]["exit_status"] = 0
    doc["temperature"]["current"] = doc[LOG]["temperature"] = 87
    assert read(doc, NVME).health == Health.PASSED
    doc[LOG]["media_errors"] = 2**72
    assert read(doc, NVME).health == Health.WARNING
    doc[LOG]["media_errors"] = 0
    doc[LOG]["available_spare"] = 0
    assert read(doc, NVME).health == Health.WARNING


@pytest.mark.parametrize(
    ("field", "invalid"),
    [
        ("available_spare", 101),
        ("critical_warning", -1),
        ("percentage_used", 256),
        ("unsafe_shutdowns", True),
        ("media_errors", 1.5),
        ("percentage_used", "7"),
    ],
)
def test_uninterpretable_is_not_passed(smart_data, field, invalid):
    doc = smart_data("nvme")
    doc[LOG][field] = invalid
    assert read(doc, NVME).health == Health.UNKNOWN
    assert read(doc, NVME).operation == Operation.PARTIAL


def test_privacy(smart_data):
    doc = smart_data()
    for key in ("serial_number", "wwn", "eui64", "nguid", "hostname", "unused"):
        doc[key] = "PRIVATE"
    doc["model_name"] = "Drive PRIVATE"
    doc["firmware_version"] = "C:/PRIVATE"
    doc["device"]["info_name"] = "PRIVATE"
    doc["ata_smart_attributes"]["table"][0]["raw"]["string"] = "PRIVATE"
    doc["smartctl"]["messages"] = [{"string": "PRIVATE"}]
    report = read(doc)
    assert "PRIVATE" not in repr(report)
    assert report.reading.model is report.reading.firmware is None


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"[]",
        b"{",
        b"\xff",
        b" " * (MAX_BYTES + 1),
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_invalid_bytes(data):
    assert result(data, 0, ATA).operation == Operation.INVALID
    assert discovery(data, 0).operation == Operation.INVALID


@pytest.mark.parametrize(
    "bad",
    [
        b'"x":NaN',
        b'"x":Infinity',
        b'"x":1e999',
        b'"x":{"a":1,"a":2}',
        b'"x":' + b"[" * 15 + b"]" * 15,
        b'"x":"' + b"x" * 1025 + b'"',
        b'"x":' + b"9" * 100,
        b'"x":[' + b"0," * 256 + b"1]",
    ],
)
def test_unknown_fields_are_also_bounded(smart_data, bad):
    raw = json.dumps(smart_data()).encode()
    assert result(b"{" + bad + b"," + raw[1:], 0, ATA).operation == Operation.INVALID


@pytest.mark.parametrize("version", [[2, 0], [True, 0], [1, 1], "1.0", None])
def test_format_version(smart_data, version):
    doc = smart_data()
    doc["json_format_version"] = version
    assert read(doc).operation == Operation.INVALID


def test_mismatch_and_structures(smart_data):
    doc = smart_data()
    assert result(json.dumps(doc).encode(), 8, ATA).operation == Operation.INVALID
    assert read(doc, NVME).operation == Operation.INVALID
    doc["device"]["name"] = "/dev/sdb"
    assert read(doc).operation == Operation.INVALID
    for invalid in (
        [{}],
        None,
        {},
        [1],
        smart_data()["ata_smart_attributes"]["table"] * 2,
    ):
        doc = smart_data()
        doc["ata_smart_attributes"]["table"] = invalid
        assert read(doc).operation == Operation.INVALID


def test_conflicting_nvme_sources_keep_warning(smart_data):
    doc = smart_data("nvme")
    doc["smart_status"]["nvme"]["value"] = 4
    report = read(doc, NVME)
    assert report.reading.nvme.warning == 4
    assert report.health == Health.CRITICAL
    assert report.operation == Operation.PARTIAL


def test_error_message_never_yields_approved_or_discloses_text(smart_data):
    doc = smart_data()
    doc["smartctl"]["messages"] = [{"severity": "error", "string": "private"}]
    report = read(doc)
    assert report.operation == Operation.PARTIAL
    assert report.health == Health.UNKNOWN
    assert "private" not in repr(report)


def test_failed_discovery_does_not_authorize_a_device(smart_data):
    doc = smart_data("scan", 2)
    found = discovery(json.dumps(doc).encode(), 2)
    assert found.operation == Operation.UNAVAILABLE and not found.devices
