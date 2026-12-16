"""Isolated GUI inventory endpoint without Qt or a shell."""

import sys

from pc_diagnostic.services.inventory import run_inventory

from .protocol import encode


def main() -> int:
    if len(sys.argv) != 1:
        return 2
    try:
        sys.stdout.buffer.write(encode(run_inventory()))
        sys.stdout.buffer.flush()
    except Exception:
        # Never forward private provider exceptions to the parent.
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
