"""Operating system information without a host or user lookup."""

import re
import sys
import sysconfig
import time
from pathlib import Path

import psutil

from pc_diagnostic.models import DiagnosticIssue, SystemInfo

from ._read import read


def _windows_version() -> str | None:
    try:
        import winreg
    except ModuleNotFoundError:
        return None

    path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    access = winreg.KEY_QUERY_VALUE | winreg.KEY_WOW64_64KEY
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, access) as key:
        major, major_type = winreg.QueryValueEx(key, "CurrentMajorVersionNumber")
        minor, minor_type = winreg.QueryValueEx(key, "CurrentMinorVersionNumber")
        build, build_type = winreg.QueryValueEx(key, "CurrentBuildNumber")

    if major_type != winreg.REG_DWORD or minor_type != winreg.REG_DWORD:
        return None
    if type(major) is not int or not 1 <= major <= 0xFFFFFFFF:
        return None
    if type(minor) is not int or not 0 <= minor <= 0xFFFFFFFF:
        return None
    if build_type != winreg.REG_SZ or not isinstance(build, str):
        return None
    if not re.fullmatch(r"[1-9][0-9]{0,9}", build) or int(build) > 0xFFFFFFFF:
        return None
    return f"{major}.{minor}.{build}"


def _version() -> str | None:
    if sys.platform == "win32":
        return _windows_version()
    if sys.platform == "linux":
        # Exclude local build labels from the kernel release.
        release = Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8")
        match = re.match(r"\d+(?:\.\d+)+", release)
        return match[0] if match else None
    return None


def _architecture() -> str | None:
    if sys.platform == "win32":
        return {"win32": "x86", "win-amd64": "AMD64", "win-arm64": "ARM64"}.get(
            sysconfig.get_platform()
        )
    if sys.platform == "linux":
        multiarch = sysconfig.get_config_var("MULTIARCH")
        return multiarch.split("-")[0] if multiarch else None
    return None


def _uptime() -> int | None:
    try:
        boot = psutil.boot_time()
    except RuntimeError as error:
        # psutil 7.2.2 reports a missing Linux /proc/stat field this way.
        if sys.platform == "linux" and str(error).startswith(
            "line 'btime' not found in "
        ):
            return None
        raise
    elapsed = time.time() - boot
    return int(elapsed) if elapsed >= 0 else None


def collect_system(issues: list[DiagnosticIssue]) -> SystemInfo:
    return SystemInfo(
        name=read(
            issues,
            "system.name",
            lambda: {"win32": "Windows", "linux": "Linux"}.get(sys.platform),
        ),
        version=read(issues, "system.version", _version),
        architecture=read(issues, "system.architecture", _architecture),
        uptime_seconds=read(issues, "system.uptime_seconds", _uptime),
    )
