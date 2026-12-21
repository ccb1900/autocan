#!/usr/bin/env python
"""Generate the synthetic EREV startup-scenario fixtures (AutoCAN 0.5.0 cases).

Two scenarios share one small DBC (startup.dbc) and differ only in policy:

  startup_ok.blf/.asc    — nominal sequence:
      start_cmd -> cranking -> running -> (1.5 s stability) load_permit
      -> load_apply
  startup_fault.blf/.asc — injected anomaly: the generator load is applied
      BEFORE load_permit (premature), everything else identical.

Run with ZCode's interpreter:
    zcode-python -I tests/fixtures/gen_startup_scenario.py

The expected-event template for both lives in tests/cases/*.yaml; the runner
asserts that first_deviation() finds nothing in the OK case and locates the
premature load_apply in the fault case. Events are physical-side proxies:
the synthetic scenario models an EREV where cranking is done electrically
(positive torque request) and generation is a negative request, mirroring
the real case recorded in knowledge/domains/erev-start.md.
"""
from __future__ import annotations

import os

import can
import cantools
from cantools.database import Database, Message, Signal
from cantools.database.conversion import LinearConversion

HERE = os.path.dirname(os.path.abspath(__file__))

ENG_ID = 0x101      # EngStatus: engine state machine + target idle
CTRL_ID = 0x102     # StartCtrl: start command, load permit, generator load request
PWR_ID = 0x103      # PwrSupply: HV bus voltage

DURATION_S = 20.0

# Scenario timeline (t in seconds). Everything not listed stays at defaults.
T_START_CMD = 5.0       # StartCmd 0->1
T_CRANKING = 5.1        # EngState OFF->CRANKING (+0.1 s)
T_RUNNING = 6.5         # EngState CRANKING->RUNNING (1.4 s crank duration)
T_LOAD_PERMIT = 8.0     # LoadPermit 0->1 (1.5 s after RUNNING: policy gate)
T_LOAD_APPLY_OK = 8.3   # nominal: generator load 0.3 s after permit
T_LOAD_APPLY_FAULT = 6.6  # fault: load applied 0.1 s after RUNNING, before permit
T_START_CMD_OFF = 15.0  # StartCmd back to 0 (engine keeps running)


def build_dbc() -> Database:
    eng = Message(
        frame_id=ENG_ID, name="EngStatus", length=8, cycle_time=100,
        senders=["EMS"],
        signals=[
            Signal("EngState", start=0, length=2, byte_order="little_endian",
                   is_signed=False,
                   conversion=__import__("cantools").database.conversion.NamedSignalConversion(
                       scale=1, offset=0,
                       choices={0: "OFF", 1: "CRANKING", 2: "RUNNING", 3: "STOP"},
                       is_float=False)),
            Signal("TargetIdle", start=16, length=16, byte_order="little_endian",
                   is_signed=False, conversion=LinearConversion(scale=1, offset=0, is_float=False),
                   unit="rpm"),
        ],
    )
    ctrl = Message(
        frame_id=CTRL_ID, name="StartCtrl", length=8, cycle_time=200,
        senders=["PDCU"],
        signals=[
            Signal("StartCmd", start=0, length=1, byte_order="little_endian", is_signed=False),
            Signal("LoadPermit", start=1, length=1, byte_order="little_endian", is_signed=False),
            # Negative = generation load (mirrors the real vehicle convention).
            Signal("LoadTorqueReq", start=8, length=8, byte_order="little_endian",
                   is_signed=True, conversion=LinearConversion(scale=5, offset=0, is_float=False),
                   minimum=-100, maximum=100, unit="Nm"),
        ],
    )
    pwr = Message(
        frame_id=PWR_ID, name="PwrSupply", length=8, cycle_time=500,
        senders=["BMS"], is_extended_frame=True,
        signals=[
            Signal("HV_Voltage", start=7, length=16, byte_order="big_endian",
                   is_signed=False, conversion=LinearConversion(scale=0.1, offset=0, is_float=False),
                   minimum=0, maximum=500, unit="V"),
        ],
    )
    from cantools.database import Node
    return Database(messages=[eng, ctrl, pwr], nodes=[Node("EMS"), Node("PDCU"), Node("BMS")],
                    version="autocan-startup-scenario-1.0")


def build_frames(db: Database, fault: bool) -> list[can.Message]:
    frames: list[can.Message] = []

    def add(ts: float, fid: int, payload: bytes, extended: bool = False) -> None:
        frames.append(can.Message(timestamp=round(ts, 6), channel=1, arbitration_id=fid,
                                  is_extended_id=extended, data=payload, dlc=len(payload)))

    step = 0.05
    n = int(DURATION_S / step) + 1
    for i in range(n):
        t = round(i * step, 6)
        # EngStatus @100ms
        if i % 2 == 0:
            if t < T_CRANKING - 1e-9:
                state = 0
            elif t < T_RUNNING - 1e-9:
                state = 1
            else:
                state = 2
            add(t, ENG_ID, db.encode_message(ENG_ID, {"EngState": state, "TargetIdle": 1355}))
        # StartCtrl @200ms
        if i % 4 == 0:
            start_cmd = 1 if T_START_CMD - 1e-9 <= t < T_START_CMD_OFF - 1e-9 else 0
            permit = 1 if t >= T_LOAD_PERMIT - 1e-9 else 0
            t_apply = T_LOAD_APPLY_FAULT if fault else T_LOAD_APPLY_OK
            load = -40 if t >= t_apply - 1e-9 else 0
            add(t, CTRL_ID, db.encode_message(CTRL_ID, {
                "StartCmd": start_cmd, "LoadPermit": permit, "LoadTorqueReq": load}))
        # PwrSupply @500ms
        if i % 10 == 0:
            voltage_raw = 4250
            add(t, PWR_ID, bytes([(voltage_raw >> 8) & 0xFF, voltage_raw & 0xFF, 0, 0, 0, 0, 0, 0]),
                extended=True)

    frames.sort(key=lambda m: m.timestamp)
    return frames


def main() -> int:
    db = build_dbc()
    dbc_path = os.path.join(HERE, "startup.dbc")
    with open(dbc_path, "w", encoding="ascii") as f:
        f.write(db.as_dbc_string())
    print(f"wrote {dbc_path} ({len(db.messages)} messages)")

    for fault, stem in ((False, "startup_ok"), (True, "startup_fault")):
        frames = build_frames(db, fault=fault)
        for suffix, writer_cls in ((".asc", can.ASCWriter), (".blf", can.BLFWriter)):
            path = os.path.join(HERE, stem + suffix)
            with writer_cls(path) as writer:
                for msg in frames:
                    writer.on_message_received(msg)
        print(f"wrote {stem}: {len(frames)} frames (fault={fault})")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
