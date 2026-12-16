"""Capacity of selected local volumes. No physical health checks."""

import ctypes
import os
import re
import string
import sys
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path, PurePosixPath
from typing import NamedTuple, NoReturn

import psutil

from pc_diagnostic.models import DiagnosticIssue, IssueKind, StorageVolume

from ._read import read

_WINDOWS_FILESYSTEMS = {"NTFS", "REFS", "FAT", "FAT32", "EXFAT"}
_LINUX_FILESYSTEMS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat", "ntfs3"}
_DRIVE_FIXED = 3


def _windows_kernel():
    from ctypes import wintypes as types

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetLogicalDrives.argtypes = []
    kernel.GetLogicalDrives.restype = types.DWORD
    kernel.GetDriveTypeW.argtypes = [types.LPCWSTR]
    kernel.GetDriveTypeW.restype = types.UINT
    kernel.GetVolumeInformationW.argtypes = [
        types.LPCWSTR,
        types.LPWSTR,
        types.DWORD,
        types.LPDWORD,
        types.LPDWORD,
        types.LPDWORD,
        types.LPWSTR,
        types.DWORD,
    ]
    kernel.GetVolumeInformationW.restype = types.BOOL
    return kernel


def _raise_windows_error() -> NoReturn:
    code = ctypes.get_last_error()
    error = ctypes.WinError(code)
    # CPython can map ERROR_NOT_READY and ERROR_GEN_FAILURE to PermissionError.
    if code in {21, 31}:
        raise OSError("Storage device unavailable") from error
    raise error


def _windows_filesystem(kernel, root: str) -> str | None:
    filesystem = ctypes.create_unicode_buffer(261)
    # Request only the filesystem type, without a volume label or serial.
    if not kernel.GetVolumeInformationW(
        root, None, 0, None, None, None, filesystem, len(filesystem)
    ):
        _raise_windows_error()
    name = filesystem.value.upper()
    return name if name in _WINDOWS_FILESYSTEMS else None


def _windows_volumes(
    issues: list[DiagnosticIssue],
) -> Iterator[tuple[str, str | None, list[Callable]]]:
    # psutil.disk_partitions may read removable media during enumeration.
    kernel = _windows_kernel()
    mask = kernel.GetLogicalDrives()
    if not mask:
        _raise_windows_error()
    for index, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << index):
            continue
        root = f"{letter}:\\"
        drive_type = read(issues, "storage.type", partial(kernel.GetDriveTypeW, root))
        if drive_type is None:
            continue
        if drive_type != _DRIVE_FIXED:
            if drive_type not in {2, 4, 5, 6}:  # removable, remote, optical, RAM
                issues.append(DiagnosticIssue("storage.type", IssueKind.UNAVAILABLE))
            continue
        filesystem = read(
            issues, "storage.filesystem", partial(_windows_filesystem, kernel, root)
        )
        if filesystem:
            yield filesystem, f"{letter}:", [partial(psutil.disk_usage, root)]


class _Mount(NamedTuple):
    mount_id: str
    parent_id: str
    device_id: str
    root: str
    point: PurePosixPath
    filesystem: str
    source: str


def _mount_table() -> dict[PurePosixPath, _Mount | None]:
    """Keep even excluded mounts. A repeated mountpoint is always ambiguous."""
    table: dict[PurePosixPath, _Mount | None] = {}
    ids: set[str] = set()
    data = Path("/proc/self/mountinfo").read_text(
        encoding="utf-8", errors="surrogateescape"
    )
    for line in data.split("\n"):
        if not line:
            continue
        left, separator, right = line.partition(" - ")
        fields, details = left.split(" "), right.split(" ")
        if not separator or len(fields) < 6 or len(details) < 3:
            raise OSError("Incomplete mount table")
        mid, parent, device_id, root, escaped = fields[:5]
        # Kernel escapes whitespace and backslash as octal sequences.
        name = re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), escaped)
        point = PurePosixPath(name)
        if (
            mid in ids
            or not mid.isdecimal()
            or not parent.isdecimal()
            or not re.fullmatch(r"[0-9]+:[0-9]+", device_id)
            or point.anchor != "/"
            or ".." in point.parts
            or str(point) != name
        ):
            raise OSError("Invalid mount table")
        ids.add(mid)
        mount = _Mount(mid, parent, device_id, root, point, details[0], details[1])
        table[point] = None if point in table else mount
    if PurePosixPath("/") not in table:
        raise OSError("Missing root mount")
    return table


