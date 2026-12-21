"""Shared analysis helpers used by the AutoCAN test suite.

These functions follow the workflow documented in
skills/can-data-analysis/SKILL.md and double as runnable reference code.
"""
from __future__ import annotations

import os
import statistics
from collections import Counter, defaultdict

import can
import cantools

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

DBC_PATH = os.path.join(FIXTURES, "demo.dbc")
ASC_PATH = os.path.join(FIXTURES, "demo.asc")
BLF_PATH = os.path.join(FIXTURES, "demo.blf")

ENGINE_ID = 0x123
VEHICLE_ID = 0x456
BATTERY_ID = 0x18FF10A5
MUX_ID = 0x321
UNKNOWN_ID = 0x7FF


def load_dbc(path: str = DBC_PATH) -> cantools.database.Database:
    return cantools.database.load_file(path)


def load_frames(path: str) -> list[can.Message]:
    """Read an ASC, BLF or MDF4/MF4 log into a list of can.Message.

    MDF4 support requires asammdf and expects Vector-style CAN bus logging
    (channel group acq_name CAN<n> with CAN<n>.CAN_DataFrame.* members).
    """
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".asc":
        reader = can.ASCReader(path)
    elif suffix == ".blf":
        reader = can.BLFReader(path)
    elif suffix in (".mf4", ".mdf4", ".dat"):
        return _load_mdf4_frames(path)
    else:
        raise ValueError(f"unsupported log format: {suffix}")
    return list(reader)


def _load_mdf4_frames(path: str) -> list[can.Message]:
    """Convert a CAN bus logging MF4 (Vector convention) into can.Message objects.

    Real MF4 fixtures are not shipped (the repo has no CANoe to write them);
    verify this path with a user-provided MF4 before relying on it.
    """
    import re

    import numpy as np
    from asammdf import MDF

    can_bus_re = re.compile(r"(?i:CAN)(\d+)")
    mdf = MDF(path)
    frames: list[can.Message] = []
    for group in mdf.groups:
        acq_name = group.channel_group.acq_name or ""
        bus_match = can_bus_re.fullmatch(acq_name)
        if not bus_match:
            continue  # not a CAN bus logging channel group
        prefix = f"{acq_name}.CAN_DataFrame"
        member_names = {cn.name for cn in group.channels}

        selected = mdf.select([f"{prefix}.ID", f"{prefix}.DataBytes"])
        ids = selected[0].samples
        raw_data = selected[1].samples
        if f"{prefix}.IDEXT" in member_names:
            ext = mdf.select([f"{prefix}.IDEXT"])[0].samples
        else:
            ext = np.zeros(len(ids), dtype=np.uint8)
        master = group.master_channel_name
        ts = mdf.get(master, raw=True).timestamps if master else np.arange(len(ids), dtype=float)
        bus_nr = int(bus_match.group(1)) or 1
        for i in range(len(ids)):
            payload = raw_data[i]
            payload = bytes(payload.tolist()) if isinstance(payload, np.ndarray) else bytes(payload)
            frames.append(can.Message(
                timestamp=float(ts[i]),
                channel=bus_nr,
                arbitration_id=int(ids[i]),
                is_extended_id=bool(ext[i]),
                data=payload,
                dlc=len(payload),
            ))
    frames.sort(key=lambda m: m.timestamp)
    return frames


def group_by_id(frames: list[can.Message]) -> dict[int, list[can.Message]]:
    groups: dict[int, list[can.Message]] = defaultdict(list)
    for msg in frames:
        groups[msg.arbitration_id].append(msg)
    for msgs in groups.values():
        msgs.sort(key=lambda m: m.timestamp)
    return dict(groups)


def group_by_channel_id(
    frames: list[can.Message],
) -> dict[tuple[int, int], list[can.Message]]:
    """Group frames by (channel, arbitration_id) — required for multi-bus logs.

    Gateway-replicated messages show up with near-identical counts on several
    channels; period/aliveness/timeline analysis must pick one business
    channel. See skills/can-data-analysis/SKILL.md §1/§3.
    """
    groups: dict[tuple[int, int], list[can.Message]] = defaultdict(list)
    for msg in frames:
        groups[(msg.channel, msg.arbitration_id)].append(msg)
    for msgs in groups.values():
        msgs.sort(key=lambda m: m.timestamp)
    return dict(groups)


