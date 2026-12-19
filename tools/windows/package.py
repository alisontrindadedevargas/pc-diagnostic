"""Assemble a portable ZIP and a separate SHA-256 inventory for review."""

import hashlib
import json
import sys
import tomllib
import zipfile
from importlib.metadata import distribution
from pathlib import Path

import pefile
from notices import verify

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
EXES = {"PCDiagnostic.exe": 2, "pc-diagnostic.exe": 3, "PCDiagnosticWorker.exe": 3}


def contents(folder, notices):
    files = {
        p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()
    }
    if {name for name in files if not name.startswith("_internal/")} != EXES.keys():
        raise ValueError("Unexpected launchers")
    for name, path in files.items():
        if name in EXES:
            with pefile.PE(str(path)) as pe:
                if (
                    pe.FILE_HEADER.Machine != 0x8664
                    or pe.OPTIONAL_HEADER.Subsystem != EXES[name]
                    or pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size
                    or 14 not in {e.id for e in pe.DIRECTORY_ENTRY_RESOURCE.entries}
                    or b"asInvoker" not in path.read_bytes()
                ):
                    raise ValueError(name)
        elif (
            path.suffix not in {".dll", ".pyd", ".qm", ".zip"}
            and path.name != "METADATA"
        ):
            raise ValueError(name)
        if path.is_symlink() or any(
            s in name.lower()
            for s in (
                "smartctl",
                "pawnio",
                "librehardwaremonitor",
                "__pycache__",
                "probe.exe",
            )
        ):
            raise ValueError(name)
    files["LICENSE.txt"] = ROOT / "LICENSE"
    files["LEIA-ME.txt"] = TOOLS / "LEIA-ME.txt"
    files["licenses/Python.txt"] = Path(sys.base_prefix) / "LICENSE.txt"
    for name in ["pywin32", "psutil", "pyinstaller"]:
        dist = distribution(name)
        for item in dist.files:
            if ".dist-info" in item.parts[0] and item.name.lower() in {
                "license",
                "license.txt",
                "copying.txt",
            }:
                files[
                    "licenses/"
                    + name
                    + "/"
                    + item.relative_to(item.parts[0]).as_posix()
                ] = item.locate()
    for path in verify(notices):
        files["licenses/" + path.name] = path
    return files


def describe(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def package(out, notices):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"][
        "version"
    ]
    target = out / f"PC-Diagnostic-{version}-windows-x64.zip"
    files = contents(out / "dist" / "PC-Diagnostic", notices)
    private = [str(Path.home()).encode(enc).lower() for enc in ("utf-8", "utf-16-le")]
    inventory = {}
    with zipfile.ZipFile(target, "x") as archive:
        for name, path in sorted(files.items()):
            data = path.read_bytes()
            lower = data.lower()
            if any(marker in lower for marker in private):
                raise ValueError(name)
            entry = zipfile.ZipInfo("PC-Diagnostic/" + name, (2026, 1, 1, 0, 0, 0))
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
            inventory[entry.filename] = describe(data)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() or len(archive.namelist()) != len(inventory):
            raise ValueError("Invalid archive")
    result = {
        "archive": target.name,
        **describe(target.read_bytes()),
        "files": inventory,
    }
    target.with_suffix(".json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(target.name, result["bytes"], result["sha256"], len(files), "files")


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
