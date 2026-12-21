#!/usr/bin/env python
"""Generate AutoCAN test fixtures: demo.dbc, demo.asc, demo.blf.

Run with ZCode's interpreter:
    zcode-python tests/fixtures/gen_fixtures.py

The fixtures intentionally cover every case required by docs/SPEC.md §7B:
standard + extended frames, Intel + Motorola byte order, signed + unsigned
signals, multiplexed signals, multiple periodic messages with different
cycles, and two injected anomalies:
  * EngineData (0x123) drops 5 frames between t=15.0s and t=15.6s (gap 0.6s).
  * BatteryVoltage (0x18FF10A5) spikes to 600 V at t=10s, above its DBC max 500 V.
  * VehicleSpeed (0x456) jumps 60 -> 180 -> 60 km/h around t=8..9s.
An unknown CAN ID (0x7FF, absent from the DBC) appears every 2 s.
Messages are encoded through cantools itself, so DBC and logs stay consistent.
"""
from __future__ import annotations

import os
import sys

import can
import cantools
from cantools.database import Database, Message, Node, Signal
from cantools.database.conversion import LinearConversion, NamedSignalConversion

# cantools >= 45 moved scale/offset/choices into Conversion objects.
# gen_fixtures targets the verified environment (cantools 46.x); reading back
# loaded DBCs still exposes compat properties (.scale/.offset/.choices), so the
# analysis code in skills/ and tests/ works across cantools 39-46.
def conv(scale: float = 1, offset: float = 0) -> LinearConversion:
    # is_float=False: raw bits are plain unsigned/signed integers scaled by
    # `scale`. (cantools >= 45 treats is_float=True as IEEE float bit patterns.)
    return LinearConversion(scale=scale, offset=offset, is_float=False)


def named(choices: dict) -> NamedSignalConversion:
    return NamedSignalConversion(scale=1, offset=0, choices=choices, is_float=False)

HERE = os.path.dirname(os.path.abspath(__file__))

DURATION_S = 20.0
UNKNOWN_ID = 0x7FF

ENGINE_ID = 0x123          # standard frame, 100 ms cycle, Intel, unsigned
VEHICLE_ID = 0x456         # standard frame, 1000 ms cycle
BATTERY_ID = 0x18FF10A5    # extended frame, 500 ms cycle, Motorola, signed current
MUX_ID = 0x321             # standard frame, 200 ms cycle, multiplexed


def build_dbc() -> Database:
    engine = Message(
        frame_id=ENGINE_ID, name="EngineData", length=8, cycle_time=100,
        senders=["EMS"],
        signals=[
            Signal("EngineSpeed", start=0, length=16, byte_order="little_endian",
                   is_signed=False, conversion=conv(0.25, 0), minimum=0, maximum=8000, unit="rpm"),
            Signal("CoolantTemp", start=16, length=8, byte_order="little_endian",
                   is_signed=False, conversion=conv(1, -40), minimum=-40, maximum=215, unit="degC"),
            Signal("ThrottlePos", start=24, length=8, byte_order="little_endian",
                   is_signed=False, conversion=conv(0.4, 0), minimum=0, maximum=100, unit="%"),
        ],
    )
    vehicle = Message(
        frame_id=VEHICLE_ID, name="VehicleStatus", length=8, cycle_time=1000,
        senders=["ABS"],
        signals=[
            Signal("VehicleSpeed", start=0, length=16, byte_order="little_endian",
                   is_signed=False, conversion=conv(0.01, 0), minimum=0, maximum=300, unit="km/h"),
            Signal("GearPosition", start=16, length=3, byte_order="little_endian",
                   is_signed=False, conversion=named({0: "N", 1: "D", 2: "R", 3: "P"})),
        ],
    )
    battery = Message(
        frame_id=BATTERY_ID, name="BatteryStatus", length=8, cycle_time=500,
        senders=["BMS"], is_extended_frame=True,
        signals=[
            # Motorola (big endian): 16-bit voltage in bytes 0-1.
            Signal("BatteryVoltage", start=7, length=16, byte_order="big_endian",
                   is_signed=False, conversion=conv(0.1, 0), minimum=0, maximum=500, unit="V"),
            # Motorola signed: current in bytes 2-3, may be negative (charge/discharge).
            Signal("BatteryCurrent", start=23, length=16, byte_order="big_endian",
                   is_signed=True, conversion=conv(0.1, 0), minimum=-3200, maximum=3200, unit="A"),
        ],
    )
    muxed = Message(
        frame_id=MUX_ID, name="MuxStatus", length=8, cycle_time=200,
        senders=["BCM"],
        signals=[
            Signal("MuxSel", start=0, length=8, byte_order="little_endian",
                   is_signed=False, is_multiplexer=True, multiplexer_ids=[0, 1]),
            Signal("SysVoltage", start=8, length=16, byte_order="little_endian",
                   is_signed=False, conversion=conv(0.1, 0), minimum=0, maximum=500, unit="V",
                   multiplexer_signal="MuxSel", multiplexer_ids=[0]),
            Signal("SysCurrent", start=8, length=16, byte_order="little_endian",
                   is_signed=True, conversion=conv(0.1, 0), minimum=-3200, maximum=3200, unit="A",
                   multiplexer_signal="MuxSel", multiplexer_ids=[1]),
        ],
    )
    return Database(
        messages=[engine, vehicle, battery, muxed],
        nodes=[Node("EMS"), Node("ABS"), Node("BMS"), Node("BCM"), Node("Gateway")],
        version="autocan-demo-1.0",
    )


