"""Build an unsigned, portable Windows x64 directory in a new location."""

import os
import subprocess
import sys
import sysconfig
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]


def freeze(out: Path) -> Path:
    if (
        sysconfig.get_platform() != "win-amd64"
        or sys.version_info[:2] != (3, 14)
        or sys.prefix == sys.base_prefix
    ):
        raise SystemExit("Use CPython 3.14 x64 in an isolated environment")
    out.mkdir(parents=True, exist_ok=False)
    work = out / "work"
    icon = work / "pcdiagnostic" / "brand.ico"
    icon.parent.mkdir(parents=True)
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONHASHSEED="0",
        PYINSTALLER_CONFIG_DIR=str(out / "cache"),
        QT_QPA_PLATFORM="offscreen",
        PYTHONPATH=str(ROOT / "src"),
        PYTHONNOUSERSITE="1",
        SOURCE_DATE_EPOCH="1767225600",
    )
    subprocess.run(
        [sys.executable, "-P", TOOLS / "icon.py", icon], check=True, env=env, cwd=out
    )
    subprocess.run(
        [
            sys.executable,
            "-P",
            "-m",
            "PyInstaller",
            "--log-level",
            "WARN",
            "--workpath",
            work,
            "--distpath",
            out / "dist",
            TOOLS / "pcdiagnostic.spec",
        ],
        check=True,
        env=env,
        cwd=out,
    )
    return out / "dist" / "PC-Diagnostic"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("build.py NEW_OUTPUT_DIRECTORY")
    freeze(Path(sys.argv[1]).resolve())
