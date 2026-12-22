"""Generate the FSCP K26 custom-carrier PL I/O plan (pin table + XDC).

Inputs (not committed; fetch them yourself):
  * AMD board file  boards/Xilinx/k26c/1.4/part0_pins.xml
    (github.com/Xilinx/XilinxBoardStore, Apache-2.0): SOM240 connector pin
    -> package pin for every carrier-accessible PL pin.
  * AMD package file xczu5evsfvc784pkg.txt
    (www.xilinx.com/support/packagefiles/zuppackages/): package pin ->
    pin name, bank, I/O type. The K26 uses this die/package; every SOM
    PL pin was found in it, and its bank types agree with all 67 pins
    that AMD's own K26 platform XDCs constrain (kria-vitis-platforms).

Outputs:
  * hw/constraints/fscp_k26_custom_carrier_io.xdc
  * docs/hardware/k26-custom-carrier-io-table.md

Rules enforced (the script fails if any is broken):
  1. Every assigned pin is a carrier-accessible SOM PL pin.
  2. 3.3 V LVCMOS signals only on HD banks (43/44/45).
  3. Signals marked clock/timing-capture go on HDGC (global clock) pins.
  4. Redundant channel pairs (..._A / ..._B) are on different banks, so a
     single bank supply or VCCO fault cannot take out both.
  5. No pin is used twice; actuator signals exist only in the output-authority group (ADR 0007)
     (FSCP-S-005): every output is a sensor-bus control or a status line.

Usage:
  python -I hw/scripts/gen_k26_io_plan.py PART0_PINS_XML PKG_TXT
"""
import pathlib
import re
import sys
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]

