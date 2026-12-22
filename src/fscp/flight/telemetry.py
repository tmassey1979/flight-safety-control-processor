"""State frame sent to the ground on rc_tx (FSCP-F-015, S-013; fpga-flight-control.md section 3d).

One fixed 42-byte payload, little-endian, at 5 Hz. The radio link wraps it (CRSF custom frame
on the primary link); the payload has its own CRC so the same bytes can be sent unchanged in a
satellite message later. The transmitter reads a status snapshot only: building a frame never
changes flight state.

Offset Size Field
  0    1   version (= 1)
  1    1   mode code (MODE_CODES)
  2    1   flags: b0 armed, b1 position valid, b2 altitude valid, b3 link 1 up, b4 link 2 up,
               b5 obstacle sensors fitted, b6 mixer saturated, b7 motor failed
  3    1   battery state (BatteryState value: 0 OK, 1 LOW, 2 RETURN, 3 LAND, 4 PACK_LOST)
  4    2   u16 time since power-on [s] (wraps after 18 h)
  6    4   i32 north of home [dm]
 10    4   i32 east of home [dm]
 14    2   i16 height above takeoff [dm]
 16    6   i16 x3 velocity north, east, down [cm/s]
 22    2   u16 heading [0.01 deg], 0..35999
 24    1   u8 current waypoint index
 25    1   u8 waypoints loaded
 26    1   u8 charge used for decisions (lowest pack) [%], 255 = unknown
 27    1   u8 packs OK
 28    5   pack 1: u16 voltage [10 mV], i16 current [0.1 A] (+ = discharging), u8 charge [%];
               missing reading = 0xFFFF / -32768 / 255
 33    5   pack 2: same
 38    2   u16 time until the battery return trigger at the present drain rate [s],
               0 = reached, 0xFFFF = unknown
 40    2   u16 CRC-16/CCITT-FALSE over bytes 0..39

Home frame (16 B): the state frame's position is relative to home, so a handheld that joins
late needs this. Sent at arming and every home_period_s:
  0 u8 0x81 (bit 7 = home frame, version 1) | 1 u8 flags (b0 home set) |
  2 i32 latitude [1e-7 deg] | 6 i32 longitude [1e-7 deg] | 10 i32 altitude MSL [cm] |
  14 u16 CRC-16/CCITT-FALSE over bytes 0..13

Rates are settable (TelemetryRates). The long-range radio setting gives about 50-115 B/s down,
so LONG_RANGE sends the state frame at 1 Hz and no obstacle summary. TelemetryTx builds each
frame when its slot comes up, so the newest data is always sent and nothing queues.

Satellite reuse: bytes 0..39 (40 B) go unchanged; the satellite layer's signature can replace
the CRC.
"""
from __future__ import annotations

import math
import struct

from dataclasses import dataclass

from .manager import BatteryState, FlightManager, Mode
from . import vecmath as vm

VERSION = 1
FRAME_LEN = 42
MODE_CODES = {Mode.DISARMED: 0, Mode.FLY: 1, Mode.HOLD_LEVEL: 2, Mode.LAND: 3,
              Mode.MOTORS_OFF: 4, Mode.MISSION: 5, Mode.RETURN: 6}
_BODY = struct.Struct("<BBBBHiihhhhHBBBB" + "HhB" * 2 + "H")
assert _BODY.size + 2 == FRAME_LEN

NO_VOLTS, NO_AMPS, NO_PCT = 0xFFFF, -32768, 255


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF): check value 0x29B1 for b'123456789'."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def _sat(x: float, lo: int, hi: int) -> int:
    return lo if x <= lo else hi if x >= hi else int(round(x))


def _pct(f: float | None) -> int:
    return NO_PCT if f is None or not math.isfinite(f) else _sat(f * 100.0, 0, 100)


def encode_state(m: FlightManager) -> bytes:
    x = m.est.x
    flags = ((m.mode not in (Mode.DISARMED, Mode.MOTORS_OFF)) << 0 | x.position_valid << 1 |
             x.altitude_valid << 2 | m.link_up(1) << 3 | m.link_up(2) << 4 |
             m.ctrl.c.obstacle_sensors_fitted << 5 | m.last_saturated << 6 |
             bool(m.disabled) << 7)
    hdg = math.degrees(vm.q_to_euler(x.q)[2]) % 360.0
    packs = []
    for k in (1, 2):
        v, a = m.pack_volts.get(k), m.pack_amps.get(k)
        packs += [NO_VOLTS if v is None else _sat(v * 100.0, 0, 0xFFFE),
                  NO_AMPS if a is None else _sat(a * 10.0, -32767, 32767),
                  _pct(m.pack_charge.get(k))]
    ttr = m.time_to_return()
    body = _BODY.pack(
        VERSION, MODE_CODES[m.mode], flags, m.battery_state.value, int(m.t) & 0xFFFF,
        _sat(x.p[0] * 10.0, -2**31, 2**31 - 1), _sat(x.p[1] * 10.0, -2**31, 2**31 - 1),
        _sat(-x.p[2] * 10.0, -32768, 32767),
        *(_sat(c * 100.0, -32768, 32767) for c in x.v),
        _sat(hdg * 100.0, 0, 35999) % 36000, min(m.wp_index, 255), min(len(m.mission), 255),
        _pct(m.battery), m.packs_ok, *packs, 0xFFFF if ttr is None else _sat(ttr, 0, 0xFFFE))
    return body + struct.pack("<H", crc16(body))


