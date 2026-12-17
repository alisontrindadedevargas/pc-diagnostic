"""Synthetic provider trees and socket doubles. No live server or hardware."""

import io
import json
import socket
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from pc_diagnostic.sensors import librehardwaremonitor as lhm
from pc_diagnostic.sensors import linux
from pc_diagnostic.sensors.collector import Registry, samples
from pc_diagnostic.sensors.models import Category, Kind, Source, State
from pc_diagnostic.sensors.protocol import encode
from pc_diagnostic.sensors.providers import ProviderError


def sensor(kind="Temperature", value=0, index=0, **kwargs):
    return {
        "Text": "CPU Package",
        "Type": kind,
        "SensorId": f"/intelcpu/0/{kind.lower()}/{index}",
        "Children": [],
        "RawValue": value,
        "Value": "27,2 °C",
        "ImageURL": "https://invalid.example/image",
        "RawMin": -30,
        "RawMax": 200,
        **kwargs,
    }


def tree(*nodes):
    group = {"Text": "Group", "Children": nodes}
    cpu = {"HardwareId": "/intelcpu/0", "Text": "SERIAL-PRIVATE", "Children": [group]}
    machine = {"Text": "PRIVATE-HOST", "Children": [cpu]}
    return json.dumps({"Text": "Sensor", "Children": [machine]}).encode()


def test_tree_projects_only_allowed_values():
    body = tree(
        sensor(),
        sensor("Voltage", -12.2),
        sensor("Fan", 950),
        sensor("Power", 39),
        sensor("Energy", 100),
        sensor("Control", 30),
        sensor("Other", 2),
    )
    sample = next(samples(Source.WINDOWS, lambda: lhm.parse(body)))
    assert [(r.kind, r.unit, r.value) for r in sample.readings] == [
        (Kind.TEMPERATURE, "°C", 0),
        (Kind.VOLTAGE, "V", -12.2),
        (Kind.FAN, "RPM", 950),
        (Kind.POWER, "W", 39),
    ]
    assert all(r.category == Category.CPU for r in sample.readings)
    assert all(r.high is r.critical is None for r in sample.readings)


@pytest.mark.parametrize("value", [None, True, "12.3", "27,0 °C", "NaN", {}, [], 1e10])
def test_no_coercion(value):
    batch = lhm.parse(tree(sensor(value=value)))
    assert batch.channels[0].value is None
    assert Registry().project(batch) == (State.UNAVAILABLE, ())


def test_missing_raw_value_and_private_labels():
    node = sensor(Text="PRIVATE /dev/serial <img>")
    del node["RawValue"]
    sample = next(
        samples(Source.WINDOWS, lambda: lhm.parse(tree(node, sensor("Fan", 0))))
    )
    assert sample.state == State.PARTIAL
    assert sample.readings[0].value is None
    assert sample.readings[0].name == "Sensor"
    for secret in (b"PRIVATE", b"intelcpu", b"serial", b"invalid.example", b"img"):
        assert secret not in encode(sample)


def test_ambiguous_and_mismatched_identities():
    batch = lhm.parse(
        tree(sensor(), sensor(value=42), sensor(SensorId="/bad"), sensor("Fan", 400))
    )
    state, readings = Registry().project(batch)
    assert state == State.PARTIAL
    assert [r.value for r in readings] == [400]


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b"[]",
        b"\xff",
        b"null",
        b'{"Children":{}}',
        b'{"Children":[null]}',
        b'{"Children":[],"Children":[]}',
        b'{"Children":[],"x":NaN}',
        b'{"Children":[],"x":1e999}',
        tree({"Children": [], "Text": False}),
        tree({"Children": [], "HardwareId": 42}),
    ],
)
def test_bad_tree(body):
    with pytest.raises(ProviderError) as exc:
        lhm.parse(body)
    assert exc.value.state == State.INVALID


@pytest.mark.parametrize(
    "body",
    [
        b" " * (lhm.MAX_BYTES + 1),
        b"[" * 40 + b"]" * 40,
        tree(*[{"Children": []}] * 2049),
    ],
)
def test_tree_limits(body):
    with pytest.raises(ProviderError) as exc:
        lhm.parse(body)
    assert exc.value.state == State.LIMIT


@pytest.fixture
def sock(monkeypatch):
    sock = MagicMock()
    sock.__enter__.return_value = sock
    factory = Mock(return_value=sock)
    monkeypatch.setattr(socket, "socket", factory)
    monkeypatch.setattr(socket, "getaddrinfo", Mock(side_effect=AssertionError))
    monkeypatch.setattr(socket, "gethostbyname", Mock(side_effect=AssertionError))
    monkeypatch.setenv("HTTP_PROXY", "http://invalid.example")
    monkeypatch.setenv("NO_PROXY", "")
    return sock, factory


def response(body, status=200, extra="", length=None):
    size = len(body) if length is None else length
    headers = (
        f"HTTP/1.1 {status} Reason\r\nContent-Type: application/json\r\n"
        f"Content-Length: {size}\r\n{extra}\r\n"
    )
    return io.BytesIO(headers.encode() + body)