def build_message_plan(db: Database) -> list[can.Message]:
    """Return the ordered can.Message list shared by ASC and BLF outputs."""
    plan: list[can.Message] = []

    def add(ts: float, frame_id: int, payload: bytes, extended: bool) -> None:
        plan.append(can.Message(
            timestamp=ts, channel=1, arbitration_id=frame_id,
            is_extended_id=extended, data=payload, dlc=len(payload),
        ))

    engine_data = {0x123: 0}
    # Integer step scheduling: t = round(i * step, 6) keeps every timestamp an
    # exact 6-decimal value, so condition checks and logged timestamps agree.
    step = 0.01
    period_steps = {ENGINE_ID: 10, VEHICLE_ID: 100, BATTERY_ID: 50,
                    MUX_ID: 20, UNKNOWN_ID: 200}
    engine_gap = (15.0, 15.6)          # EngineData blackout window (injected anomaly)
    mux_toggle = 0
    for i in range(int(DURATION_S / step) + 1):
        t = round(i * step, 6)
        for fid in (ENGINE_ID, VEHICLE_ID, BATTERY_ID, MUX_ID, UNKNOWN_ID):
            if i % period_steps[fid] != 0:
                continue

            if fid == ENGINE_ID:
                if engine_gap[0] <= t < engine_gap[1]:
                    continue  # blackout: scheduled but not sent
                rpm_raw = 12000 + 2 * int(t)          # 3000 rpm + ramp
                payload = db.encode_message(fid, {
                    "EngineSpeed": rpm_raw * 0.25,
                    "CoolantTemp": 60.0,
                    "ThrottlePos": 20.0,
                })
                add(t, fid, payload, extended=False)
                engine_data[fid] += 1

            elif fid == VEHICLE_ID:
                speed = 180.0 if 8.0 <= t < 10.0 else 60.0   # injected spike window
                payload = db.encode_message(fid, {"VehicleSpeed": speed, "GearPosition": 1})
                add(t, fid, payload, extended=False)

            elif fid == BATTERY_ID:
                # Out-of-range injection at t=10s: 600 V exceeds DBC maximum 500 V.
                # Encoded manually (cantools would reject an out-of-range physical value).
                voltage_raw = 6000 if abs(t - 10.0) < 1e-9 else 4000   # 400 V nominal
                current_raw = -250 + 5 * int(t)                        # -25 A -> ramp, signed
                payload = bytes([
                    (voltage_raw >> 8) & 0xFF, voltage_raw & 0xFF,          # big endian
                    (current_raw >> 8) & 0xFF, current_raw & 0xFF,          # big endian signed
                    0, 0, 0, 0,
                ])
                add(t, fid, payload, extended=True)

            elif fid == MUX_ID:
                mux_toggle ^= 1
                if mux_toggle == 0:
                    payload = db.encode_message(fid, {"MuxSel": 0, "SysVoltage": 24.0})
                else:
                    payload = db.encode_message(fid, {"MuxSel": 1, "SysCurrent": -10.0})
                add(t, fid, payload, extended=False)

            elif fid == UNKNOWN_ID:
                add(t, fid, b"\x01\x02\x03\x04", extended=False)

    plan.sort(key=lambda m: m.timestamp)
    return plan, engine_data


def main() -> int:
    db = build_dbc()
    dbc_path = os.path.join(HERE, "demo.dbc")
    with open(dbc_path, "w", encoding="ascii") as f:
        f.write(db.as_dbc_string())
    print(f"wrote {dbc_path} ({len(db.messages)} messages)")

    plan, engine_counts = build_message_plan(db)
    print(f"planned {len(plan)} frames; EngineData frames sent: {engine_counts[0x123]}")

    asc_path = os.path.join(HERE, "demo.asc")
    with can.ASCWriter(asc_path) as writer:
        for msg in plan:
            writer.on_message_received(msg)
    print(f"wrote {asc_path} ({len(plan)} frames)")

    blf_path = os.path.join(HERE, "demo.blf")
    with can.BLFWriter(blf_path) as writer:
        for msg in plan:
            writer.on_message_received(msg)
    print(f"wrote {blf_path} ({len(plan)} frames)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