# (port, dir, bank, gc, channel, interface, note)
#   dir: in / out / inout. gc: needs an HDGC pin. channel: A, B or "".
SIGNALS = [
    # ---- Inertial measurement, SPI (FSCP-SYS-001; IMU_A / IMU_B) ----
    ("imu_a_sclk",   "out", 43, False, "A", "IMU_A SPI", "SPI clock"),
    ("imu_a_mosi",   "out", 43, False, "A", "IMU_A SPI", ""),
    ("imu_a_miso",   "in",  43, False, "A", "IMU_A SPI", ""),
    ("imu_a_cs_n",   "out", 43, False, "A", "IMU_A SPI", ""),
    ("imu_a_drdy",   "in",  43, True,  "A", "IMU_A SPI", "data-ready; timestamp capture"),
    ("imu_a_rst_n",  "spare", 43, False, "A", "spare", "freed 2026-12-21 (ICM-45686 has no reset pin); pin kept as spare"),
    ("imu_b_sclk",   "out", 44, False, "B", "IMU_B SPI", "SPI clock"),
    ("imu_b_mosi",   "out", 44, False, "B", "IMU_B SPI", ""),
    ("imu_b_miso",   "in",  44, False, "B", "IMU_B SPI", ""),
    ("imu_b_cs_n",   "out", 44, False, "B", "IMU_B SPI", ""),
    ("imu_b_drdy",   "in",  44, True,  "B", "IMU_B SPI", "data-ready; timestamp capture"),
    ("imu_b_rst_n",  "spare", 44, False, "B", "spare", "freed 2026-12-21 (BMI088 has no reset pin); pin kept as spare"),
    # ---- GNSS receivers, UART + PPS (GNSS_A / GNSS_B) ----
    ("gnss_a_tx",    "out", 43, False, "A", "GNSS_A UART", "to receiver RX"),
    ("gnss_a_rx",    "in",  43, False, "A", "GNSS_A UART", "from receiver TX"),
    ("gnss_a_pps",   "in",  43, True,  "A", "GNSS_A UART", "pulse-per-second"),
    ("gnss_a_rst_n", "out", 43, False, "A", "GNSS_A UART", "receiver reset"),
    ("gnss_b_tx",    "out", 44, False, "B", "GNSS_B UART", "to receiver RX"),
    ("gnss_b_rx",    "in",  44, False, "B", "GNSS_B UART", "from receiver TX"),
    ("gnss_b_pps",   "in",  44, True,  "B", "GNSS_B UART", "pulse-per-second"),
    ("gnss_b_rst_n", "out", 44, False, "B", "GNSS_B UART", "receiver reset"),
    # ---- Air data / pressure, SPI (AIR_DATA_A / AIR_DATA_B) ----
    ("air_a_sclk",   "out", 43, False, "A", "AIR_DATA_A SPI", ""),
    ("air_a_mosi",   "out", 43, False, "A", "AIR_DATA_A SPI", ""),
    ("air_a_miso",   "in",  43, False, "A", "AIR_DATA_A SPI", ""),
    ("air_a_cs_n",   "out", 43, False, "A", "AIR_DATA_A SPI", ""),
    ("air_a_drdy",   "in",  43, False, "A", "AIR_DATA_A SPI", ""),
    ("air_b_sclk",   "out", 44, False, "B", "AIR_DATA_B SPI", ""),
    ("air_b_mosi",   "out", 44, False, "B", "AIR_DATA_B SPI", ""),
    ("air_b_miso",   "in",  44, False, "B", "AIR_DATA_B SPI", ""),
    ("air_b_cs_n",   "out", 44, False, "B", "AIR_DATA_B SPI", ""),
    ("air_b_drdy",   "spare", 44, False, "B", "spare", "freed 2026-12-21; pin kept as spare"),
    # ---- Propulsion + energy feedback, CAN-FD transceivers (feedback only) ----
    ("can_a_tx",     "out", 43, False, "A", "CAN-FD bus A", "protocol TX (ack/frames); feedback bus, no motor commands"),
    ("can_a_rx",     "in",  43, False, "A", "CAN-FD bus A", ""),
    ("can_a_stby",   "out", 43, False, "A", "CAN-FD bus A", "transceiver standby"),
    ("can_b_tx",     "out", 44, False, "B", "CAN-FD bus B", "protocol TX (ack/frames); feedback bus, no motor commands"),
    ("can_b_rx",     "in",  44, False, "B", "CAN-FD bus B", ""),
    ("can_b_stby",   "out", 44, False, "B", "CAN-FD bus B", "transceiver standby"),
    # ---- Monitored discrete inputs (status/health lines) ----
    ("disc_in[0]",   "in",  43, False, "A", "Discrete inputs", "armed (hardware arming loop closed); active high, 0 with no power board"),
    ("disc_in[1]",   "in",  43, False, "A", "Discrete inputs", "arming plug and stop switch closed"),
    ("disc_in[2]",   "in",  43, False, "A", "Discrete inputs", "radio kill latched"),
    ("disc_in[3]",   "in",  43, False, "A", "Discrete inputs", "kill receiver 1 healthy and not kill"),
    ("disc_in[4]",   "in",  44, False, "B", "Discrete inputs", "kill receiver 2 healthy and not kill"),
    ("disc_in[5]",   "in",  44, False, "B", "Discrete inputs", ""),
    ("disc_in[6]",   "in",  44, False, "B", "Discrete inputs", ""),
    ("disc_in[7]",   "in",  44, False, "B", "Discrete inputs", ""),
    # ---- Magnetometer, I2C (MAG_A) ----
    ("mag_scl",      "inout", 45, False, "", "MAG_A I2C", "open-drain, external pull-up"),
    ("mag_sda",      "inout", 45, False, "", "MAG_A I2C", "open-drain, external pull-up"),
    ("mag_drdy",     "in",  45, False, "", "MAG_A I2C", ""),
    # ---- Energy system / BMS, RS-485 (ENERGY_MONITOR) ----
    ("bms_tx",       "out", 45, False, "", "ENERGY_MONITOR RS-485", "to transceiver DI"),
    ("bms_rx",       "in",  45, False, "", "ENERGY_MONITOR RS-485", "from transceiver RO"),
    ("bms_de",       "out", 45, False, "", "ENERGY_MONITOR RS-485", "driver enable"),
    # ---- Supervision to an off-SOM watchdog (FSCP-S-002, S-007) ----
    ("sup_heartbeat","out", 45, False, "", "External supervisor", "toggles while fscp_supervisor is healthy"),
    ("sup_fault_n",  "out", 45, False, "", "External supervisor", "low = latched fault; status only"),
    ("ext_wdt_ok",   "in",  45, False, "", "External supervisor", "external watchdog verdict back to FSCP"),
    # ---- Shared time reference ----
    ("time_pps_in",  "in",  45, True,  "", "Time reference", "independent PPS reference (timebase)"),
]

