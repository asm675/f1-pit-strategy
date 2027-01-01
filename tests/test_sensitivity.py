from datetime import datetime, timedelta

import pytest
from pit_model import score_stops
from sensitivity import VERSIONS, compare_versions, without_slow_laps, without_traffic
from test_pit_model import race


def test_every_version_agrees_when_the_race_follows_the_model():
    laps, stints, pit_stops = race([15, 23, 30, 35])
    # put the cars 10 s apart, so none of them are in traffic
    laps = [
        {**lap, "date_start": lap["date_start"] + timedelta(seconds=10 * lap["driver_number"])} for lap in laps
    ]
    scored = score_stops(laps, stints, pit_stops, [], samples=5)
    rows = compare_versions(laps, stints, pit_stops, [], scored)
    assert len(rows) == len(VERSIONS) * 4
    expected = {row["driver_number"]: row for row in scored}
    for row in rows:
        assert row["best_lap"] == expected[row["driver_number"]]["best_lap"]
        assert row["seconds_lost"] == pytest.approx(expected[row["driver_number"]]["seconds_lost"], abs=1e-4)


def test_only_scored_stops_are_compared():
    laps, stints, pit_stops = race([15, 23, 30, 35])
    rows = compare_versions(laps, stints, pit_stops, [], [{"driver_number": 2, "stop_number": 1}])
    assert {row["driver_number"] for row in rows} == {2}


def test_slow_laps_and_laps_in_traffic_are_left_out():
    start = datetime(2025, 1, 1)
    clean = [{"driver_number": 1, "lap_number": n, "seconds": s} for n, s in ((2, 90), (3, 90), (4, 95))]
    assert [lap["lap_number"] for lap in without_slow_laps(clean, [])] == [2, 3]
    laps = [
        {"driver_number": 2, "lap_number": 2, "date_start": start},
        {"driver_number": 1, "lap_number": 2, "date_start": start + timedelta(seconds=1)},
        {"driver_number": 2, "lap_number": 3, "date_start": start + timedelta(seconds=90)},
        {"driver_number": 1, "lap_number": 3, "date_start": start + timedelta(seconds=95)},
    ]
    assert [lap["lap_number"] for lap in without_traffic(clean, laps)] == [3]
