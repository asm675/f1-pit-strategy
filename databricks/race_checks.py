"""Decide whether a loaded race is complete and consistent enough to analyse."""

from collections import defaultdict
from itertools import pairwise

from pit_model import DRY, align_stints

ENDPOINTS = ("meetings", "sessions", "drivers", "laps", "stints", "pit", "weather", "race_control")
MIN_LAPS_PRESENT = 0.9
MIN_STOPS_MATCHED = 0.9
# Drivers hold a slow pace at Monaco because passing is so hard, and the 2025 rules made everyone use
# three sets of tires, so its lap times and pit laps say little about tire wear.
EXCLUDED_CIRCUITS = ("Monte Carlo",)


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


def check_race(received, laps, stints, pit_stops, periods, circuit):
    """Answer two separate questions: is the data sound, and does the pit-lap model cover this race?"""
    missing = [endpoint for endpoint in ENDPOINTS if endpoint not in received]
    laps_present = share_of_laps_present(laps) if laps else 0.0
    stops_matched = share_of_stops_matched(stints, pit_stops, periods)
    # any use of intermediate or wet tires makes it a wet race
    conditions = None
    if stints:
        conditions = "DRY" if all(s["compound"] in DRY for s in stints) else "WET"

    problem = None
    if missing:
        problem = f"no data for {', '.join(missing)}"
    elif laps_present < MIN_LAPS_PRESENT:
        problem = "laps are missing"
    elif stops_matched < MIN_STOPS_MATCHED:
        problem = "stints and pit stops disagree"
    exclusion = problem
    if not exclusion and conditions == "WET":
        exclusion = "wet race"
    elif not exclusion and circuit in EXCLUDED_CIRCUITS:
        exclusion = "pace not set by tires"
    return {
        "data_quality_status": "FAIL" if problem else "PASS",
        "race_conditions": conditions,
        "analytics_eligible": exclusion is None,
        "exclusion_reason": exclusion,
        "laps_present": laps_present,
        "stops_matched": stops_matched,
    }
