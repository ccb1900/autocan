#!/usr/bin/env python
"""Generate multi-bus + CAN-FD-truncation fixtures.

Creates tests/fixtures/demo_multibus.blf and tests/fixtures/demo_fd.dbc,
covering the pitfalls documented in skills/can-data-analysis/SKILL.md §1/§3/§5:

  * the same 10 ms heartbeat (0x101) is gateway-replicated on channels 0 and 1
    (per-channel count 200 each; naive per-ID grouping sees 400 frames);
  * 0x100 is defined in the DBC as a 16-byte message, but the recording
    (classic CAN) only carries its first 8 bytes on channel 0 — i.e. every
    frame of 0x100 is truncated and GW_PayloadHi (bytes 8-9) is unreadable.

Run: zcode-python tests/fixtures/gen_fixtures_multibus.py
"""
from __future__ import annotations

import os

import can

HERE = os.path.dirname(os.path.abspath(__file__))

DBC_TEXT = '''VERSION ""

BS_:

BU_: GW EMS

BO_ 256 GW_FD16: 16 GW
 SG_ GW_Status : 7|8@1+ (1,0) [0|255] ""  EMS
 SG_ GW_PayloadHi : 64|16@1+ (0.1,0) [0|6553.5] ""  EMS

BO_ 257 GW_HB: 8 GW
 SG_ GW_Counter : 7|8@1+ (1,0) [0|255] ""  EMS

CM_ BO_ 256 "16-byte message; classic-CAN recordings only carry bytes 0-7";
CM_ SG_ 256 GW_PayloadHi "unreadable in truncated logs";
'''

FD_ID = 0x100     # 16 bytes in DBC, written truncated to 8 bytes
HB_ID = 0x101     # gateway-replicated 10 ms heartbeat
DURATION_S = 2.0
STEP_S = 0.01


def main() -> None:
    with open(os.path.join(HERE, "demo_fd.dbc"), "w", encoding="utf-8") as f:
        f.write(DBC_TEXT)

    path = os.path.join(HERE, "demo_multibus.blf")
    if os.path.exists(path):
        os.remove(path)
    n = int(DURATION_S / STEP_S)
    with can.BLFWriter(path) as writer:
        t = 0.0
        for i in range(n):
            counter = (i + 1) & 0xFF
            for ch in (0, 1):  # gateway replication of the heartbeat
                writer.on_message_received(can.Message(
                    timestamp=t, channel=ch, arbitration_id=HB_ID,
                    data=bytes([counter]), is_extended_id=False))
            # FD-defined message truncated to its first 8 bytes
            writer.on_message_received(can.Message(
                timestamp=t, channel=0, arbitration_id=FD_ID,
                data=bytes([0x55, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77]),
                is_extended_id=False))
            t += STEP_S
    print(f"written {path}: {n} frames 0x100 (ch0) + {n} frames 0x101 per channel")


if __name__ == "__main__":
    main()
