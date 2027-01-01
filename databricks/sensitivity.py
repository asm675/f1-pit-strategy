"""Recompute each stop's best lap under other reasonable choices, to see how far the answers move."""

from bisect import bisect_left
from collections import defaultdict
from itertools import pairwise
from statistics import median

from pit_model import align_stints, clean_laps, fit_laps, oldest_tires, pit_lap_costs

SLOW_LAP = 1.03  # a lap this many times the driver's median is treated as slow
TRAFFIC_SECONDS = 1.5


def without_slow_laps(clean, laps):
    times = defaultdict(list)
    for lap in clean:
        times[lap["driver_number"]].append(lap["seconds"])
    limits = {driver: SLOW_LAP * median(seconds) for driver, seconds in times.items()}
    return [lap for lap in clean if lap["seconds"] <= limits[lap["driver_number"]]]


def without_traffic(clean, laps):
    """Leave out laps that started close behind another car, including one being lapped."""
    starts = sorted(lap["date_start"] for lap in laps if lap["date_start"])
    clear = set()
    for lap in laps:
        if lap["date_start"]:
            position = bisect_left(starts, lap["date_start"])
            if position == 0 or (lap["date_start"] - starts[position - 1]).total_seconds() > TRAFFIC_SECONDS:
                clear.add((lap["driver_number"], lap["lap_number"]))
    return [lap for lap in clean if (lap["driver_number"], lap["lap_number"]) in clear]


def every_lap(clean, laps):
    return clean


# name: (which clean laps to use, options for fit_laps)
VERSIONS = {
    "model": (every_lap, {}),
    "without slow laps": (without_slow_laps, {}),
    "without traffic": (without_traffic, {}),
    "curved wear": (every_lap, {"wear_terms": 2}),
    "curved speedup": (every_lap, {"speedup_terms": 2}),
    "curved wear without slow laps": (without_slow_laps, {"wear_terms": 2}),
}


def compare_versions(laps, stints, pit_stops, periods, scored):
    """Return the best lap and time lost for each scored stop under every version of the model."""
    stints = align_stints(stints, pit_stops)
    clean = clean_laps(laps, stints, periods)
    oldest = oldest_tires(stints)
    wanted = {(row["driver_number"], row["stop_number"]) for row in scored}
    rows = []
    for version, (choose, options) in VERSIONS.items():
        fit = fit_laps(choose(clean, laps), **options)
        for first, second in pairwise(stints):
            stop = (first["driver_number"], first["stint_number"])
            if second["driver_number"] != stop[0] or stop not in wanted or not fit:
                continue
            if first["compound"] not in fit["tires"] or second["compound"] not in fit["tires"]:
                continue
            costs = pit_lap_costs(first, second, fit["tires"], oldest)
            best = min(costs, key=costs.get)
            rows.append(
                {
                    "version": version,
                    "driver_number": stop[0],
                    "stop_number": stop[1],
                    "best_lap": best,
                    "seconds_lost": costs[first["lap_end"]] - costs[best],
                }
            )
    return rows
