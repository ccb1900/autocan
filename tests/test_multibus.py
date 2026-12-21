"""Multi-bus grouping and CAN-FD truncation detection tests.

These encode the pitfalls documented in skills/can-data-analysis/SKILL.md
§1/§3/§5 using fixtures/demo_multibus.blf + fixtures/demo_fd.dbc.

Run: zcode-python -m unittest discover -s tests -p 'test_multibus.py' -v
"""
from __future__ import annotations

import os
import unittest

import cantools

import helpers as h

BLF = os.path.join(h.FIXTURES, "demo_multibus.blf")
DBC = os.path.join(h.FIXTURES, "demo_fd.dbc")

FD_ID = 0x100   # 16 bytes in DBC, 8 bytes in the log (truncated)
HB_ID = 0x101   # gateway-replicated 10 ms heartbeat on channels 0 and 1


class TestChannelGrouping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = h.load_frames(BLF)
        cls.groups = h.group_by_channel_id(cls.frames)

    def test_replication_detected_per_channel(self):
        ch0 = self.groups[(0, HB_ID)]
        ch1 = self.groups[(1, HB_ID)]
        self.assertEqual(len(ch0), 200)
        self.assertEqual(len(ch0), len(ch1))
        # naive per-ID grouping hides the replication (200 + 200 = 400 frames
        # for a 10 ms message over 2 s, i.e. 2x the expected count):
        naive = len(h.group_by_id(self.frames)[HB_ID])
        self.assertEqual(naive, 400)

    def test_period_stats_only_valid_on_single_channel(self):
        ts = [m.timestamp for m in self.groups[(0, HB_ID)]]
        stats = h.period_stats(ts)
        self.assertAlmostEqual(stats["avg"], 0.01, places=4)
        self.assertLess(stats["max"], 0.02)


class TestTruncationDetection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = [m for m in h.load_frames(BLF) if m.arbitration_id == FD_ID]
        cls.db = cantools.database.load_file(DBC)
        cls.report = h.detect_truncation(cls.frames, cls.db)

    def test_truncation_report(self):
        self.assertIn(FD_ID, self.report)
        entry = self.report[FD_ID]
        self.assertEqual(entry["dbc_len"], 16)
        self.assertEqual(entry["min_data_len"], 8)
        self.assertEqual(entry["truncated"], entry["total"])
        self.assertEqual(entry["total"], 200)

    def test_allow_truncated_skips_out_of_range_signals(self):
        decoded = self.db.decode_message(
            FD_ID, self.frames[0].data, decode_choices=False, allow_truncated=True
        )
        self.assertIn("GW_Status", decoded)          # lives in bytes 0-7
        self.assertNotIn("GW_PayloadHi", decoded)    # bytes 8-9: unreadable

    def test_api_trap_documented(self):
        # db.decode_message is a Database method. cantools Message objects have
        # no decode_message attribute; calling it raises AttributeError, which
        # a bare `except Exception` turns into "all frames failed" — the trap
        # documented in SKILL.md §5.
        self.assertTrue(hasattr(self.db, "decode_message"))
        self.assertFalse(hasattr(self.frames[0], "decode_message"))
