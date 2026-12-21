"""Case-based regression tests (AutoCAN 0.5.0).

Each tests/cases/*.yaml is a reproducible regression case: data + facts +
expected analysis outcome + forbidden conclusions. Synthetic cases run in
CI/local always; real-data cases resolve ${AUTOCAN_REAL_DATA} and skip when
the data is not mounted locally (real recordings never enter the repo).

Run:  zcode-python -m unittest discover -s tests -p 'test_cases.py' -v
"""
from __future__ import annotations

import glob
import os
import re
import unittest

import yaml

import helpers as h

CASES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cases")


def _resolve(path: str) -> str:
    """Expand ${VAR} references; bare relative paths resolve against tests/."""
    expanded = re.sub(
        r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), path
    )
    if "${" in expanded or os.path.isabs(expanded):
        return expanded  # unresolved env var (will be skipped) or absolute
    return os.path.join(os.path.dirname(CASES_DIR), expanded)


def load_cases() -> list[dict]:
    cases = []
    for path in sorted(glob.glob(os.path.join(CASES_DIR, "*.yaml"))):
        with open(path, encoding="utf-8") as f:
            case = yaml.safe_load(f)
        case["_path"] = path
        cases.append(case)
    return cases


def extract_events(
    frames: list, case: dict
) -> list[dict]:
    """Decode the case's signals on its business channel and build the named
    event sequence per its name_map."""
    if case.get("dbc_encoding"):
        import cantools
        db = cantools.database.load_file(_resolve(case["dbc"]),
                                         encoding=case["dbc_encoding"])
    else:
        db = h.load_dbc(_resolve(case["dbc"]))
    channel = case.get("channel")
    # decode only the referenced signals, tracking value changes per (fid, signal)
    wanted = {(s["frame_id"], s["signal"]) for s in case["signals"]}
    series: dict[tuple[int, str], list[tuple[float, object]]] = {}
    for msg in frames:
        if channel is not None and msg.channel != channel:
            continue
        fid = msg.arbitration_id
        if not any(k[0] == fid for k in wanted):
            continue
        try:
            d = db.decode_message(fid, msg.data, decode_choices=False)
        except Exception:
            try:
                d = db.decode_message(fid, msg.data, decode_choices=False, allow_truncated=True)
            except Exception:
                continue
        for key in wanted:
            if key[0] == fid and key[1] in d:
                series.setdefault(key, []).append((msg.timestamp, d[key[1]]))

    name_map = {}
    for nm in case["name_map"]:
        key = (nm["frame_id"], nm["signal"])
        old, new = nm["old"], nm["new"]
        if isinstance(old, (int, float)) and isinstance(new, (int, float)):
            old, new = type(old)(old), type(new)(new)
        name_map[(key, old, new)] = nm["event"]

    changes = []
    for (fid, sig), samples in series.items():
        samples.sort(key=lambda x: x[0])
        for (t1, v1), (t2, v2) in zip(samples, samples[1:]):
            if v2 != v1:
                changes.append((t2, (fid, sig), v1, v2))

    events = []
    for t, key, old, new in changes:
        name = name_map.get((key, old, new))
        if name is not None:
            events.append({"t": t, "name": name,
                           "detail": f"0x{key[0]:X}.{key[1]} {old}->{new}"})
    events.sort(key=lambda e: e["t"])
    return events


class CaseTests(unittest.TestCase):
    def test_case_registry_nonempty(self):
        self.assertGreaterEqual(len(load_cases()), 3)

    def test_cases_run(self):
        for case in load_cases():
            with self.subTest(case=case["name"]):
                paths = [_resolve(p) for p in case["data"]]
                missing = [p for p in paths if not os.path.exists(p)]
                if missing:
                    self.skipTest(
                        f"real data not mounted locally: {missing}; "
                        f"set AUTOCAN_REAL_DATA to run this case"
                    )
                frames = []
                for p in paths:
                    frames.extend(h.load_frames(p))
                events = extract_events(frames, case)
                names = [e["name"] for e in events]

                expect = case.get("expect", {})
                for required in expect.get("events_present", []):
                    self.assertIn(required, names, msg=f"{case['name']}: missing event")

                if case.get("expected"):
                    dev = h.first_deviation(events, case["expected"])
                    want = expect.get("first_deviation")
                    if want is None:
                        self.assertIsNone(
                            dev, msg=f"{case['name']}: unexpected deviation {dev}")
                    else:
                        self.assertIsNotNone(
                            dev, msg=f"{case['name']}: expected a deviation")
                        self.assertEqual(dev["type"], want["type"])
                        self.assertEqual(dev["step"], want["step"])
                        self.assertEqual(dev["expected"]["name"], want["expected_name"])
                        self.assertEqual(dev["event"]["name"], want["event_name"])

                # Forbidden conclusions are a review contract: surfaced here so
                # every run re-states the boundary of what this case may claim.
                print(f"[case {case['name']}] forbid: {len(case.get('forbid', []))} boundary items "
                      f"(apply when writing reports from this case)")


if __name__ == "__main__":
    unittest.main()