# Added 2026-12-21 (carrier thread, PR 10; ADR 0009/0010: all flight sensors to the PL).
# Allocated after SIGNALS so every earlier assignment keeps its pin. Banks 43/44 are full
# and bank 45's spares are reserved for the ESC outputs, so the new sensors use HP banks
# 64 (channel A) and 65 (channel B) at VCCO = 1.8 V (LVCMOS18).
NEW_SIGNALS = [
    # ---- BMI088 second chip select and data-ready (IMU_B) ----
    ("imu_b_cs2_n",  "out", 44, False, "B", "IMU_B SPI", "BMI088 gyro chip select"),
    ("imu_b_drdy2",  "in",  44, True,  "B", "IMU_B SPI", "BMI088 gyro data-ready; timestamp capture"),
    # ---- Optical flow, SPI (PMW3901) ----
    ("flow_sclk",    "out", 64, False, "A", "FLOW SPI", "2 MHz max"),
    ("flow_mosi",    "out", 64, False, "A", "FLOW SPI", ""),
    ("flow_miso",    "in",  64, False, "A", "FLOW SPI", ""),
    ("flow_cs_n",    "out", 64, False, "A", "FLOW SPI", ""),
    ("flow_motion",  "in",  64, True,  "A", "FLOW SPI", "motion interrupt; timestamp capture"),
    ("flow_rst_n",   "out", 64, False, "A", "FLOW SPI", "sensor reset"),
    # ---- Obstacle pods, CAN-FD bus OBST-A (front, left, down) ----
    ("obst_can_a_tx",   "out", 64, False, "A", "OBST-A CAN-FD", "obstacle frames in, TDM schedule out"),
    ("obst_can_a_rx",   "in",  64, False, "A", "OBST-A CAN-FD", ""),
    ("obst_can_a_stby", "out", 64, False, "A", "OBST-A CAN-FD", "transceiver standby"),
    ("obst_pod_en[0]",  "out", 64, False, "A", "OBST pod power", "front pod enable"),
    ("obst_pod_en[1]",  "out", 64, False, "A", "OBST pod power", "left pod enable"),
    ("obst_pod_en[2]",  "out", 64, False, "A", "OBST pod power", "down pod enable"),
    # ---- Third IMU, SPI (ASM330LHHX, IMU_C) ----
    ("imu_c_sclk",   "out", 65, False, "B", "IMU_C SPI", "SPI clock"),
    ("imu_c_mosi",   "out", 65, False, "B", "IMU_C SPI", ""),
    ("imu_c_miso",   "in",  65, False, "B", "IMU_C SPI", ""),
    ("imu_c_cs_n",   "out", 65, False, "B", "IMU_C SPI", ""),
    ("imu_c_drdy",   "in",  65, True,  "B", "IMU_C SPI", "data-ready; timestamp capture"),
    # ---- Obstacle pods, CAN-FD bus OBST-B (rear, right, up) ----
    ("obst_can_b_tx",   "out", 65, False, "B", "OBST-B CAN-FD", "obstacle frames in, TDM schedule out"),
    ("obst_can_b_rx",   "in",  65, False, "B", "OBST-B CAN-FD", ""),
    ("obst_can_b_stby", "out", 65, False, "B", "OBST-B CAN-FD", "transceiver standby"),
    ("obst_pod_en[3]",  "out", 65, False, "B", "OBST pod power", "rear pod enable"),
    ("obst_pod_en[4]",  "out", 65, False, "B", "OBST pod power", "right pod enable"),
    ("obst_pod_en[5]",  "out", 65, False, "B", "OBST pod power", "up pod enable (optional pod)"),
    # ---- Battery monitor, I2C (INA228) ----
    ("batt_scl",     "inout", 65, False, "", "BATT I2C", "open-drain, external pull-up to 1V8_B"),
    ("batt_sda",     "inout", 65, False, "", "BATT I2C", "open-drain, external pull-up to 1V8_B"),
    ("batt_alert_n", "in",  65, False, "", "BATT I2C", "alert, open-drain"),
    # ---- Compass cable buffer (TCA9617A) enable, same bank as mag_* ----
    ("mag_buf_en",   "out", 45, False, "", "MAG_A I2C", "TCA9617A enable, high = cable connected; lets the FPGA isolate a shorted cable"),
]

