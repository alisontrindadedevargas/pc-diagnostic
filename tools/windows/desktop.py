"""Windowed launcher. No command-line dispatch or implicit data collection."""

import sys

if len(sys.argv) != 1:
    raise SystemExit(2)

from pc_diagnostic.gui.app import main

raise SystemExit(main())
