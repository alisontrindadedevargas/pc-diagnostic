# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import tomllib

tools = Path(SPECPATH)
project = tools.parents[1]
config = tomllib.loads((project / "pyproject.toml").read_text("utf-8"))["project"]
metadata = Path(workpath) / "METADATA"
metadata.write_text(
    f"Metadata-Version: 2.1\nName: {config['name']}\nVersion: {config['version']}\n",
    encoding="utf-8",
)
entries = ["desktop", "terminal", "worker"]
a = Analysis(
    [str(tools / (entry + ".py")) for entry in entries],
    pathex=[str(project / "src")],
    datas=[(str(metadata), f"pc_diagnostic-{config['version']}.dist-info")],
    excludes=["tkinter", "pytest", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"],
)
pyz = PYZ(a.pure)
# An editable checkout can have stale metadata. Use only the file above.
a.datas = [item for item in a.datas if ".egg-info" not in item[0]]
# Preserve PyInstaller's runtime hooks. Only one entry script per executable.
hooks = a.scripts[:-len(entries)]
scripts = {s[0]: s for s in a.scripts[-len(entries):]}
assert set(scripts) == set(entries)

def launcher(name, script, console):
    return EXE(
        pyz, hooks + [script], [], exclude_binaries=True, name=name,
        console=console, icon=str(Path(workpath) / "brand.ico"),
        upx=False, strip=False, uac_admin=False,
    )

desktop = launcher("PCDiagnostic", scripts["desktop"], False)
terminal = launcher("pc-diagnostic", scripts["terminal"], True)
worker = launcher("PCDiagnosticWorker", scripts["worker"], True)
# Separate QA entry, same modules and bootloader. Never part of COLLECT.
launcher("Probe", ("probe", str(tools / "probe.py"), "PYSOURCE"), True)
COLLECT(desktop, terminal, worker, a.binaries, a.datas, strip=False, upx=False, name="PC-Diagnostic")
