"""Smoke-test a disposable copy without a Python installation on PATH."""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


def check(out: Path):
    folder = out / "Validação portátil" / "PC Diagnostic"
    original = out / "dist" / "PC-Diagnostic"
    shutil.copytree(original, folder)
    cwd = out / "Outra pasta"
    cwd.mkdir()
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PYTHON", "QT_", "_PYI_"))
    }
    system = Path(os.environ["SystemRoot"])
    env.update(
        PATH=os.pathsep.join(map(str, (system / "System32", system))),
        QT_QPA_PLATFORM="offscreen",
    )
    assert not shutil.which("python", path=env["PATH"])
    (cwd / "pc_diagnostic.py").write_text("raise SystemExit(77)\n", encoding="utf-8")
    env["PYTHONPATH"] = str(cwd)

    def run(executable, args=(), code=0, timeout=20):
        result = subprocess.run(
            [folder / executable, *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode != code:
            raise RuntimeError((executable, result.returncode, result.stderr[-600:]))
        return result.stdout.decode("utf-8")

    project = Path(__file__).resolve().parents[2] / "pyproject.toml"
    version = tomllib.loads(project.read_text("utf-8"))["project"]["version"]
    cli = "pc-diagnostic.exe"
    assert run(cli, ["--version"]).strip() == f"PC Diagnostic {version}"
    assert "--skip-storage" in run(cli, ["--help"])
    run(cli, ["--invalid"], 2)
    run("PCDiagnostic.exe", ["--worker"], 2)
    for args in (
        [],
        ["-m", "os"],
        ["diagnostic"],
        ["sensors"],
        ["inventory", "extra"],
        ["monitoring", "extra"],
    ):
        assert run("PCDiagnosticWorker.exe", args, 2) == ""
    print("CLI, worker rejection, separate cwd, spaces, accents and isolation OK")

    # A separate launcher shares the frozen application code and Qt libraries.
    # No synthetic provider or test option is added to the three public binaries.
    shutil.copyfile(out / "work" / "pcdiagnostic" / "Probe.exe", folder / "Probe.exe")
    print(run("Probe.exe", timeout=90))


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
