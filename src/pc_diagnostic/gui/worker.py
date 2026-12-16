"""One local query. Only the parent process needs Qt."""

import sys

from pc_diagnostic.services.diagnostic import run_diagnostic

from .protocol import encode


def main() -> int:
    if sys.argv[1:] not in (["--skip-storage"], ["--include-storage"]):
        return 2
    try:
        report = run_diagnostic(skip_storage=sys.argv[1] == "--skip-storage")
        sys.stdout.buffer.write(encode(report))
        sys.stdout.buffer.flush()
    except Exception:
        # The exit status is the only failure channel across this boundary.
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
