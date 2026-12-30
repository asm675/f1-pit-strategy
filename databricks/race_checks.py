"""Decide whether a loaded race is complete and consistent enough to analyse."""

from collections import defaultdict
from itertools import pairwise

from pit_model import DRY, align_stints

ENDPOINTS = ("meetings", "sessions", "drivers", "laps", "stints", "pit", "weather", "race_control")
MIN_LAPS_PRESENT = 0.9
MIN_STOPS_MATCHED = 0.9


def share_of_laps_present(laps):
    last_laps = defaultdict(int)
    for lap in laps:
        last_laps[lap["driver_number"]] = max(last_laps[lap["driver_number"]], lap["lap_number"])
    return len(laps) / sum(last_laps.values())


def share_of_stops_matched(stints, pit_stops, periods):
    """Share of tire changes that have a recorded pit stop. Red flags allow changes without one."""
    red = [p for p in periods if p["status"] == "RED"]
    matched = [
        first["stop_recorded"]
        for first, second in pairwise(align_stints(stints, pit_stops))
        if first["driver_number"] == second["driver_number"]
        and not any(p["lap_start"] <= first["lap_end"] <= p["lap_end"] for p in red)
    ]
    return sum(matched) / len(matched) if matched else 1.0


def check_race(received, laps, stints, pit_stops, periods):
    """Return the race's status and why it stopped there.

    ingested: files arrived, but the data is incomplete or contradicts itself
    validated: the data is sound, but the pit-lap model doesn't cover this kind of race
    eligible: can be used in the analysis
    """
    result = {"status": "ingested", "reason": None, "laps_present": None, "stops_matched": None}
    missing = [endpoint for endpoint in ENDPOINTS if endpoint not in received]
    if missing:
        return {**result, "reason": f"no data for {', '.join(missing)}"}
    result["laps_present"] = share_of_laps_present(laps)
    result["stops_matched"] = share_of_stops_matched(stints, pit_stops, periods)
    if result["laps_present"] < MIN_LAPS_PRESENT:
        return {**result, "reason": "laps are missing"}
    if result["stops_matched"] < MIN_STOPS_MATCHED:
        return {**result, "reason": "stints and pit stops disagree"}
    if any(s["compound"] not in DRY for s in stints):
        return {**result, "status": "validated", "reason": "wet race"}
    return {**result, "status": "eligible"}
