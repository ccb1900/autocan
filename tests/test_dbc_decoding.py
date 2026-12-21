"""DBC loading and signal decoding tests. Covers Intel/Motorola byte order,
signed/unsigned signals, multiplexing, choices, truncated frames, and the
injected anomalies (docs/SPEC.md §7B).

Run:  zcode-python -m unittest discover -s tests -p 'test_dbc_decoding.py' -v
"""
from __future__ import annotations

import unittest

import helpers as h


class TestDbcLoad(unittest.TestCase):
    def setUp(self):
        self.db = h.load_dbc()

    def test_message_inventory(self):
        self.assertEqual(len(self.db.messages), 4)
        names = {m.name for m in self.db.messages}
        self.assertEqual(names, {"EngineData", "VehicleStatus", "BatteryStatus", "MuxStatus"})

    def test_metadata(self):
        m = self.db.get_message_by_frame_id(h.ENGINE_ID)
        self.assertEqual(m.senders[0], "EMS")
        self.assertEqual(m.cycle_time, 100)  # ms, from DBC
        b = self.db.get_message_by_frame_id(h.BATTERY_ID)
        self.assertTrue(b.is_extended_frame)

    def test_sender_lookup_by_ecu(self):
        """Reverse lookup: which messages does an ECU send (fault-diagnosis §3)."""
        bms = [m.name for m in self.db.messages if m.senders and m.senders[0] == "BMS"]
        self.assertEqual(bms, ["BatteryStatus"])


class TestDecoding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = h.load_dbc()
        cls.frames = h.load_frames(h.ASC_PATH)
        cls.decoded, cls.unknown, cls.failed = h.decode_all(cls.frames, cls.db)

    def test_decode_success_and_unknown_ids(self):
        """Unknown ID is information, not an error: 0x7FF must be counted."""
        self.assertEqual(len(self.failed), 0)
        self.assertEqual(self.unknown[h.UNKNOWN_ID], 11)
        self.assertEqual(set(self.decoded),
                         {h.ENGINE_ID, h.VEHICLE_ID, h.BATTERY_ID, h.MUX_ID})

    def test_intel_unsigned_signals(self):
        """EngineData: little-endian, scale/offset conversion (t=1.0 frame)."""
        values = dict(h.signal_values(self.decoded[h.ENGINE_ID], "EngineSpeed"))
        self.assertIn(1.0, values)
        self.assertAlmostEqual(values[1.0], 3000.5, places=2)  # raw 12002 * 0.25
        temps = dict(h.signal_values(self.decoded[h.ENGINE_ID], "CoolantTemp"))
        self.assertEqual(temps[1.0], 60)  # raw 100, offset -40
        throttle = dict(h.signal_values(self.decoded[h.ENGINE_ID], "ThrottlePos"))
        self.assertAlmostEqual(throttle[1.0], 20.0, places=6)

    def test_motorola_signed_signals(self):
        """BatteryStatus: big-endian unsigned voltage + big-endian signed current."""
        volts = dict(h.signal_values(self.decoded[h.BATTERY_ID], "BatteryVoltage"))
        self.assertAlmostEqual(volts[1.0], 400.0, places=6)
        amps = dict(h.signal_values(self.decoded[h.BATTERY_ID], "BatteryCurrent"))
        self.assertAlmostEqual(amps[1.0], -24.5, places=6)  # negative = discharge
        self.assertLess(min(amps.values()), -20)

    def test_extended_frame_decodes(self):
        self.assertEqual(len(self.decoded[h.BATTERY_ID]), 41)

    def test_voltage_out_of_range_spike(self):
        """Injected: 600 V at t=10s vs DBC maximum 500 V."""
        sig = self.db.get_message_by_frame_id(h.BATTERY_ID).signals[0]
        volts = h.signal_values(self.decoded[h.BATTERY_ID], "BatteryVoltage")
        violations = [(t, v) for t, v in volts if v > sig.maximum]
        self.assertEqual(len(violations), 1)
        t, v = violations[0]
        self.assertAlmostEqual(v, 600.0, places=6)
        self.assertAlmostEqual(t, 10.0, places=3)

    def test_vehicle_speed_spike(self):
        """Injected: 60 -> 180 -> 60 km/h around t=8..9s."""
        speeds = h.signal_values(self.decoded[h.VEHICLE_ID], "VehicleSpeed")
        spikes = [(t, v) for t, v in speeds if v > 100]
        self.assertEqual([t for t, _ in spikes], [8.0, 9.0])
        self.assertEqual([v for _, v in spikes], [180.0, 180.0])

    def test_choices(self):
        """decode_choices=False returns ints; True returns DBC labels."""
        self.db.decode_message(h.VEHICLE_ID, b"\x58\x02\x01\x00\x00\x00\x00\x00")
        frame = next(m for m in self.frames if m.arbitration_id == h.VEHICLE_ID)
        raw = self.db.decode_message(h.VEHICLE_ID, frame.data, decode_choices=False)
        self.assertEqual(raw["GearPosition"], 1)
        text = self.db.decode_message(h.VEHICLE_ID, frame.data, decode_choices=True)
        self.assertEqual(text["GearPosition"], "D")