@pytest.mark.parametrize("port", [1, 8085, 65535])
def test_only_literal_get(sock, port):
    conn, factory = sock
    conn.makefile.return_value = response(tree(sensor()))
    assert lhm.collect(port).channels[0].value == 0
    factory.assert_called_once_with(socket.AF_INET, socket.SOCK_STREAM)
    conn.settimeout.assert_called_once_with(2.0)
    conn.connect.assert_called_once_with(("127.0.0.1", port))
    conn.sendall.assert_called_once_with(
        (
            f"GET /data.json HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            "Accept: application/json\r\nConnection: close\r\n\r\n"
        ).encode()
    )


@pytest.mark.parametrize(
    "port", [True, None, -1, 0, 65536, "80", "http://example.org", 8085.0]
)
def test_port_validation_precedes_connect(sock, port):
    with pytest.raises(ProviderError):
        lhm.collect(port)
    sock[1].assert_not_called()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, State.AUTH),
        (403, State.AUTH),
        (301, State.INVALID),
        (302, State.INVALID),
        (307, State.INVALID),
        (404, State.INVALID),
        (500, State.INVALID),
    ],
)
def test_no_redirect_or_credentials(sock, status, expected):
    conn, factory = sock
    conn.makefile.return_value = response(
        b"PRIVATE", status, "Location: http://example.org\r\n"
    )
    with pytest.raises(ProviderError) as exc:
        lhm.collect(8085)
    assert exc.value.state == expected and "PRIVATE" not in str(exc.value)
    factory.assert_called_once()
    conn.sendall.assert_called_once()


@pytest.mark.parametrize(
    "stream",
    [
        response(b"{}", length=lhm.MAX_BYTES + 1),
        response(b'{"Children":[]}', length=100),
        response(b"{}", extra="Content-Length: 2\r\n"),
        response(tree(sensor()), extra="Transfer-Encoding: chunked\r\n"),
        response(tree(sensor()), extra="Content-Encoding: gzip\r\n"),
        io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{}"),
        io.BytesIO(
            b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 2\r\n\r\n{}"
        ),
        io.BytesIO(b"NOT HTTP"),
    ],
)
def test_invalid_http(sock, stream):
    sock[0].makefile.return_value = stream
    with pytest.raises(ProviderError):
        lhm.collect(8085)


@pytest.mark.parametrize(
    ("error", "state"),
    [(ConnectionRefusedError, State.UNAVAILABLE), (TimeoutError, State.TIMEOUT)],
)
def test_no_retry(sock, error, state):
    sock[0].connect.side_effect = error("PRIVATE")
    frames = list(samples(Source.WINDOWS, lambda: lhm.collect(8085)))
    assert len(frames) == 1 and frames[0].state == state
    assert b"PRIVATE" not in encode(frames[0])
    sock[0].connect.assert_called_once()


def test_linux_groups_limits_and_ambiguous_fans():
    temp = SimpleNamespace(label="Core 0", current=0, high=72, critical=96)
    fan = SimpleNamespace(label="", current=450)
    provider = SimpleNamespace(
        sensors_temperatures=lambda: {
            "coretemp": [temp],
            "acpitz": [temp],
            "new": [temp],
        },
        sensors_fans=lambda: {"unknown": [fan, fan], "other": [fan]},
    )
    state, rows = Registry().project(linux.collect(provider))
    assert state == State.PARTIAL
    assert [r.category for r in rows] == [Category.CPU] + [Category.OTHER] * 3
    assert (rows[0].value, rows[0].high, rows[0].critical) == (0, 72, 96)
    assert rows[-1].value == 450 and rows[-1].unit == "RPM"


@pytest.mark.parametrize(
    "api",
    [
        None,
        Mock(side_effect=OSError("PRIVATE")),
        Mock(side_effect=NotImplementedError),
        lambda: None,
    ],
)
def test_linux_independent_capabilities(api):
    provider = SimpleNamespace(
        sensors_temperatures=api,
        sensors_fans=lambda: {"abc": [SimpleNamespace(label="fan1", current=0)]},
    )
    batch = linux.collect(provider)
    assert batch.partial and batch.channels[0].value == 0
    with pytest.raises(ProviderError):
        linux.collect(SimpleNamespace(sensors_temperatures=api))


def test_no_index_identity():
    a = SimpleNamespace(label="Core 0", current=42, high=float("nan"))
    b = SimpleNamespace(label="Core 1", current=41)
    registry = Registry()
    for items, ids in (
        ([a, b], [1, 2]),
        ([b, a], [2, 1]),
        ([a, a, b], [2]),
        ([a], [3]),
    ):
        batch = linux.collect(
            SimpleNamespace(
                sensors_temperatures=lambda items=items: {"coretemp": items}
            )
        )
        _, rows = registry.project(batch)
        assert [r.identifier for r in rows] == ids
        assert all(r.high is None for r in rows)
