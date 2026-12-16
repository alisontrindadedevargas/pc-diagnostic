import subprocess
import sys


def test_package_import() -> None:
    import pc_diagnostic

    assert pc_diagnostic.__name__ == "pc_diagnostic"


def test_public_imports_do_not_load_probes() -> None:
    code = """
import sys
import pc_diagnostic
from pc_diagnostic.services.diagnostic import run_diagnostic

assert "psutil" not in sys.modules
assert "pc_diagnostic.collectors" not in sys.modules
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", code], check=True)
