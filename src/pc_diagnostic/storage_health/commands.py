"""Closed command grammar. Only a slot of the current discovery is selectable."""

import os
import re
from pathlib import Path

from .models import Device, Discovery

MAX_DEVICES = 32
_DISK = re.compile(r"/dev/(?:sd[a-z]{1,3}|hd[a-z]|pd(?:0|[1-9][0-9]{0,3}))")
_CONTROLLER = re.compile(r"/dev/nvme(?:0|[1-9][0-9]{0,3})")


def executable(selection: str) -> str:
    windows = os.name == "nt"
    expected = "smartctl.exe" if windows else "smartctl"
    if (
        not isinstance(selection, str)
        or not selection.isprintable()
        or selection.startswith(("//", "\\\\"))
        or len(selection) > 1024
    ):
        raise ValueError("Invalid provider")
    path = Path(selection)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or (
            windows
            and (not re.fullmatch("[A-Za-z]:", path.drive) or ":" in selection[2:])
        )
    ):
        raise ValueError("Invalid provider")
    try:
        resolved = path.resolve(strict=True)
        if (
            path != resolved
            or resolved.name != expected
            or not resolved.is_file()
            or not os.access(resolved, os.X_OK)
        ):
            raise ValueError("Invalid provider")
    except (OSError, RuntimeError):
        raise ValueError("Provider unavailable") from None
    return str(resolved)


def physical(device: Device) -> bool:
    if device.kind == "nvme":
        return bool(
            _CONTROLLER.fullmatch(device.name)
            or (os.name == "nt" and _DISK.fullmatch(device.name))
        )
    return bool(_DISK.fullmatch(device.name))


def scan_command(selection: str) -> tuple[str, list[str]]:
    return executable(selection), ["-j", "--scan"]


def query_command(
    selection: str, discovery: Discovery, index: int
) -> tuple[str, list[str]]:
    if type(index) is not int or not 0 <= index < min(
        MAX_DEVICES, len(discovery.devices)
    ):
        raise ValueError("Invalid selection")
    device = discovery.devices[index]
    if not device.supported or not physical(device):
        raise ValueError("Unsupported device")
    args = ["-j", "-q", "noserial", "-i", "-H", "-A", "-d", device.kind]
    if device.protocol == "ATA":
        args.extend(["-n", "standby"])
    return executable(selection), [*args, device.name]
