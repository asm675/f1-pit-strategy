"""Estimate the best lap for each pit stop in one dry race, and the time lost by stopping on another lap.

Rows are plain dicts with the same column names as the silver tables.
"""

import random
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import pairwise

import numpy as np

DRY = ("SOFT", "MEDIUM", "HARD")
MIN_LAPS = 30  # clean laps needed on a compound before trusting its wear rate
PLAUSIBLE_WEAR = (0, 0.3)  # seconds slower per lap of tire age
# Stops this early or this slow usually mean damage or a penalty, not a choice of lap.
FORCED_UNTIL_LAP = 3
FORCED_STOP_SECONDS = 10


def overlaps(lap, periods):
    start, end = lap["date_start"], lap["date_start"] + timedelta(seconds=lap["lap_duration"])
    return any(p["started_at"] < end and p["ended_at"] > start for p in periods)


def align_stints(stints, pit_stops):
    """Make each stint end on the lap the driver pitted, and note stints with no recorded stop.

    At tracks where the pit box is before the finish line, such as Monaco, OpenF1 ends the
    stint one lap before the stop.
    """
    stops = {(stop["driver_number"], stop["lap_number"]) for stop in pit_stops}
    aligned = [dict(s) for s in sorted(stints, key=lambda s: (s["driver_number"], s["stint_number"]))]
    for first, second in pairwise(aligned):
        driver, end = first["driver_number"], first["lap_end"]
        if driver != second["driver_number"]:
            continue
        pit_lap = next((lap for lap in (end, end + 1) if (driver, lap) in stops), None)
        first["stop_recorded"] = pit_lap is not None
        if pit_lap is not None:
            stops.remove((driver, pit_lap))  # so back-to-back stops don't match the same one
            first["lap_end"] = pit_lap
            second["lap_start"] = pit_lap + 1
    return aligned


def clean_laps(laps, stints, periods):
    """Keep laps that show normal dry pace, and add each one's compound and tire age."""
    clean = []
    for lap in laps:
        number, driver = lap["lap_number"], lap["driver_number"]
        own = [s for s in stints if s["driver_number"] == driver]
        stint = next((s for s in own if s["lap_start"] <= number <= s["lap_end"]), None)
        if stint is None or stint["compound"] not in DRY or not lap["lap_duration"] or not lap["date_start"]:
            continue
        in_lap = number == stint["lap_end"] and any(s["lap_start"] > number for s in own)
        out_lap = lap["is_pit_out_lap"] or (number == stint["lap_start"] and stint["stint_number"] > 1)
        if number == 1 or in_lap or out_lap or overlaps(lap, periods):
            continue
        clean.append(
            {
                "driver_number": driver,
                "lap_number": number,
                "seconds": lap["lap_duration"],
                "compound": stint["compound"],
                "tire_age": stint["tyre_age_at_start"] + number - stint["lap_start"],
            }
        )
    return clean


def fit_laps(clean, wear_terms=1, speedup_terms=1):
    """Fit driver pace, tires and speedup, or return None if the laps can't separate them.

    Fits lap time = driver pace + compound pace + wear * tire age + speedup * lap number.
    The speedup (negative) covers fuel burning off and the track gaining grip. It can be told
    apart from wear because drivers stop on different laps, so the same lap is run on tires of
    many ages.

    wear_terms and speedup_terms set the shape of each effect: 0 leaves it out, 1 is a straight
    line and 2 is a curve. The model uses straight lines. The others are for testing it.
    """
    drivers = sorted({lap["driver_number"] for lap in clean})
    compounds = sorted({lap["compound"] for lap in clean})
    driver = np.array([lap["driver_number"] for lap in clean])
    compound = np.array([lap["compound"] for lap in clean])
    age = np.array([lap["tire_age"] for lap in clean])
    number = np.array([lap["lap_number"] for lap in clean])

    columns = [driver == d for d in drivers]
    columns += [compound == c for c in compounds[1:]]  # pace is relative to the first compound
    columns += [(compound == c) * age**power for c in compounds for power in range(1, wear_terms + 1)]
    columns += [number**power for power in range(1, speedup_terms + 1)]
    matrix = np.column_stack(columns).astype(float)
    solution, _, rank, _ = np.linalg.lstsq(matrix, np.array([lap["seconds"] for lap in clean]), rcond=None)
    if rank < matrix.shape[1]:
        return None
    values = [float(value) for value in solution]
    pace_start = len(drivers)
    wear_start = pace_start + len(compounds) - 1
    speedup_start = wear_start + wear_terms * len(compounds)
    paces = [0.0, *values[pace_start:wear_start]]
    tires = {}
    for i, c in enumerate(compounds):
        start = wear_start + i * wear_terms
        tires[c] = (paces[i], *values[start : start + wear_terms])
    return {
        "drivers": dict(zip(drivers, values[: len(drivers)], strict=True)),
        "tires": tires,
        "speedup": (0.0, *values[speedup_start:]),
    }


def fit_tires(clean):
    """Return {compound: (pace, wear)} in seconds, or None if the laps can't separate them."""
    fit = fit_laps(clean)
    return fit and fit["tires"]


