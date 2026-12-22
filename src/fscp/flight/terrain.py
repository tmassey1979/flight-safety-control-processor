"""Ground elevation table ("FSTR" v1) for terrain-following limits (owner, 2026-12-22).

The app builds the table from USGS elevation data before takeoff. The A53 loads it into PL
memory while disarmed. It is CRC-checked, accepted or refused whole, and locked at arming.
The PL only uses ground DIFFERENCES from the home cell, never GNSS altitude against map
height (the vertical datums differ). It never replaces the obstacle sensors: the map holds
bare ground, not trees or buildings. FSCP-S-013.

Layout v1, little endian, 64-byte header (agreed with the app's terrain thread):
  0 magic "FSTR" | 4 u16 version=1 | 6 u16 header bytes=64 | 8 u16 rows | 10 u16 cols
  12 u32 cell size cm | 16 i32 SW lat 1e-7 deg | 20 i32 SW lon 1e-7 deg
  24 i32 reference height dm (NAVD88) | 28 u32 mm per deg lat | 32 u32 mm per deg lon
  36 u16 clearance dm | 38 u16 ceiling margin dm | 40 u32 source date | 44 u32 created
  48 u32 payload bytes | 52 u32 payload CRC | 56 u32 zero | 60 u32 CRC of bytes 0..59
Payload: rows south to north, each west to east; per cell i16 lowest, i16 highest (dm above
the reference). CRC-32 as zlib.
"""
from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass

HDR = struct.Struct("<4sHHHHIiiiIIHHIIIIII")
assert HDR.size == 64
MAX_CELLS = 128


class TerrainError(ValueError):
    pass


@dataclass(frozen=True)
class TerrainMap:
    rows: int
    cols: int
    cell_m: float
    sw_lat: float           # degrees
    sw_lon: float
    m_per_deg_lat: float
    m_per_deg_lon: float
    clearance_m: float
    margin_m: float
    lo: tuple               # metres above the reference, row-major, south row first
    hi: tuple
    origin_n: float = 0.0   # SW corner position in the local NED frame (set by bind_home)
    origin_e: float = 0.0

    # ------------------------------------------------------------------ format
    @staticmethod
    def parse(blob: bytes) -> "TerrainMap":
        if len(blob) < 64:
            raise TerrainError("short")
        f = HDR.unpack_from(blob)
        (magic, ver, hbytes, rows, cols, cell_cm, lat7, lon7, _ref, mmlat, mmlon,
         clr, mar, _src, _created, pbytes, pcrc, zero, hcrc) = f
        if magic != b"FSTR" or ver != 1 or hbytes != 64 or zero != 0:
            raise TerrainError("bad_header")
        if zlib.crc32(blob[:60]) != hcrc:
            raise TerrainError("header_crc")
        if not (1 <= rows <= MAX_CELLS and 1 <= cols <= MAX_CELLS) or cell_cm == 0 or mmlat == 0 or mmlon == 0:
            raise TerrainError("bad_dimensions")
        if pbytes != rows * cols * 4 or len(blob) != 64 + pbytes:
            raise TerrainError("bad_length")
        payload = blob[64:]
        if zlib.crc32(payload) != pcrc:
            raise TerrainError("payload_crc")
        vals = struct.unpack(f"<{rows * cols * 2}h", payload)
        lo, hi = vals[0::2], vals[1::2]
        if any(a > b for a, b in zip(lo, hi)):
            raise TerrainError("lo_above_hi")
        return TerrainMap(rows, cols, cell_cm / 100.0, lat7 * 1e-7, lon7 * 1e-7, mmlat / 1000.0,
                          mmlon / 1000.0, clr / 10.0, mar / 10.0,
                          tuple(v / 10.0 for v in lo), tuple(v / 10.0 for v in hi))

    @staticmethod
    def build(lo_dm, hi_dm, rows, cols, cell_m, sw_lat, sw_lon, clearance_m=30.0, margin_m=5.0,
              m_per_deg_lat=111_000.0, m_per_deg_lon=85_000.0) -> bytes:
        """Write a v1 table (used by tests and as the reference for the app library)."""
        payload = b"".join(struct.pack("<hh", a, b) for a, b in zip(lo_dm, hi_dm))
        head = HDR.pack(b"FSTR", 1, 64, rows, cols, round(cell_m * 100), round(sw_lat * 1e7),
                        round(sw_lon * 1e7), 0, round(m_per_deg_lat * 1000), round(m_per_deg_lon * 1000),
                        round(clearance_m * 10), round(margin_m * 10), 0, 0, len(payload),
                        zlib.crc32(payload), 0, 0)
        return head[:60] + struct.pack("<I", zlib.crc32(head[:60])) + payload

    # ------------------------------------------------------------------ geometry
    def bind_home(self, home_lat: float, home_lon: float) -> "TerrainMap":
        """Place the map in the local NED frame (home = origin)."""
        n = (self.sw_lat - home_lat) * self.m_per_deg_lat
        e = (self.sw_lon - home_lon) * self.m_per_deg_lon
        return TerrainMap(**{**self.__dict__, "origin_n": n, "origin_e": e})

    def _rc(self, n: float, e: float):
        r = math.floor((n - self.origin_n) / self.cell_m)
        c = math.floor((e - self.origin_e) / self.cell_m)
        return r, c

    def covers(self, n: float, e: float) -> bool:
        r, c = self._rc(n, e)
        return 0 <= r < self.rows and 0 <= c < self.cols

    def covers_circle(self, radius: float) -> bool:
        return all(self.covers(radius * math.cos(a), radius * math.sin(a)) for a in
                   [k * math.pi / 32 for k in range(64)]) and self.covers(0.0, 0.0)

    def _cells_within(self, n: float, e: float, radius: float):
        """Cell indices in the square window, or None if any of it is off the table (no data:
        callers then fail safe instead of silently skipping unseen ground)."""
        r0, c0 = self._rc(n, e)
        k = max(1, math.ceil(radius / self.cell_m))
        if r0 - k < 0 or c0 - k < 0 or r0 + k >= self.rows or c0 + k >= self.cols:
            return None
        return [r * self.cols + c for r in range(r0 - k, r0 + k + 1) for c in range(c0 - k, c0 + k + 1)]

    def lowest_within(self, n, e, radius) -> float:
        cells = self._cells_within(n, e, radius)
        return -math.inf if cells is None else min(self.lo[i] for i in cells)

    def highest_within(self, n, e, radius) -> float:
        cells = self._cells_within(n, e, radius)
        return math.inf if cells is None else max(self.hi[i] for i in cells)

    def home_cell(self):
        r, c = self._rc(0.0, 0.0)
        i = r * self.cols + c
        return self.lo[i], self.hi[i]

    def along(self, a, b, fn, radius=0.0):
        """Sample fn(n, e, radius) every half cell along the segment a->b (NED, z ignored)."""
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, math.ceil(d / (0.5 * self.cell_m)))
        return [fn(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, radius) for k in range(n + 1)]
