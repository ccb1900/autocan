"""Log reading tests: ASC + BLF parse results must be checked for content,
not just for absence of exceptions (docs/SPEC.md §7B).

Run:  zcode-python -m unittest discover -s tests -p 'test_can_reading.py' -v
"""
from __future__ import annotations

import unittest

import helpers as h


class TestAscReading(unittest.TestCase):
    def setUp(self):
        self.frames = h.load_frames(h.ASC_PATH)

    def test_frame_count(self):
        self.assertEqual(len(self.frames), 369)

    def test_id_distribution(self):
        groups = h.group_by_id(self.frames)
        self.assertEqual(len(groups[h.ENGINE_ID]), 195)
        self.assertEqual(len(groups[h.MUX_ID]), 101)
        self.assertEqual(len(groups[h.VEHICLE_ID]), 21)
        self.assertEqual(len(groups[h.BATTERY_ID]), 41)
        self.assertEqual(len(groups[h.UNKNOWN_ID]), 11)

    def test_time_span(self):
        t = [m.timestamp for m in self.frames]
        self.assertAlmostEqual(max(t) - min(t), 20.0, places=2)
        self.assertLessEqual(min(t), 0.0 + 1e-9)

    def test_standard_and_extended_flags(self):
        groups = h.group_by_id(self.frames)
        self.assertFalse(groups[h.ENGINE_ID][0].is_extended_id)
        self.assertTrue(groups[h.BATTERY_ID][0].is_extended_id)

    def test_unknown_id_payload(self):
        groups = h.group_by_id(self.frames)
        self.assertEqual(groups[h.UNKNOWN_ID][0].data, b"\x01\x02\x03\x04")


class TestBlfReading(unittest.TestCase):
    def setUp(self):
        self.frames = h.load_frames(h.BLF_PATH)

    def test_frame_count_matches_asc(self):
        asc = h.load_frames(h.ASC_PATH)
        self.assertEqual(len(self.frames), len(asc))

    def test_id_distribution_matches_asc(self):
        asc_groups = h.group_by_id(h.load_frames(h.ASC_PATH))
        blf_groups = h.group_by_id(self.frames)
        for fid, msgs in asc_groups.items():
            self.assertEqual(
                [(m.arbitration_id, bytes(m.data)) for m in msgs],
                [(m.arbitration_id, bytes(m.data)) for m in blf_groups[fid]],
                msg=f"ASC/BLF mismatch for {hex(fid)}",
            )

    def test_relative_intervals_match_asc(self):
        """BLF timestamps are absolute; relative intervals must match the ASC."""
        def intervals(frames):
            groups = h.group_by_id(frames)
            out = {}
            for fid, msgs in groups.items():
                ts = [m.timestamp for m in msgs]
                out[fid] = [round(b - a, 3) for a, b in zip(ts, ts[1:])]
            return out

        self.assertEqual(intervals(self.frames), intervals(h.load_frames(h.ASC_PATH)))

    def test_extended_frame_flag(self):
        groups = h.group_by_id(self.frames)
        self.assertTrue(groups[h.BATTERY_ID][0].is_extended_id)


class TestGapVisibleInLog(unittest.TestCase):
    """The injected EngineData blackout (t≈14.9-15.6s) must be visible in both logs."""

    def test_engine_gap_in_both_formats(self):
        for path in (h.ASC_PATH, h.BLF_PATH):
            groups = h.group_by_id(h.load_frames(path))
            gaps = h.find_gap_anomalies([m.timestamp for m in groups[h.ENGINE_ID]])
            self.assertEqual(len(gaps), 1, msg=f"{path}: expected exactly 1 gap anomaly")
            t_prev, t_curr, gap, ratio = gaps[0]
            self.assertAlmostEqual(gap, 0.7, places=2)
            self.assertAlmostEqual(ratio, 7.0, places=1)


if __name__ == "__main__":
    unittest.main()
