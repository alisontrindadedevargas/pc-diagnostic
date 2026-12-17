"""Persistent stdout producer. Termination is owned by the parent."""

import sys

from .collector import samples
from .protocol import encode


def main() -> int:
    try:
        output = sys.stdout.buffer
        for sample in samples():
            output.write(encode(sample))
            output.flush()
    except Exception:
        # No diagnostics or provider exceptions may cross the process boundary.
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
