"""Build the offline Windows installer from the exact P05-B-R1 inputs."""

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PORTABLE = "7ff6f2c73e949286021c3eda34191d36fc96cf31f06b31b5d0e2f97c3bc57a9d"
MANIFEST = "0a315d220741ff7626f8934bf94ed0d3221056f79c8b3dfed274865df4fe8a8e"
ICON = "2d0f6d2a32fed425066594a1a93b47547c1130275a10f665dd6753f75d095a98"
NSIS = "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8"
NAME = "PC-Diagnostic-0.1.0.dev0-windows-x64"
SETUP = NAME + "-setup.exe"


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def copy_verified(source, target, expected):
    shutil.copyfile(source, target)
    if digest(target) != expected:
        raise ValueError(f"Unexpected SHA-256 for {source.name}")


def payload_list(archive, metadata):
    if metadata["sha256"] != PORTABLE or metadata["archive"] != NAME + ".zip":
        raise ValueError("Unapproved package")
    files = metadata["files"]
    with zipfile.ZipFile(archive) as z:
        if len(z.namelist()) != 253 or sorted(z.namelist()) != sorted(files):
            raise ValueError("Incomplete or duplicate entries")
        rows = []
        for name, entry in sorted(files.items()):
            data = z.read(name)
            if (
                len(data) != entry["bytes"]
                or hashlib.sha256(data).hexdigest() != entry["sha256"]
            ):
                raise ValueError(name)
            rows.append(entry["sha256"] + "\t" + name.removeprefix("PC-Diagnostic/"))
    return "\n".join(rows) + "\n"


def compiler():
    return (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )


def compile_helper(out, *, test=False):
    args = [
        compiler(),
        "/noconfig",
        "/nologo",
        "/optimize+",
        "/platform:x64",
        "/reference:System.dll",
        "/target:exe" if test else "/target:winexe",
        "/reference:System.IO.Compression.dll",
        "/reference:Microsoft.CSharp.dll",
        "/reference:System.Core.dll",
        "/resource:payload.tsv,payload",
    ]
    if test:
        sample = hashlib.sha256(b"original").hexdigest()
        rows = [f"{sample}\tData/{i}.bin\n" for i in range(253)]
        (out / "payload.tsv").write_bytes("".join(rows).encode())
        args.extend(["/main:Checks", "/out:Checks.exe", HERE / "Checks.cs"])
    else:
        args.append("/out:Deploy.exe")
    subprocess.run([*args, HERE / "Deployment.cs"], cwd=out, check=True)
    if test:
        subprocess.run([out / "Checks.exe"], cwd=out, check=True)
        for case in (
            "before",
            "partial",
            "key",
            "locked",
            "normal",
            "preserve",
            "repeat",
            "tamper",
            "marker",
            "conflict",
        ):
            subprocess.run([out / "Checks.exe", case], cwd=out, check=True)


def sidebar(out):
    from PySide6.QtGui import QColor, QImage, QPainter

    icon = (out / "brand.ico").read_bytes()
    size, offset = struct.unpack_from("<II", icon, 6 + 16 * 5 + 8)
    logo = QImage.fromData(icon[offset : offset + size], "PNG")
    if logo.isNull():
        raise ValueError("Missing brand")
    canvas = QImage(164, 314, QImage.Format.Format_RGB32)
    canvas.fill(QColor("#16212d"))
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(18, 93, logo)
    painter.end()
    if not canvas.save(str(out / "side.bmp")):
        raise OSError("Cannot render branding")


def build(release, nsis, out):
    copy_verified(release / (NAME + ".zip"), out / "portable.zip", PORTABLE)
    copy_verified(release / (NAME + ".json"), out / "portable.json", MANIFEST)
    copy_verified(release / "work/pcdiagnostic/brand.ico", out / "brand.ico", ICON)
    copy_verified(nsis, out / "nsis.zip", NSIS)
    metadata = json.loads((out / "portable.json").read_text("utf-8"))
    (out / "payload.tsv").write_bytes(
        payload_list(out / "portable.zip", metadata).encode()
    )
    with zipfile.ZipFile(out / "portable.zip") as z:
        (out / "LICENSE.txt").write_bytes(z.read("PC-Diagnostic/LICENSE.txt"))
    with zipfile.ZipFile(out / "nsis.zip") as z:
        z.extractall(out)
    makensis = out / "nsis-3.13/makensis.exe"
    sidebar(out)
    compile_helper(out)
    shutil.copyfile(HERE / "setup.nsi", out / "setup.nsi")
    subprocess.run(
        [makensis, "/NOCONFIG", "/WX", "/V2", "/INPUTCHARSET", "UTF8", "setup.nsi"],
        cwd=out,
        check=True,
    )
    setup = out / SETUP
    info = {
        "installer": SETUP,
        "bytes": setup.stat().st_size,
        "sha256": digest(setup),
        "nsis": "3.13",
        "compiler_zip_sha256": NSIS,
        "icon_sha256": ICON,
        "helper_sha256": digest(out / "Deploy.exe"),
        "portable": metadata,
        "generated_at_install": ["Uninstall.exe"],
    }
    (out / "installer.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf-8"
    )
    (out / (SETUP + ".sha256")).write_bytes(
        (info["sha256"] + "  " + SETUP + "\n").encode()
    )
    print(SETUP, info["bytes"], info["sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--nsis", type=Path)
    parser.add_argument("--test", action="store_true")
    opts = parser.parse_args()
    out = opts.out.resolve()
    if sys.platform != "win32" or out.is_relative_to(REPO):
        parser.error("Use a new external Windows directory")
    if not opts.test and not (opts.release and opts.nsis):
        parser.error("--release and --nsis required")
    out.mkdir(parents=True, exist_ok=False)
    if opts.test:
        compile_helper(out, test=True)
    else:
        build(opts.release, opts.nsis, out)


if __name__ == "__main__":
    main()