def detect_truncation(
    frames: list[can.Message], db: cantools.database.Database
) -> dict[int, dict]:
    """Flag IDs whose log payloads are shorter than the DBC message length.

    Returns frame_id -> {"dbc_len", "min_data_len", "truncated", "total"},
    keeping only IDs with at least one truncated frame. Classic-CAN recordings
    of a CAN FD matrix truncate every long message to 8 bytes; signals beyond
    byte 8 are unreadable in such logs. See skills/can-data-analysis/SKILL.md §5.
    """
    lengths = {m.frame_id: m.length for m in db.messages}
    out: dict[int, dict] = {}
    for msg in frames:
        dbc_len = lengths.get(msg.arbitration_id)
        if dbc_len is None:
            continue
        entry = out.setdefault(
            msg.arbitration_id,
            {"dbc_len": dbc_len, "min_data_len": len(msg.data), "truncated": 0, "total": 0},
        )
        entry["total"] += 1
        entry["min_data_len"] = min(entry["min_data_len"], len(msg.data))
        if len(msg.data) < dbc_len:
            entry["truncated"] += 1
    return {fid: e for fid, e in out.items() if e["truncated"]}


def decode_all(
    frames: list[can.Message], db: cantools.database.Database
) -> tuple[dict[int, list[tuple[float, dict]]], Counter, Counter]:
    """Decode every frame against the DBC.

    Returns (decoded, unknown_ids, decode_failures) where decoded maps
    frame_id -> [(timestamp, decoded_signal_dict), ...].
    """
    known = {m.frame_id for m in db.messages}
    decoded: dict[int, list[tuple[float, dict]]] = defaultdict(list)
    unknown: Counter = Counter()
    failed: Counter = Counter()
    for msg in frames:
        fid = msg.arbitration_id
        if fid not in known:
            unknown[fid] += 1
            continue
        try:
            decoded[fid].append(
                (msg.timestamp, db.decode_message(fid, msg.data, decode_choices=False))
            )
        except Exception:
            failed[fid] += 1
    for samples in decoded.values():
        samples.sort(key=lambda item: item[0])
    return dict(decoded), unknown, failed


def period_stats(timestamps: list[float]) -> dict:
    """Interval statistics for one sorted timestamp list."""
    gaps = [b - a for a, b in zip(timestamps, timestamps[1:])]
    if not gaps:
        return {"n": len(timestamps), "min": None, "avg": None, "p95": None, "max": None}
    ordered = sorted(gaps)
    return {
        "n": len(timestamps),
        "min": min(gaps),
        "avg": statistics.mean(gaps),
        "p95": ordered[max(0, int(len(ordered) * 0.95) - 1)],
        "max": max(gaps),
    }


def find_gap_anomalies(
    timestamps: list[float], factor: float = 1.5, baseline: float | None = None
) -> list[tuple[float, float, float, float]]:
    """Return (t_prev, t_curr, gap, ratio_to_baseline) for abnormal gaps.

    baseline defaults to the median gap (robust against the anomalies we hunt).
    """
    gaps = [b - a for a, b in zip(timestamps, timestamps[1:])]
    if not gaps:
        return []
    if baseline is None:
        baseline = statistics.median(gaps)
    return [
        (t_prev, t_curr, gap, gap / baseline)
        for t_prev, t_curr, gap in zip(timestamps, timestamps[1:], gaps)
        if gap > baseline * factor
    ]


def signal_values(
    decoded: list[tuple[float, dict]], signal: str
) -> list[tuple[float, float]]:
    """Extract (timestamp, physical_value) for one signal; muxed frames skip it silently."""
    out = []
    for ts, values in decoded:
        if signal in values:
            out.append((ts, values[signal]))
    return out


# ── System-behavior primitives (0.5.0): turn message streams into named event
# sequences and check them against an expected-sequence template. The naming of
# events (which signal change means what) is vehicle semantics and lives in
# knowledge/ templates; only the mechanical parts are code. ──