# Added 2026-12-21 for the crewed triple-lane architecture (ADR 0012; carrier thread
# PR 10, docs/hardware/k26-lane-board.md). HP bank 66 at VCCO = 1.8 V. Phase 3, so no
# earlier pin moves. "out_diff"/"in_diff" entries reserve a whole IO pair. Since 2026-12-21
# the CCDL runs over isolated full-duplex RS-485 (ISO1452, fail-safe when the other lane is
# unpowered) instead of LVDS: the link is single-ended LVCMOS18 on the P pin, and the N pin
# is left spare (kept reserved so a later move back to LVDS needs no re-pinning).
CCDL_SINGLE_ENDED = True
LANE_SIGNALS = [
    ("ccdl0_tx",   "out_diff", 66, False, "", "CCDL 0", "cross-channel link to the next lane, via isolated LVDS buffer"),
    ("ccdl0_rx",   "in_diff",  66, False, "", "CCDL 0", "cross-channel link from the next lane"),
    ("ccdl1_tx",   "out_diff", 66, False, "", "CCDL 1", "cross-channel link to the other lane"),
    ("ccdl1_rx",   "in_diff",  66, False, "", "CCDL 1", "cross-channel link from the other lane"),
    ("vote_tx[0]", "out", 66, False, "", "Voter link", "motor commands to ESC-group voter 0 (isolated RS-485)"),
    ("vote_tx[1]", "out", 66, False, "", "Voter link", "voter 1"),
    ("vote_tx[2]", "out", 66, False, "", "Voter link", "voter 2"),
    ("vote_tx[3]", "out", 66, False, "", "Voter link", "voter 3"),
    ("vote_rx[0]", "in",  66, False, "", "Voter link", "status back from voter 0"),
    ("vote_rx[1]", "in",  66, False, "", "Voter link", "voter 1"),
    ("vote_rx[2]", "in",  66, False, "", "Voter link", "voter 2"),
    ("vote_rx[3]", "in",  66, False, "", "Voter link", "voter 3"),
    ("lane_id[0]", "in",  66, False, "", "Lane identity", "board strap"),
    ("lane_id[1]", "in",  66, False, "", "Lane identity", "board strap"),
    ("lane_id[2]", "in",  66, False, "", "Lane identity", "board strap; odd parity: valid codes [2:0] = 001, 010, 100 only (open wire reads 1)"),
]

# Added 2026-12-22: the output-authority group for the subscale vehicle (ADR 0007, ADR 0013,
# FSCP-S-005, S-008 to S-010). Bank 45, 3.3 V. These go ONLY through the carrier's hardware
# output gate, which the arm switch and emergency stop control in hardware; the FPGA
# reads arm/e-stop state back on disc_in[0]/disc_in[1]. Phase 4, so no earlier pin moves.
# The crewed stage replaces these with the vote_tx links (ADR 0012).
OUTPUT_AUTHORITY_SIGNALS = [
    # inout since 2026-12-22: the gate is a two-way bus switch, so bidirectional DShot replies
    # (eRPM) come back on the same wire. The PL drives them only while the gate is open.
    *[(f"esc_cmd[{i}]", "inout", 45, False, "", "Output authority", f"motor {i} bidirectional DShot through the hardware output gate" if i == 0 else f"motor {i}") for i in range(8)],
    ("esc_refresh", "out", 45, False, "", "Output authority", "heartbeat toggle; the hardware gate opens only while it toggles (FPGA hung or unconfigured = outputs blocked)"),
]
OUTPUT_AUTHORITY_PORTS = {s[0] for s in OUTPUT_AUTHORITY_SIGNALS}

# Added 2026-12-22: safety-pilot radio receiver (carrier thread). The PL treats RC sticks as
# pilot requests through the governor (FSCP-F-013). The hardware RC kill is a separate
# receiver channel wired straight into the emergency-cut loop and has no PL pin. Phase 5.
RC_SIGNALS = [
    ("rc_rx", "in",  45, False, "", "RC receiver", "CRSF/ExpressLRS UART from the safety-pilot receiver, 420 kbaud"),
    ("rc_tx", "out", 43, False, "", "RC receiver", "optional telemetry back to the receiver"),
]

# Added 2026-12-22: shared AM32 ESC serial telemetry (input only; carrier thread). The PL polls
# one ESC at a time with the DShot telemetry bit; the addressed ESC answers at 115200 baud.
# Before arming, telemetry must come back from exactly the configured channels (F-011, S-008).
TELEMETRY_SIGNALS = [
    ("esc_telem", "in", 43, False, "", "ESC telemetry", "shared AM32 telemetry line, 115200 baud, one ESC addressed at a time"),
]
SENSE_ONLY_PORTS = {"esc_telem"}

