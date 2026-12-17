"""Fail closed on ambiguous targets. Publish only complete files."""

import os
import re
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


def _local_folder(folder: Path) -> None:
    if os.name == "nt":
        from ctypes import WinDLL, wintypes

        drive_type = WinDLL("kernel32").GetDriveTypeW
        drive_type.argtypes = [wintypes.LPCWSTR]
        drive_type.restype = wintypes.UINT
        if folder.anchor.startswith("\\\\") or drive_type(folder.anchor) not in (
            2,
            3,
            6,
        ):
            raise ValueError("Non-local drive")
    elif sys.platform == "linux":
        # Match the deepest mount, including bind mounts nested below local ones.
        mounts = {}
        for line in (
            Path("/proc/self/mountinfo")
            .read_text(encoding="utf8", errors="surrogateescape")
            .splitlines()
        ):
            left, _, right = line.partition(" - ")
            fields = left.split()
            if len(fields) < 6 or not right.split():
                raise ValueError("Invalid mount table")
            mount = Path(
                re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
            )
            mounts[mount] = right.split()[0] if mount not in mounts else None
        kind = next((mounts[p] for p in (folder, *folder.parents) if p in mounts), None)
        if kind not in {
            "ext2",
            "ext3",
            "ext4",
            "xfs",
            "btrfs",
            "tmpfs",
            "overlay",
            "exfat",
            "vfat",
            "ntfs3",
            "f2fs",
            "zfs",
            "bcachefs",
        }:
            raise ValueError("Unverified local filesystem")
    else:
        raise ValueError("Unsupported destination platform")


def destination(name: str) -> Path:
    if not name or name.startswith(("//", "\\\\")) or "://" in name:
        raise ValueError("Local path required")
    path = Path(name)
    if not path.is_absolute() or not path.name or ":" in path.name:
        raise ValueError("Invalid destination")
    if path.suffix.lower() != ".pdf":
        path = path.with_name(path.name + ".pdf")
    _local_folder(path.parent)
    parent = path.parent.resolve(strict=True)
    if parent != path.parent:
        _local_folder(parent)
    return parent / path.name


def fingerprint(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular file")
    return info


def save(path: Path, data: bytes, approved: os.stat_result | None = None) -> None:
    """None authorizes creation only. Replacing a target needs its prior identity."""
    if (
        destination(str(path)) != path
        or not data.startswith(b"%PDF-")
        or not data.rstrip().endswith(b"%%EOF")
    ):
        raise ValueError("Invalid export")
    output = NamedTemporaryFile(dir=path.parent, prefix=".pcd-", delete=False)
    temp = Path(output.name)
    try:
        with output:
            if output.write(data) != len(data):
                raise OSError("Incomplete write")
            output.flush()
            os.fsync(output.fileno())
        if approved is not None:
            current = fingerprint(path)
            if (
                not current
                or current != approved
                or current.st_mtime_ns != approved.st_mtime_ns
                or current.st_ctime_ns != approved.st_ctime_ns
            ):
                raise FileExistsError("Destination changed")
            os.replace(temp, path)
        elif os.name == "nt":
            os.rename(temp, path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)
