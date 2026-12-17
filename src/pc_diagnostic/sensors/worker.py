"""Isolated, opt-in sensor process. No Qt imports or subprocesses."""

import sys
from functools import partial

from .collector import samples
from .models import Source
from .protocol import encode
from .providers import check_port


def main() -> int:
    args = sys.argv[1:]
    if sys.platform == "linux" and not args:
        from .linux import collect

        stream = samples(Source.LINUX, collect)
    elif (
        sys.platform == "win32"
        and len(args) == 3
        and args[:2] == ["--loopback-confirmed", "--port"]
        and args[2].isascii()
        and args[2].isdigit()
        and len(args[2]) <= 5
    ):
        from .librehardwaremonitor import collect

        port = check_port(int(args[2]))
        stream = samples(Source.WINDOWS, partial(collect, port))
    else:
        return 2
    for sample in stream:
        sys.stdout.buffer.write(encode(sample))
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Only the exit status may cross this boundary on unexpected failure.
        sys.exit(1)