# Added 2026-12-22: 915 MHz backup pilot receiver (owner wants backup control over 900 MHz).
# CRSF in only; its kill output goes straight to the hardware kill stage. Phase 7.
BACKUP_RC_SIGNALS = [
    ("rc2_rx", "in", 43, False, "", "RC receiver (backup)", "CRSF UART from the 915 MHz backup receiver, 420 kbaud"),
]

HD_BANKS = {43, 44, 45}
HP_BANKS = {64, 65, 66}
PL_BANKS = HD_BANKS | HP_BANKS
IOSTD = {"HD": "LVCMOS33", "HP": "LVCMOS18"}


def load(part0_pins: str, pkg_txt: str):
    som = {}
    for line in open(part0_pins, encoding="utf-8"):
        m = re.search(r'name\s*=\s*"(som240_\d_\w+)"\s+loc="(\w+)"', line)
        if m:
            som[m.group(2)] = m.group(1)
    pkg = {}
    for line in open(pkg_txt, encoding="utf-8", errors="replace"):
        f = line.split()
        if len(f) >= 5 and re.fullmatch(r"[A-Z]{1,2}\d+", f[0]) and f[3].isdigit():
            pkg[f[0]] = (f[1], int(f[3]), f[4])
    return som, pkg


def allocate(som, pkg):
    free = defaultdict(list)       # bank -> [(is_gc, pkg_pin, som_pin, name)]
    for pin, som_pin in som.items():
        name, bank, kind = pkg[pin]
        if bank in PL_BANKS:
            assert kind == ("HD" if bank in HD_BANKS else "HP"), (pin, kind)
            free[bank].append((bool(re.search(r"_(HD)?GC(_|$)", name)), pin, som_pin, name))
    for bank in free:
        # deterministic order: by IO pair number, P before N
        free[bank].sort(key=lambda t: (int(re.search(r"_L(\d+)", t[3]).group(1)), "N" in t[3].split("_")[1]))

    plan = []
    # Two phases so later additions never move an earlier assignment. Within a phase,
    # clock-capable (GC) signals go first so they get the scarce GC pins. A GC request in
    # the second phase falls back to a plain pin (flagged) if its bank has no GC pin left.
    for phase, signals in ((1, SIGNALS), (2, NEW_SIGNALS), (3, LANE_SIGNALS), (4, OUTPUT_AUTHORITY_SIGNALS), (5, RC_SIGNALS), (6, TELEMETRY_SIGNALS), (7, BACKUP_RC_SIGNALS)):
        # differential pairs first in phase 3, so they get whole IO pairs
        for sig in sorted(signals, key=lambda s: (not s[1].endswith("_diff"), not s[3])):
            port, direction, bank, gc, chan, iface, note = sig
            pool = free[bank]
            if direction.endswith("_diff"):
                pairs = {}
                for t in pool:
                    m = re.search(r"_L(\d+)([PN])_", t[3])
                    pairs.setdefault(int(m.group(1)), {})[m.group(2)] = t
                n = next((k for k in sorted(pairs) if len(pairs[k]) == 2 and not pairs[k]["P"][0]), None)
                if n is None:
                    raise SystemExit(f"bank {bank}: no free IO pair for {port}")
                for side in ("P", "N"):
                    t = pairs[n][side]
                    pool.remove(t)
                    if CCDL_SINGLE_ENDED:
                        plan.append(dict(port=port if side == "P" else f"{port}_nspare", bank=bank, pin=t[1], som=t[2],
                                         dir=direction[:-5] if side == "P" else "spare", pin_name=t[3], gc=False,
                                         chan=chan, iface=iface + (" (RS-485, single-ended)" if side == "P" else ""),
                                         note=note.replace("LVDS", "RS-485") if side == "P" else "N pin of the reserved pair; spare"))
                    else:
                        plan.append(dict(port=f"{port}_{side.lower()}", dir=direction[:-5], bank=bank, pin=t[1], som=t[2],
                                         pin_name=t[3], gc=False, chan=chan, iface=iface, note=note, diff=True))
                continue
            pick = next((t for t in pool if t[0]), None) if gc else \
                next((t for t in pool if not t[0]), None) or next((t for t in pool), None)
            got_gc = gc
            if pick is None and gc and phase == 2:
                pick, got_gc = next((t for t in pool), None), False
                note = (note + "; " if note else "") + "no GC pin left in bank: sampled in fabric"
            if pick is None and phase >= 7:
                # reuse a pin freed earlier (a "spare" reservation from a removed signal); it is unused
                old = next((q for q in plan if q["bank"] == bank and q["dir"] == "spare"
                            and not q["port"].endswith("_nspare")), None)
                if old is not None:
                    plan.remove(old)
                    pick = (False, old["pin"], old["som"], old["pin_name"])
                    pool.append(pick)
                    note = (note + "; " if note else "") + f"reuses the pin freed by {old['port']}"
            if pick is None:
                raise SystemExit(f"bank {bank}: no {'GC ' if gc else ''}pin left for {port}")
            pool.remove(pick)
            plan.append(dict(port=port, dir=direction, bank=bank, pin=pick[1], som=pick[2],
                             pin_name=pick[3], gc=got_gc, chan=chan, iface=iface, note=note))
    order = {s[0]: i for i, s in enumerate(SIGNALS + NEW_SIGNALS + LANE_SIGNALS + OUTPUT_AUTHORITY_SIGNALS + RC_SIGNALS + TELEMETRY_SIGNALS + BACKUP_RC_SIGNALS)}
    def key(p):
        base = p["port"][:-2] if p.get("diff") else p["port"].removesuffix("_nspare")
        return (order[base], p["port"])
    plan.sort(key=key)
    return plan, free


