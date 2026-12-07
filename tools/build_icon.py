"""Draw the integration icon (original artwork, no third-party logo)."""

import math
from pathlib import Path
import struct
import zlib

OUT = Path(__file__).parents[1] / "custom_components" / "dio_433_revival" / "brand"


def inside(x: float, y: float) -> tuple[int, int, int, int]:
    """Colour at (x, y) in a 0..1 square: an antenna on a rounded teal tile."""
    corner = 0.2
    dx, dy = max(corner - x, 0, x - 1 + corner), max(corner - y, 0, y - 1 + corner)
    if math.hypot(dx, dy) > corner:
        return (0, 0, 0, 0)
    cx, cy = 0.5, 0.38
    radius = math.hypot(x - cx, y - cy)
    sideways = abs(x - cx) > abs(y - cy) * 1.1
    wave = any(abs(radius - r) < 0.033 for r in (0.2, 0.34))
    mast = abs(x - cx) < 0.035 and cy <= y <= 0.84
    if radius < 0.085 or mast or (sideways and wave):
        return (255, 255, 255, 255)
    return (14, 124, 134, 255)


def png(size: int) -> bytes:
    sub = (0.17, 0.5, 0.83)
    rows = bytearray()
    for py in range(size):
        rows.append(0)
        for px in range(size):
            samples = [inside((px + sx) / size, (py + sy) / size) for sx in sub for sy in sub]
            alpha = sum(s[3] for s in samples)
            rgb = [sum(s[i] * s[3] for s in samples) // alpha if alpha else 0 for i in range(3)]
            rows += bytes([*rgb, alpha // len(samples)])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


OUT.mkdir(parents=True, exist_ok=True)
(OUT / "icon.png").write_bytes(png(256))
(OUT / "icon@2x.png").write_bytes(png(512))
