"""Read the local LibreHardwareMonitor tree. Never dereference data in it."""

import json
import math
import socket
from http.client import HTTPException, HTTPResponse

from .models import Category, Kind, State
from .providers import Batch, Channel, ProviderError, check_port, measurement

MAX_BYTES = 512 * 1024
HOST = "127.0.0.1"
_CATEGORIES = {
    "intelcpu": Category.CPU,
    "amdcpu": Category.CPU,
    "cpu": Category.CPU,
    "gpu-nvidia": Category.GPU,
    "gpu-amd": Category.GPU,
    "gpu-intel": Category.GPU,
    "motherboard": Category.BOARD,
    "lpc": Category.BOARD,
    "ram": Category.MEMORY,
    "hdd": Category.STORAGE,
    "nvme": Category.STORAGE,
}


def _request(port: int) -> bytes:
    check_port(port)
    request = (
        f"GET /data.json HTTP/1.1\r\nHost: {HOST}:{port}\r\n"
        "Accept: application/json\r\nConnection: close\r\n\r\n"
    )
    # AF_INET literal avoids the resolver, HTTP proxy settings and redirect handlers.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(2.0)
        sock.connect((HOST, port))
        sock.sendall(request.encode("ascii"))
        with HTTPResponse(sock) as response:
            response.begin()
            if response.status in (401, 403):
                raise ProviderError(State.AUTH)
            headers = response.headers
            if (
                response.status != 200
                or headers.get_content_type() != "application/json"
                or headers.get("Content-Encoding", "identity").lower() != "identity"
                or "Transfer-Encoding" in headers
            ):
                raise ProviderError(State.INVALID)
            lengths = headers.get_all("Content-Length", [])
            if (
                len(lengths) != 1
                or not lengths[0].isascii()
                or not lengths[0].isdigit()
            ):
                raise ProviderError(State.INVALID)
            size = int(lengths[0])
            if size > MAX_BYTES:
                raise ProviderError(State.LIMIT)
            body = response.read(size)
            if len(body) != size:
                raise ProviderError(State.INVALID)
            return body


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _validate(value, depth=0):
    if depth > 32:
        raise ProviderError(State.LIMIT)
    if isinstance(value, dict):
        for child in value.values():
            _validate(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _validate(child, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError


def _identifier(value):
    return (
        isinstance(value, str)
        and value.startswith("/")
        and len(value) <= 256
        and value.isascii()
        and value.isprintable()
        and " " not in value
    )


def parse(body: bytes) -> Batch:
    if len(body) > MAX_BYTES:
        raise ProviderError(State.LIMIT)
    try:
        root = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
        _validate(root)
    except (ValueError, RecursionError, OverflowError):
        raise ProviderError(State.INVALID) from None
    channels = []
    partial = False
    stack = [(root, None)]
    count = 0
    while stack:
        node, hardware = stack.pop()
        count += 1
        if count > 2048:
            raise ProviderError(State.LIMIT)
        if not isinstance(node, dict) or not isinstance(node.get("Children"), list):
            raise ProviderError(State.INVALID)
        text = node.get("Text", "")
        if not isinstance(text, str) or len(text) > 256:
            raise ProviderError(State.INVALID)
        if "HardwareId" in node:
            hardware = node["HardwareId"]
            if not _identifier(hardware) or "SensorId" in node:
                raise ProviderError(State.INVALID)
        if "SensorId" in node or "Type" in node:
            try:
                kind = Kind(node.get("Type"))
            except ValueError:
                continue
            sensor = node.get("SensorId")
            prefix = f"{hardware}/{kind.value.lower()}/"
            if (
                not hardware
                or not _identifier(sensor)
                or not sensor.startswith(prefix)
                or not sensor[len(prefix) :].isdigit()
                or node["Children"]
            ):
                partial = True
                continue
            category = _CATEGORIES.get(hardware.split("/")[1], Category.OTHER)
            channels.append(
                Channel(
                    (sensor,),
                    text,
                    category,
                    kind,
                    measurement(kind, node.get("RawValue")),
                )
            )
        else:
            stack.extend((child, hardware) for child in reversed(node["Children"]))
    return Batch(tuple(channels), partial)


def collect(port: int) -> Batch:
    try:
        return parse(_request(port))
    except TimeoutError:
        raise ProviderError(State.TIMEOUT) from None
    except (HTTPException, ValueError, OverflowError):
        raise ProviderError(State.INVALID) from None
    except OSError:
        raise ProviderError(State.UNAVAILABLE) from None