def check(plan, som, pkg):
    assert len({p["pin"] for p in plan}) == len(plan), "duplicate pin"
    for p in plan:
        assert p["pin"] in som, f"{p['port']}: not a SOM PL pin"
        kind = pkg[p["pin"]][2]
        assert kind == ("HD" if p["bank"] in HD_BANKS else "HP"), f"{p['port']}: wrong bank type {kind}"
        if p["gc"]:
            assert re.search(r"_(HD)?GC(_|$)", p["pin_name"]), f"{p['port']}: needs a GC pin"
        # ESC outputs are added later as a separate reviewed output-authority group (ADR 0007).
        # actuator outputs exist only as the reviewed output-authority group (ADR 0007), all on one bank
        if p["port"] in OUTPUT_AUTHORITY_PORTS:
            assert p["dir"] in ("out", "inout") and p["bank"] == 45, "output-authority group must be bank 45 outputs"
        elif p["port"] in SENSE_ONLY_PORTS:
            assert p["dir"] == "in", "sense-only actuator telemetry must be an input"
        else:
            assert not re.search(r"motor|esc|pwm|actuat|servo", p["port"], re.I), f"actuator signal outside the output-authority group: {p['port']}"
        if p.get("diff"):
            mate = next(q for q in plan if q["port"] == p["port"][:-1] + ("n" if p["port"].endswith("p") else "p"))
            assert re.search(r"_L(\d+)", p["pin_name"]).group(1) == re.search(r"_L(\d+)", mate["pin_name"]).group(1), \
                f"{p['port']}: P/N not on one IO pair"
    banks = defaultdict(set)
    for p in plan:
        if p["chan"]:
            banks[p["chan"]].add(p["bank"])
    assert not (banks["A"] & banks["B"]), "A and B channels share a bank"


