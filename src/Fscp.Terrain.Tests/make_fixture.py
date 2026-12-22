"""Writes the two small map tiles in Fixtures/. They have the layout of real USGS tiles (size, blocks, LZW,
floating-point predictor, tag order) but made-up heights, and hold only the blocks beside their shared edge.

    pip install numpy imagecodecs
    python make_fixture.py
"""
import pathlib
import struct

import imagecodecs
import numpy as np

SIZE, BLOCK, PER_DEGREE, OVERLAP = 10812, 512, 10800, 6
ACROSS = -(-SIZE // BLOCK)


def height(row, col):
    """Must match MapHeight in TerrainTests.cs. Every value is exact in a 32-bit float."""
    return 300 + ((row * 7 + col * 3) % 1024) / 8 + ((row * col) % 32) / 64


def tile(name, y, x, blocks):
    row0, col0 = y * PER_DEGREE - OVERLAP, x * PER_DEGREE - OVERLAP
    offsets, lengths = [0] * ACROSS**2, [0] * ACROSS**2
    tags = [(256, 3, [SIZE]), (257, 3, [SIZE]), (258, 3, [32]), (259, 3, [5]), (262, 3, [1]), (277, 3, [1]),
            (317, 3, [3]), (322, 3, [BLOCK]), (323, 3, [BLOCK]), (324, 4, offsets), (325, 4, lengths), (339, 3, [3]),
            (33550, 12, [1 / PER_DEGREE, 1 / PER_DEGREE, 0.0]),
            (33922, 12, [0, 0, 0, col0 / PER_DEGREE - 180, 90 - row0 / PER_DEGREE, 0]),
            (42113, 2, b"-999999\0")]
    start = 8 + 2 + 12 * len(tags) + 4
    index = sum(len(v) * {3: 2, 4: 4, 12: 8, 2: 1}[t] for _, t, v in tags) + start
    data = b""
    for br, bc in blocks:
        rows, cols = np.mgrid[0:BLOCK, 0:BLOCK].astype(np.int64)
        values = height(rows + row0 + br * BLOCK, cols + col0 + bc * BLOCK).astype("<f4")
        values[100:104, 480:512] = -999999
        packed = imagecodecs.lzw_encode(imagecodecs.floatpred_encode(values, axis=-1).tobytes())
        offsets[br * ACROSS + bc], lengths[br * ACROSS + bc] = index + len(data), len(packed)
        data += packed
    entries, extra = b"", b""
    for tag, kind, v in tags:
        raw = v if kind == 2 else struct.pack(f"<{len(v)}{ {3: 'H', 4: 'I', 12: 'd'}[kind] }", *v)
        if len(raw) <= 4:
            entries += struct.pack("<HHI", tag, kind, len(v)) + raw.ljust(4, b"\0")
        else:
            entries += struct.pack("<HHII", tag, kind, len(v), start + len(extra))
            extra += raw
    out = struct.pack("<2sHI", b"II", 42, 8) + struct.pack("<H", len(tags)) + entries + b"\0\0\0\0" + extra
    path = pathlib.Path(__file__).parent / "Fixtures" / f"USGS_13_{name}.tif"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(out.ljust(index, b"\0") + data)
    print(path.name, path.stat().st_size)


tile("n39w098", 51, 82, [(3, 21)])
tile("n39w097", 51, 83, [(3, 0)])