def _linux_fixed(mount: _Mount) -> bool | None:
    """Match the mounted device number to a local ATA or PCI NVMe device."""
    match = re.fullmatch(r"/dev/(?:(sd[a-z]+)\d*|(nvme\d+n\d+)(?:p\d+)?)", mount.source)
    if not match:
        return None
    blocks = Path("/sys/class/block")
    disk = blocks / (match[1] or match[2])
    topology = disk.resolve(strict=True).as_posix()
    if "/usb" in topology or "/virtual/" in topology:
        return False
    if not topology.startswith("/sys/devices/pci") or not re.search(
        r"/(?:ata\d+|nvme)/", topology
    ):
        return None
    device = blocks / mount.source.removeprefix("/dev/") / "dev"
    if device.read_text(encoding="ascii", errors="replace").strip() != mount.device_id:
        return None
    removable = (
        (disk / "removable").read_text(encoding="ascii", errors="replace").strip()
    )
    return {"0": True, "1": False}.get(removable)


def _linux_usage(mount: _Mount, table: dict[PurePosixPath, _Mount | None]):
    # Do not resolve or stat a mountpoint by name. Even an unrelated change
    # makes this snapshot unsuitable for new measurements.
    if _mount_table() != table:
        return None
    flags = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(mount.point, flags)
    try:
        info = Path(f"/proc/self/fdinfo/{fd}").read_text(
            encoding="ascii", errors="replace"
        )
        ids = re.findall(r"^mnt_id:[ \t]*([0-9]+)$", info, re.MULTILINE)
        if ids != [mount.mount_id] or _mount_table() != table:
            return None
        dev = os.fstat(fd).st_dev
        if f"{os.major(dev)}:{os.minor(dev)}" != mount.device_id:
            return None
        # psutil on Linux delegates to os.statvfs, which accepts the pinned fd.
        return psutil.disk_usage(fd)
    finally:
        os.close(fd)


def _linux_volumes(
    issues: list[DiagnosticIssue],
) -> Iterator[tuple[str, str | None, list[Callable]]]:
    table = _mount_table()
    if not hasattr(os, "O_PATH"):
        raise NotImplementedError
    # Never traverse a known foreign or stacked mount to read block metadata.
    for point, mount in table.items():
        if mount and mount.filesystem == "sysfs":
            continue
        if (
            str(point) in {"/sys", "/sys/class", "/sys/devices"}
            or point.is_relative_to("/sys/class/block")
            or str(point).startswith("/sys/devices/pci")
        ):
            return
    safe: set[str] = set()
    groups: dict[str, list[_Mount]] = {}
    # Check parents first so a rejected mount cannot be traversed to a child.
    for point in sorted(table, key=lambda path: len(path.parts)):
        mount = table[point]
        if mount is None:
            issues.append(DiagnosticIssue("storage.mount", IssueKind.UNAVAILABLE))
            continue
        if point == PurePosixPath("/") and mount.filesystem in {"tmpfs", "rootfs"}:
            safe.add(mount.mount_id)
            continue
        if mount.filesystem not in _LINUX_FILESYSTEMS:
            if mount.source.startswith("/dev/"):
                issues.append(
                    DiagnosticIssue("storage.filesystem", IssueKind.UNAVAILABLE)
                )
            continue
        if point.parent != point:
            parent = next((table[p] for p in point.parents if p in table), None)
            if (
                parent is None
                or parent.mount_id != mount.parent_id
                or parent.mount_id not in safe
            ):
                issues.append(DiagnosticIssue("storage.mount", IssueKind.UNAVAILABLE))
                continue
        if not read(issues, "storage.type", partial(_linux_fixed, mount)):
            continue
        safe.add(mount.mount_id)
        groups.setdefault(mount.device_id, []).append(mount)

    for mounts in groups.values():
        if len({m.filesystem for m in mounts}) != 1:
            issues.append(DiagnosticIssue("storage.filesystem", IssueKind.UNAVAILABLE))
            continue
        queries = [partial(_linux_usage, m, table) for m in mounts]
        yield mounts[0].filesystem, None, queries


def collect_storage(issues: list[DiagnosticIssue]) -> tuple[StorageVolume, ...]:
    if sys.platform == "win32":
        candidates = _windows_volumes(issues)
    elif sys.platform == "linux":
        candidates = _linux_volumes(issues)
    else:
        raise NotImplementedError

    volumes = []
    for index, (filesystem, label, queries) in enumerate(candidates, start=1):
        volume_id = f"volume_{index}"
        for query in queries:
            usage = read(issues, f"storage.{volume_id}.usage", query)
            if usage is not None:
                break
        else:
            volumes.append(StorageVolume(volume_id, filesystem, display_label=label))
            continue
        volumes.append(
            StorageVolume(
                volume_id=volume_id,
                filesystem=filesystem,
                total_bytes=usage.total,
                used_bytes=usage.used,
                available_bytes=usage.free,
                usage_percent=usage.percent,
                display_label=label,
            )
        )
    if not volumes:
        issues.append(DiagnosticIssue("storage.volumes", IssueKind.UNAVAILABLE))
    return tuple(volumes)