class TestMuxDecoding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = h.load_dbc()
        frames = h.load_frames(h.ASC_PATH)
        cls.decoded, _, _ = h.decode_all(frames, cls.db)

    def test_mux_groups_are_exclusive(self):
        """mux0 frames carry SysVoltage only; mux1 frames carry SysCurrent only."""
        mux = self.decoded[h.MUX_ID]
        mux0 = [v for _, v in mux if v["MuxSel"] == 0]
        mux1 = [v for _, v in mux if v["MuxSel"] == 1]
        self.assertEqual(len(mux0) + len(mux1), len(mux))
        self.assertTrue(all("SysVoltage" in v and "SysCurrent" not in v for v in mux0))
        self.assertTrue(all("SysCurrent" in v and "SysVoltage" not in v for v in mux1))

    def test_mux_signal_values(self):
        mux0 = next(v for _, v in self.decoded[h.MUX_ID] if v["MuxSel"] == 0)
        mux1 = next(v for _, v in self.decoded[h.MUX_ID] if v["MuxSel"] == 1)
        self.assertAlmostEqual(mux0["SysVoltage"], 24.0, places=6)
        self.assertAlmostEqual(mux1["SysCurrent"], -10.0, places=6)


class TestPeriodAndGapAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = h.load_frames(h.ASC_PATH)
        cls.groups = h.group_by_id(cls.frames)

    def test_period_stats_baseline(self):
        stats = h.period_stats([m.timestamp for m in self.groups[h.ENGINE_ID]])
        self.assertEqual(stats["n"], 195)
        self.assertAlmostEqual(stats["p95"], 0.1, places=2)
        self.assertAlmostEqual(stats["avg"], 20.0 / 194, places=3)

    def test_gap_anomaly_detection(self):
        """Period anomaly: baseline 0.1s, single 0.7s gap near t=14.9s (frames 15.0-15.5 lost)."""
        ts = [m.timestamp for m in self.groups[h.ENGINE_ID]]
        anomalies = h.find_gap_anomalies(ts, baseline=0.1)
        self.assertEqual(len(anomalies), 1)
        t_prev, t_curr, gap, ratio = anomalies[0]
        self.assertAlmostEqual(gap, 0.7, places=2)
        self.assertAlmostEqual(ratio, 7.0, places=1)
        # Evidence: exact timestamps for the report
        self.assertAlmostEqual(t_prev, 14.9, places=2)
        self.assertAlmostEqual(t_curr, 15.6, places=2)

    def test_missing_frame_count(self):
        """0.7s gap at 0.1s cycle = 6 frames lost (15.0-15.5 blackout)."""
        ts = [m.timestamp for m in self.groups[h.ENGINE_ID]]
        anomalies = h.find_gap_anomalies(ts, baseline=0.1)
        _, _, gap, _ = anomalies[0]
        lost = round(gap / 0.1) - 1
        self.assertEqual(lost, 6)
        self.assertEqual(len(ts), 195)  # 201 expected slots (t=0..20) - 6 lost


class TestTruncatedFrames(unittest.TestCase):
    def test_truncated_frame_raises_then_allows(self):
        db = h.load_dbc()
        frames = h.load_frames(h.ASC_PATH)
        data = next(m for m in frames if m.arbitration_id == h.ENGINE_ID).data[:4]
        with self.assertRaises(Exception):
            db.decode_message(h.ENGINE_ID, data)
        partial = db.decode_message(h.ENGINE_ID, data, allow_truncated=True)
        self.assertIn("EngineSpeed", partial)


if __name__ == "__main__":
    unittest.main()
