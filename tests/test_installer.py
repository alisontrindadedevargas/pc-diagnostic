"""Installer build gates, with tiny synthetic archives and no installed tools."""

import hashlib
import importlib.util
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "tools/windows/installer"
spec = importlib.util.spec_from_file_location(
    "installer", SCRIPTS / "build_installer.py"
)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


@pytest.fixture
def tiny(tmp_path):
    archive = tmp_path / "demo.zip"
    files = {}
    with zipfile.ZipFile(archive, "w") as output:
        for index in range(253):
            name = f"PC-Diagnostic/synthetic/{index}.txt"
            data = str(index).encode()
            output.writestr(name, data)
            files[name] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
    return archive, {
        "sha256": installer.PORTABLE,
        "archive": installer.NAME + ".zip",
        "files": files,
    }


def test_private_build_directory(monkeypatch):
    monkeypatch.setattr(installer.sys, "argv", ["build", str(SCRIPTS), "--test"])
    with pytest.raises(SystemExit) as error:
        installer.main()
    assert error.value.code == 2


def test_install_manifest(tiny):
    rows = installer.payload_list(*tiny).splitlines()
    assert len(rows) == 253
    assert rows[0].split("\t") == [hashlib.sha256(b"0").hexdigest(), "synthetic/0.txt"]


@pytest.mark.parametrize("field", ["bytes", "sha256", "missing", "archive", "identity"])
def test_bad_inputs(tiny, field):
    archive, manifest = tiny
    name = "PC-Diagnostic/synthetic/5.txt"
    if field == "missing":
        del manifest["files"][name]
    elif field == "identity":
        manifest["sha256"] = "0" * 64
    elif field == "archive":
        manifest["archive"] = "other.zip"
    else:
        manifest["files"][name][field] = 0
    with pytest.raises(ValueError):
        installer.payload_list(archive, manifest)


@pytest.mark.parametrize("field", ["PORTABLE", "MANIFEST", "NSIS", "ICON"])
def test_input_hashes_before_compilation(tmp_path, field):
    source = tmp_path / "tampered"
    source.write_bytes(b"synthetic")
    with pytest.raises(ValueError, match="Unexpected SHA-256"):
        installer.copy_verified(source, tmp_path / "stage", getattr(installer, field))


def test_offline_assistant_defaults():
    script = (SCRIPTS / "setup.nsi").read_text("utf-8")
    assert "RequestExecutionLevel user" in script
    assert 'MUI_LANGUAGE "PortugueseBR"' in script
    assert 'Section /o "Atalho na área de trabalho"' in script
    assert "!define MUI_FINISHPAGE_RUN_NOTCHECKED" in script
    assert "MUI_PAGE_DIRECTORY" not in script
    assert "RMDir /r" not in script
    assert "NSISdl::" not in script