def decode_state(frame: bytes) -> dict | None:
    """Ground-side decoder. Returns None for a wrong length, version or CRC (frame dropped)."""
    if len(frame) != FRAME_LEN or frame[0] != VERSION:
        return None
    if struct.unpack_from("<H", frame, FRAME_LEN - 2)[0] != crc16(frame[:-2]):
        return None
    f = _BODY.unpack_from(frame)
    modes = {v: k for k, v in MODE_CODES.items()}
    out = {
        "mode": modes.get(f[1]), "armed": bool(f[2] & 1), "position_valid": bool(f[2] & 2),
        "altitude_valid": bool(f[2] & 4), "link1": bool(f[2] & 8), "link2": bool(f[2] & 16),
        "obstacle_sensors": bool(f[2] & 32), "saturated": bool(f[2] & 64), "motor_failed": bool(f[2] & 128),
        "battery_state": BatteryState(f[3]) if f[3] in {b.value for b in BatteryState} else None,
        "time_s": f[4], "north_m": f[5] / 10.0, "east_m": f[6] / 10.0, "height_m": f[7] / 10.0,
        "vel_ned_ms": (f[8] / 100.0, f[9] / 100.0, f[10] / 100.0), "heading_deg": f[11] / 100.0,
        "waypoint": f[12], "waypoints": f[13], "charge_pct": None if f[14] == NO_PCT else f[14],
        "packs_ok": f[15], "packs": [],
    }
    out["time_to_return_s"] = None if f[22] == 0xFFFF else f[22]
    for k in range(2):
        v, a, c = f[16 + 3 * k: 19 + 3 * k]
        out["packs"].append({"volts": None if v == NO_VOLTS else v / 100.0,
                             "amps": None if a == NO_AMPS else a / 10.0,
                             "charge_pct": None if c == NO_PCT else c})
    return out


HOME_TYPE = 0x81
HOME_LEN = 16
_HOME = struct.Struct("<BBiii")


def encode_home(m: FlightManager) -> bytes:
    lat, lon, alt = m.home or (0.0, 0.0, 0.0)
    body = _HOME.pack(HOME_TYPE, 1 if m.home else 0, int(round(lat * 1e7)), int(round(lon * 1e7)),
                      _sat(alt * 100.0, -2**31, 2**31 - 1))
    return body + struct.pack("<H", crc16(body))


def decode_home(frame: bytes) -> dict | None:
    if len(frame) != HOME_LEN or frame[0] != HOME_TYPE:
        return None
    if struct.unpack_from("<H", frame, HOME_LEN - 2)[0] != crc16(frame[:-2]):
        return None
    _, flags, lat, lon, alt = _HOME.unpack_from(frame)
    if not flags & 1:
        return {"home_set": False}
    return {"home_set": True, "lat_deg": lat * 1e-7, "lon_deg": lon * 1e-7, "alt_msl_m": alt / 100.0}


@dataclass(frozen=True)
class TelemetryRates:
    state_hz: float = 5.0
    obstacle_hz: float = 10.0       # obstacle summary (16 B); 0 = off
    home_period_s: float = 30.0


SHORT_RANGE = TelemetryRates()
LONG_RANGE = TelemetryRates(state_hz=1.0, obstacle_hz=0.0, home_period_s=30.0)


class TelemetryTx:
    """Chooses what rc_tx sends next. Each frame is built from the status snapshot at the
    moment its slot comes up (newest data, never a queue). Home goes first after arming."""

    def __init__(self, rates: TelemetryRates = SHORT_RANGE):
        self.rates = rates
        self.next_state = 0.0
        self.next_home = 0.0
        self.was_armed = False

    def poll(self, t: float, m: FlightManager) -> list[bytes]:
        out = []
        armed = m.mode not in (Mode.DISARMED, Mode.MOTORS_OFF)
        if (armed and not self.was_armed) or t >= self.next_home:
            out.append(encode_home(m))
            self.next_home = t + self.rates.home_period_s
        self.was_armed = armed
        if self.rates.state_hz > 0 and t >= self.next_state:
            out.append(encode_state(m))
            self.next_state = max(self.next_state + 1.0 / self.rates.state_hz, t)
        return out
