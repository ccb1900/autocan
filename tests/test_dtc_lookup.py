"""Tests for the bundled OBD-II knowledge files and lookup tool (0.4.0).

Data provenance: knowledge/reference/SOURCE.md (OBDex, CC0-1.0).

Run:  zcode-python -m unittest discover -s tests -p 'test_dtc_lookup.py' -v
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge", "reference"))

import dtc_lookup as dl  # noqa: E402


class TestDtcKnowledgeFiles(unittest.TestCase):
    def setUp(self):
        self.dtc = dl._dtc()
        self.pids = dl._pids()

    def test_dataset_size(self):
        self.assertGreater(len(self.dtc), 9000)
        self.assertGreater(len(self.pids), 100)

    def test_families_present(self):
        for prefix in ("P0", "P2", "B0", "C0", "U0", "U3", "P3"):
            self.assertTrue(any(c.startswith(prefix) for c in self.dtc), msg=prefix)

    def test_entry_shape(self):
        entry = self.dtc["P0001"]
        self.assertEqual(entry["c"], "p")
        self.assertIn("Control", entry["t"])
        self.assertIsInstance(entry["x"], list)


class TestLookup(unittest.TestCase):
    def test_exact_lookup_communication_code(self):
        entry = dl.lookup("U0100")
        self.assertEqual(entry["category"], "network")
        self.assertIn("Lost Communication", entry["title"])
        self.assertTrue(entry["common_causes"])

    def test_lookup_normalization(self):
        self.assertEqual(dl.lookup("p 0420")["code"], "P0420")
        self.assertEqual(dl.lookup("p0420")["code"], "P0420")

    def test_unknown_manufacturer_code_returns_none(self):
        # P1xxx family codes are manufacturer-specific and absent by design.
        self.assertNotIn("P1A00", dl._dtc())
        self.assertIsNone(dl.lookup("P1A00"))

    def test_family_listing(self):
        u0 = dl.family("U0")
        self.assertGreater(len(u0), 500)
        self.assertIn("U0100", u0)

    def test_search(self):
        hits = dl.search("Lost Communication With ECM")
        self.assertTrue(any(h["code"] == "U0100" for h in hits))

    def test_pid(self):
        rpm = dl.pid("0C")
        self.assertEqual(rpm["name"], "Engine RPM")
        self.assertEqual(rpm["unit"], "rpm")
        self.assertIn("256*A", rpm["formula"].replace(" ", "") or rpm["formula"])
        self.assertIsNone(dl.pid("FF"))


class TestCli(unittest.TestCase):
    def test_cli_exact_and_missing(self):
        self.assertEqual(dl.main(["U0100"]), 0)
        self.assertEqual(dl.main(["P1A00"]), 1)  # missing -> exit 1 + stderr hint

    def test_cli_search_and_family(self):
        self.assertEqual(dl.main(["--family", "U3"]), 0)
        self.assertEqual(dl.main(["--pid", "05"]), 0)


if __name__ == "__main__":
    unittest.main()