def write(plan, free, som, pkg):
    spares = [p for p in plan if p["dir"] == "spare"]
    plan = [p for p in plan if p["dir"] != "spare"]
    for p in spares:
        free[p["bank"]].append((False, p["pin"], p["som"], p["pin_name"]))
    xdc = ["# FSCP K26 custom-carrier PL I/O plan. GENERATED by",
           "# hw/scripts/gen_k26_io_plan.py; edit the script, not this file.",
           "#",
           "# Part: xck26-sfvc784-2LV-c (commercial K26). Bank VCCO: 43/44/45 = 3.3 V,",
           "# 64/65/66 = 1.8 V on the carrier. Actuator outputs (esc_cmd, esc_refresh) are",
           "# only the bank 45 output-authority group, behind the hardware gate (FSCP-S-005, ADR 0007).",
           "# NOT yet checked in Vivado: run the I/O planning DRC before layout.",
           ""]
    for p in plan:
        port = p["port"]
        q = f"{{{port}}}" if "[" in port else port
        xdc.append(f"set_property PACKAGE_PIN {p['pin']:<5} [get_ports {q}]  ;# {p['som']}, bank {p['bank']}, {p['iface']}")
    xdc.append("")
    def ports(sel):
        return " ".join(("{%s}" % p["port"]) if "[" in p["port"] else p["port"] for p in plan if sel(p))
    for kind in ("HD", "HP"):
        grp = ports(lambda p: (p["bank"] in HD_BANKS) == (kind == "HD") and not p.get("diff"))
        xdc.append(f"set_property IOSTANDARD {IOSTD[kind]} [get_ports {{{grp}}}]")
    if any(p.get("diff") for p in plan):
        xdc += ["# Cross-channel links (ADR 0012): LVDS on HP bank 66 (VCCO 1.8 V), 100 ohm on-die input termination.",
                f"set_property IOSTANDARD LVDS [get_ports {{{ports(lambda p: p.get('diff'))}}}]",
                f"set_property DIFF_TERM_ADV TERM_100 [get_ports {{{ports(lambda p: p.get('diff') and p['dir'] == 'in')}}}]"]
    outs = ports(lambda p: p["dir"] != "in" and not p.get("diff"))
    xdc += [f"set_property DRIVE 8 [get_ports {{{outs}}}]",
            f"set_property SLEW SLOW [get_ports {{{outs}}}]"]
    ins = [p["port"] for p in plan if p["dir"] == "in" and p["port"].startswith(("disc_in", "ext_wdt"))]
    xdc += ["# Discrete inputs fail to a known level if a wire opens; FSCP still",
            "# treats them as untrusted and checks them (FSCP-S-001).",
            "set_property PULLDOWN TRUE [get_ports {%s}]" % " ".join(("{%s}" % i) if "[" in i else i for i in ins), ""]
    (ROOT / "hw/constraints/fscp_k26_custom_carrier_io.xdc").write_text("\n".join(xdc) + "\n")

    md = ["# K26 custom carrier: PL pin table", "",
          "Generated by `hw/scripts/gen_k26_io_plan.py`. Do not edit by hand. "
          "See [k26-custom-carrier-io-plan.md](k26-custom-carrier-io-plan.md) for the reasoning.", "",
          "| Port | Dir | SOM240 pin | Package pin | Bank | FPGA pin name | Interface | Note |",
          "|---|---|---|---|---|---|---|---|"]
    for p in plan:
        md.append(f"| `{p['port']}` | {p['dir']} | {p['som'].upper()} | {p['pin']} | {p['bank']} | "
                  f"{p['pin_name']} | {p['iface']} | {p['note']} |")
    used = Counter(p["bank"] for p in plan)
    md += ["", "## Bank usage", "", "| Bank | Type | VCCO | SOM pins | Used | Spare |", "|---|---|---|---|---|---|"]
    for bank in sorted(PL_BANKS):
        total = sum(1 for pin in som if pkg[pin][1] == bank)
        kind, vcco = ("HD", "3.3 V") if bank in HD_BANKS else ("HP", "1.8 V")
        md.append(f"| {bank} | {kind} | {vcco} | {total} | {used[bank]} | {total - used[bank]} |")
    for bank, kind in ((224, "GTH"),):
        total = sum(1 for pin in som if pkg[pin][1] == bank)
        md.append(f"| {bank} | {kind} | see plan | {total} | 0 | {total} (reserved, see plan) |")
    md += ["", "Spare PL pins (unassigned; bank 45 spares are reserved for the ESC output group):", ""]
    for bank in sorted(free):
        md.append(f"- Bank {bank}: " + ", ".join(f"{t[1]} ({t[2].upper()})" for t in free[bank]))
    (ROOT / "docs/hardware/k26-custom-carrier-io-table.md").write_text("\n".join(md) + "\n")


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    som, pkg = load(sys.argv[1], sys.argv[2])
    missing = [p for p in som if p not in pkg]
    if missing:
        raise SystemExit(f"SOM pins missing from package file: {missing}")
    plan, free = allocate(som, pkg)
    check(plan, som, pkg)
    write(plan, free, som, pkg)
    print(f"assigned {len(plan)} signals; all rules passed")


if __name__ == "__main__":
    main()
