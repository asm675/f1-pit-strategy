from datetime import datetime, timedelta

import pit_model
import pytest
from pit_model import align_stints, clean_laps, fit_tires, pit_lap_costs, score_stops

START = datetime(2025, 1, 1)
LAPS = 50
# made-up tires: softs are 0.95 s faster when new but wear twice as fast
TIRES = {"SOFT": (0.0, 0.1), "HARD": (0.95, 0.05)}
SPEEDUP = 0.06


def race(stops, tires=TIRES):
    """A race with no noise, where each driver starts on softs and switches to hards after one lap."""
    laps, stints = [], []
    pit_stops = [
        {"driver_number": d, "lap_number": stop, "stop_duration": 2.5} for d, stop in enumerate(stops, start=1)
    ]
    for driver, stop in enumerate(stops, start=1):
        for number, compound, start, end in ((1, "SOFT", 1, stop), (2, "HARD", stop + 1, LAPS)):
            stints.append(
                {
                    "driver_number": driver,
                    "stint_number": number,
                    "lap_start": start,
                    "lap_end": end,
                    "compound": compound,
                    "tyre_age_at_start": 0,
                }
            )
            pace, wear = tires[compound]
            for lap in range(start, end + 1):
                pit = 20 if lap in (stop, stop + 1) else 0
                laps.append(
                    {
                        "driver_number": driver,
                        "lap_number": lap,
                        "date_start": START + timedelta(seconds=100 * lap),
                        "lap_duration": 90 + driver / 10 + pace + wear * (lap - start) - SPEEDUP * lap + pit,
                        "is_pit_out_lap": lap == stop + 1,
                    }
                )
    return laps, stints, pit_stops


def period(status, lap):
    start = START + timedelta(seconds=100 * lap + 10)
    return {"status": status, "started_at": start, "ended_at": start + timedelta(seconds=20)}


def test_recovers_known_tires():
    laps, stints, _ = race([15, 23, 30, 35])
    tires = fit_tires(clean_laps(laps, stints, []))
    hard, soft = tires["HARD"], tires["SOFT"]
    assert soft[1] == pytest.approx(0.1)
    assert hard[1] == pytest.approx(0.05)
    assert hard[0] - soft[0] == pytest.approx(0.95)


def test_finds_the_known_best_lap_and_time_lost():
    # setting the slope of the total time to zero gives the best lap:
    # (0.95 + 0.05 * 50 + (0.1 - 0.05) / 2) / (0.1 + 0.05) = 23.2
    rows = score_stops(*race([15, 23, 30, 35]), [], samples=20)
    assert [row["best_lap"] for row in rows] == [23, 23, 23, 23]
    assert rows[1]["seconds_lost"] == 0
    # each lap away from 23.17 costs wear, by hand: 0.15 / 2 * ((30 - 23.17) ** 2 - (23 - 23.17) ** 2)
    assert rows[2]["seconds_lost"] == pytest.approx(3.5, abs=0.01)
    assert all(row["seconds_lost_low"] <= row["seconds_lost_high"] for row in rows)


def test_clean_laps_leaves_out_lap_1_pit_laps_and_disrupted_laps():
    laps, stints, _ = race([20])
    kept = {lap["lap_number"] for lap in clean_laps(laps, stints, [period("YELLOW", 30)])}
    assert set(range(1, LAPS + 1)) - kept == {1, 20, 21, 30}


def test_pit_laps_never_run_a_tire_longer_than_anyone_did():
    first = {"lap_start": 1, "lap_end": 5, "compound": "SOFT", "tyre_age_at_start": 0}
    second = {"lap_start": 6, "lap_end": 50, "compound": "HARD", "tyre_age_at_start": 0}
    costs = pit_lap_costs(first, second, TIRES, {"SOFT": 29, "HARD": 34})
    # the lap really used is always kept, so time lost can't be negative
    assert sorted(costs) == [5, *range(15, 31)]


def test_a_stop_under_a_safety_car_is_not_scored():
    rows = score_stops(*race([15, 23, 30, 35]), [period("SAFETY_CAR", 30)], samples=5)
    assert [row["not_scored_because"] for row in rows] == [None, None, "safety car or red flag", None]
    assert "best_lap" not in rows[2]


def test_impossible_wear_is_not_scored():
    improving = race([15, 23, 30, 35], tires={"SOFT": (0.0, -0.1), "HARD": (0.95, 0.05)})
    assert {row["not_scored_because"] for row in score_stops(*improving, [])} == {"implausible tire wear"}


def test_wear_cannot_be_measured_when_everyone_stops_on_the_same_lap():
    rows = score_stops(*race([25, 25, 25, 25]), [])
    assert {row["not_scored_because"] for row in rows} == {"tire wear can't be measured"}


def test_a_stop_with_no_other_lap_to_compare_is_not_scored(monkeypatch):
    # any other lap would need a longer stint than anyone ran, so zero time lost would mean nothing
    monkeypatch.setattr(pit_model, "fit_tires", lambda clean: TIRES)
    rows = score_stops(*race([25, 25]), [], samples=1)
    assert {row["not_scored_because"] for row in rows} == {"no other lap to compare"}


def test_stints_are_moved_to_the_lap_of_the_stop():
    # Monaco and Montreal 2025: stints end a lap before the stop, even for stops on consecutive laps
    stints = [
        {"driver_number": 1, "stint_number": n, "lap_start": start, "lap_end": end}
        for n, start, end in ((1, 1, 36), (2, 37, 66), (3, 67, 67), (4, 68, 70))
    ]
    pit_stops = [{"driver_number": 1, "lap_number": lap} for lap in (37, 67, 68)]
    assert [(s["lap_start"], s["lap_end"]) for s in align_stints(stints, pit_stops)] == [
        (1, 37),
        (38, 67),
        (68, 68),
        (69, 70),
    ]


def test_a_tire_change_with_no_recorded_stop_is_not_scored():
    laps, stints, pit_stops = race([15, 23, 30, 35])
    rows = score_stops(laps, stints, pit_stops[1:], [], samples=5)
    assert [row["not_scored_because"] for row in rows] == ["no matching pit stop", None, None, None]


def test_a_stop_is_not_scored_when_no_resample_can_be_fitted(monkeypatch):
    fits = iter([TIRES, None])
    monkeypatch.setattr(pit_model, "fit_tires", lambda clean: next(fits))
    rows = score_stops(*race([15, 23, 30, 35]), [], samples=1)
    assert {row["not_scored_because"] for row in rows} == {"too few drivers on these tires"}
    assert "best_lap" not in rows[0]


def test_likely_forced_stops_are_not_scored():
    laps, stints, pit_stops = race([2, 23, 30, 35])
    pit_stops[1]["stop_duration"] = 29.0  # a long repair
    pit_stops[2]["stop_duration"] = None  # sometimes missing, which says nothing about the stop
    rows = score_stops(laps, stints, pit_stops, [], samples=5)
    assert [row["not_scored_because"] for row in rows] == ["likely forced stop"] * 2 + [None] * 2
