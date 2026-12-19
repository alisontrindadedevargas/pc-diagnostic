"""Render the existing brand at multiple Windows icon resolutions."""

import struct
import sys
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication

from pc_diagnostic.gui.theme import icon


def render() -> bytes:
    sizes = (16, 24, 32, 48, 64, 128, 256)
    header = BytesIO()
    header.write(struct.pack("<HHH", 0, 1, len(sizes)))
    frames = bytearray()
    for size in sizes:
        image = icon("brand", size // 2)
        buffer = QBuffer()
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(
            buffer, "PNG"
        ):
            raise RuntimeError("Could not render application icon")
        data = bytes(buffer.data())
        offset = 6 + 16 * len(sizes) + len(frames)
        header.write(
            struct.pack(
                "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset
            )
        )
        frames.extend(data)
    return header.getvalue() + frames


if __name__ == "__main__":
    app = QApplication([])
    Path(sys.argv[1]).write_bytes(render())