def state_transitions(
    samples: list[tuple[float, object]], min_hold_s: float = 0.0
) -> list[dict]:
    """Extract state transitions from a (timestamp, state) series.

    Returns [{"t", "from", "to", "hold_prev"}] sorted by time. With
    min_hold_s > 0, a change that reverts within min_hold_s is treated as a
    glitch: both it and its revert are dropped from the output.
    """
    if not samples:
        return []
    ordered = sorted(samples, key=lambda x: x[0])
    raw: list[dict] = []
    for (t1, s1), (t2, s2) in zip(ordered, ordered[1:]):
        if s2 != s1:
            raw.append({"t": t2, "from": s1, "to": s2, "hold_prev": t2 - t1})
    if min_hold_s <= 0:
        return raw
    # Drop transitions whose new state reverts within min_hold_s (glitches).
    kept: list[dict] = []
    i = 0
    while i < len(raw):
        cur = raw[i]
        nxt = raw[i + 1] if i + 1 < len(raw) else None
        if nxt is not None and nxt["to"] == cur["from"] and nxt["t"] - cur["t"] < min_hold_s:
            i += 2  # glitch pair: change + revert are both ignored
            continue
        kept.append(cur)
        i += 1
    return kept


def signal_events(
    changes: list[tuple[float, object, object]],
    name_map: dict,
) -> list[dict]:
    """Name signal changes into events via name_map {(old, new): "event_name"}.

    `changes` items are (timestamp, old_value, new_value). Unmatched changes
    are ignored (the template defines which transitions matter). Returns
    [{"t", "name", "detail"}] sorted by time.
    """
    out = []
    for t, old, new in changes:
        name = name_map.get((old, new))
        if name is None:
            continue
        out.append({"t": t, "name": name, "detail": f"{old}->{new}"})
    out.sort(key=lambda e: e["t"])
    return out


def transition_durations(events: list[dict]) -> dict[tuple[str, str], list[float]]:
    """Durations between consecutive events, keyed (name_prev, name_next).

    Basis for stage-duration baselines (e.g. cranking duration distribution).
    """
    out: dict[tuple[str, str], list[float]] = defaultdict(list)
    for a, b in zip(events, events[1:]):
        out[(a["name"], b["name"])].append(b["t"] - a["t"])
    return dict(out)


def first_deviation(
    events: list[dict],
    expected: list[dict],
) -> dict | None:
    """Find the first deviation of a named-event sequence from its template.

    expected items: {"name", "min_after_prev_s"?, "max_after_prev_s"?} —
    delays relative to the previous matched event (first item: relative to
    the first event in `events`, or unconstrained if no bounds given).

    Deviation types: "premature" (event observed before its template slot),
    "unexpected" (event not in the template), "overdue" (max delay violated),
    "early" (min delay violated), "missing" (template slot never matched).
    Returns None when the sequence matches the template.
    """
    if not expected:
        return None
    allowed = {item["name"] for item in expected}
    prev_t = events[0]["t"] if events else None
    j = 0  # next expected template slot
    for ev in events:
        if j < len(expected) and ev["name"] == expected[j]["name"]:
            item = expected[j]
            delay = ev["t"] - prev_t if prev_t is not None else 0.0
            if item.get("min_after_prev_s") is not None and delay < item["min_after_prev_s"]:
                return {"type": "early", "step": j, "expected": item,
                        "event": ev, "measured_delay": delay}
            if item.get("max_after_prev_s") is not None and delay > item["max_after_prev_s"]:
                return {"type": "overdue", "step": j, "expected": item,
                        "event": ev, "measured_delay": delay}
            prev_t = ev["t"]
            j += 1
        elif ev["name"] not in allowed:
            return {"type": "unexpected", "step": j, "expected": expected[j] if j < len(expected) else None,
                    "event": ev}
        elif j < len(expected):
            return {"type": "premature", "step": j, "expected": expected[j],
                    "event": ev}
        else:
            return {"type": "unexpected", "step": j, "expected": None, "event": ev}
    if j < len(expected):
        return {"type": "missing", "step": j, "expected": expected[j], "event": None}
    return None