def oldest_tires(stints):
    """Return the highest tire age anyone reached on each compound."""
    oldest = defaultdict(int)
    for s in stints:
        oldest[s["compound"]] = max(
            oldest[s["compound"]], s["tyre_age_at_start"] + s["lap_end"] - s["lap_start"]
        )
    return oldest


def tire_seconds(coefficients, age):
    """Seconds a tire adds to a lap: pace + wear * age, plus an age squared term if there is one."""
    return sum(c * age**power for power, c in enumerate(coefficients))


def pit_lap_costs(first, second, tires, oldest):
    """Return {pit lap: predicted seconds} for two stints, moving only the lap between them.

    Driver pace, the speedup and time in the pits are the same whichever lap is chosen, so they
    are left out. Laps that would run a tire for longer than anyone did in this race are skipped.
    """

    def stint_seconds(stint, length):
        start = stint["tyre_age_at_start"]
        return sum(tire_seconds(tires[stint["compound"]], age) for age in range(start, start + length))

    costs = {}
    for lap in range(first["lap_start"], second["lap_end"]):
        lengths = (lap - first["lap_start"] + 1, second["lap_end"] - lap)
        allowed = all(
            stint["tyre_age_at_start"] + length - 1 <= oldest[stint["compound"]]
            for stint, length in zip((first, second), lengths, strict=True)
        )
        if allowed or lap == first["lap_end"]:
            costs[lap] = stint_seconds(first, lengths[0]) + stint_seconds(second, lengths[1])
    return costs


def score_stops(laps, stints, pit_stops, periods, samples=200):
    """Return one row per stop. Stops the model can't judge get a reason instead of an estimate.

    The low and high values are the 5th and 95th percentiles from refitting the tires on drivers
    drawn at random with replacement, which shows how much the answer depends on who raced.
    """
    stints = align_stints(stints, pit_stops)
    clean = clean_laps(laps, stints, periods)
    by_driver = defaultdict(list)
    for lap in clean:
        by_driver[lap["driver_number"]].append(lap)
    lap_counts = Counter(lap["compound"] for lap in clean)
    oldest = oldest_tires(stints)
    tires = fit_tires(clean) if clean else None
    resampled = []
    if tires:
        pick = random.Random(0)  # fixed seed, so a rerun gives the same ranges
        drivers = sorted(by_driver)
        for _ in range(samples):
            fit = fit_tires([lap for d in pick.choices(drivers, k=len(drivers)) for lap in by_driver[d]])
            if fit:
                resampled.append(fit)

    stationary = {(s["driver_number"], s["lap_number"]): s["stop_duration"] for s in pit_stops}
    in_laps = {(lap["driver_number"], lap["lap_number"]): lap for lap in laps}
    neutral = [p for p in periods if p["status"] != "YELLOW"]
    rows = []
    for first, second in pairwise(stints):
        if first["driver_number"] != second["driver_number"]:
            continue
        compounds = (first["compound"], second["compound"])
        in_lap = in_laps.get((first["driver_number"], first["lap_end"]))
        reason = None
        if not first["stop_recorded"]:
            reason = "no matching pit stop"
        elif not in_lap or not in_lap["lap_duration"] or not in_lap["date_start"]:
            reason = "in-lap has no time"
        elif overlaps(in_lap, neutral):
            reason = "safety car or red flag"
        elif (
            first["lap_end"] <= FORCED_UNTIL_LAP
            or (stationary[first["driver_number"], first["lap_end"]] or 0) >= FORCED_STOP_SECONDS
        ):
            reason = "likely forced stop"
        elif min(lap_counts[c] for c in compounds) < MIN_LAPS:
            reason = "too few clean laps"
        elif not tires:
            reason = "tire wear can't be measured"
        elif not all(PLAUSIBLE_WEAR[0] <= tires[c][1] <= PLAUSIBLE_WEAR[1] for c in compounds):
            reason = "implausible tire wear"
        elif len(pit_lap_costs(first, second, tires, oldest)) == 1:
            reason = "no other lap to compare"
        row = {
            "driver_number": first["driver_number"],
            "stop_number": first["stint_number"],
            "from_compound": first["compound"],
            "to_compound": second["compound"],
            "actual_lap": first["lap_end"],
            "not_scored_because": reason,
        }
        if reason is None:

            def answer(fit, first=first, second=second):
                costs = pit_lap_costs(first, second, fit, oldest)
                best = min(costs, key=costs.get)
                return best, costs[first["lap_end"]] - costs[best]

            spread = [answer(fit) for fit in resampled if all(c in fit for c in compounds)]
            if not spread:
                rows.append({**row, "not_scored_because": "too few drivers on these tires"})
                continue
            row["best_lap"], row["seconds_lost"] = answer(tires)
            for name, values in zip(("best_lap", "seconds_lost"), zip(*spread, strict=True), strict=True):
                low, high = np.percentile(values, [5, 95])
                row[f"{name}_low"], row[f"{name}_high"] = float(low), float(high)
        rows.append(row)
    return rows
