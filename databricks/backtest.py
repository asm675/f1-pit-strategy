"""Measure how well the lap time model predicts stints it hasn't seen."""

from collections import Counter, defaultdict

import numpy as np
from pit_model import MIN_LAPS, clean_laps, fit_laps, tire_seconds

MIN_STINT_LAPS = 5


def predict(fit, lap):
    tires = tire_seconds(fit["tires"][lap["compound"]], lap["tire_age"])
    speedup = sum(c * lap["lap_number"] ** power for power, c in enumerate(fit["speedup"]))
    return fit["drivers"][lap["driver_number"]] + tires + speedup


def backtest(laps, stints, periods):
    """Hide each stint in turn, predict it from the rest of the race, and return the average errors.

    Whole stints are hidden because neighbouring laps are so alike that hiding single laps would
    make the model look better than it is. The baselines are the same model without tire wear,
    and the driver's average lap in their other stints.
    """
    by_stint = defaultdict(list)
    for lap in clean_laps(laps, stints, periods):
        stint = next(
            s["stint_number"]
            for s in stints
            if s["driver_number"] == lap["driver_number"]
            and s["lap_start"] <= lap["lap_number"] <= s["lap_end"]
        )
        by_stint[lap["driver_number"], stint].append(lap)

    errors, tested = defaultdict(list), 0
    for hidden, target in by_stint.items():
        rest = [lap for stint, group in by_stint.items() if stint != hidden for lap in group]
        own = [lap["seconds"] for lap in rest if lap["driver_number"] == hidden[0]]
        compound_laps = Counter(lap["compound"] for lap in rest)[target[0]["compound"]]
        if len(target) < MIN_STINT_LAPS or len(own) < MIN_STINT_LAPS or compound_laps < MIN_LAPS:
            continue
        model, no_wear = fit_laps(rest), fit_laps(rest, wear_terms=0)
        if not model or not no_wear:
            continue
        tested += 1
        for lap in target:
            errors["model"].append(predict(model, lap) - lap["seconds"])
            errors["no_wear"].append(predict(no_wear, lap) - lap["seconds"])
            errors["constant"].append(np.mean(own) - lap["seconds"])

    result = {"stints_tested": tested, "laps_tested": len(errors["model"])}
    for name in ("model", "no_wear", "constant"):
        off = np.array(errors[name])
        result[f"{name}_mae"] = float(np.mean(np.abs(off))) if tested else None
        result[f"{name}_rmse"] = float(np.sqrt(np.mean(off**2))) if tested else None
    return result
