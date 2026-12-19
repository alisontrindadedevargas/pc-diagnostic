"""Fixed child entry points for both the interpreter and Windows onedir."""

import sys
from enum import Enum
from pathlib import Path


class Worker(Enum):
    DIAGNOSTIC = "pc_diagnostic.gui.worker"
    INVENTORY = "pc_diagnostic.inventory.worker"
    MONITORING = "pc_diagnostic.monitoring.worker"
    SENSORS = "pc_diagnostic.sensors.worker"

    def command(self, *options: str) -> tuple[str, list[str]]:
        if getattr(sys, "frozen", False):
            program = Path(sys.executable).with_name("PCDiagnosticWorker.exe")
            return str(program), [self.name.lower(), *options]
        return sys.executable, ["-I", "-m", self.value, *options]


def main() -> int:
    """Run only a known worker. Never treat an argument as Python code or a path."""
    match sys.argv[1:]:
        case ["diagnostic", "--include-storage" | "--skip-storage"]:
            from pc_diagnostic.gui.worker import main as run
        case ["inventory"]:
            from pc_diagnostic.inventory.worker import main as run
        case ["monitoring"]:
            from pc_diagnostic.monitoring.worker import main as run
        case ["sensors", "--loopback-confirmed", "--port", port] if (
            sys.platform == "win32"
            and port.isascii()
            and port.isdigit()
            and 1 <= len(port) <= 5
            and 1 <= int(port) <= 65535
        ):
            from pc_diagnostic.sensors.worker import main as run
        case _:
            return 2

    original = sys.argv
    try:
        sys.argv = [original[0], *original[2:]]
        return run()
    except Exception:
        # The GUI receives only the exit code on an unexpected worker failure.
        return 1
    finally:
        sys.argv = original
