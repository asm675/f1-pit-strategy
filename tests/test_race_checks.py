from race_checks import ENDPOINTS, check_race


def race(stops=(20, 25), compounds=("MEDIUM", "HARD")):
    laps, stints, pit_stops = [], [], []
    for driver, stop in enumerate(stops, start=1):
        laps += [{"driver_number": driver, "lap_number": lap} for lap in range(1, 51)]
        for number, start, end in ((1, 1, stop), (2, stop + 1, 50)):
            stints.append(
                {
                    "driver_number": driver,
                    "stint_number": number,
                    "lap_start": start,
                    "lap_end": end,
                    "compound": compounds[number - 1],
                }
            )
        pit_stops.append({"driver_number": driver, "lap_number": stop})
    return laps, stints, pit_stops


def outcome(laps, stints, pit_stops, periods=(), received=ENDPOINTS, circuit="Suzuka"):
    result = check_race(received, laps, stints, pit_stops, periods, circuit)
    fields = ("data_quality_status", "race_conditions", "analytics_eligible", "exclusion_reason")
    return tuple(result[field] for field in fields)


def test_a_complete_dry_race_is_eligible():
    assert outcome(*race()) == ("PASS", "DRY", True, None)


def test_a_missing_endpoint_is_named():
    assert outcome([], [], [], received=ENDPOINTS[:-2]) == (
        "FAIL",
        None,
        False,
        "no data for weather, race_control",
    )


def test_a_race_with_missing_laps_fails():
    # Miami 2025: every file arrived, but laps 2 to 24 were not in them
    laps, stints, pit_stops = race()
    laps = [lap for lap in laps if not 2 <= lap["lap_number"] <= 24]
    assert outcome(laps, stints, pit_stops) == ("FAIL", "DRY", False, "laps are missing")


def test_a_race_whose_stints_and_stops_disagree_fails():
    laps, stints, _ = race()
    wrong_laps = [{"driver_number": 1, "lap_number": 10}, {"driver_number": 2, "lap_number": 40}]
    assert outcome(laps, stints, wrong_laps) == ("FAIL", "DRY", False, "stints and pit stops disagree")


def test_tire_changes_under_a_red_flag_need_no_pit_stop():
    laps, stints, _ = race(stops=(20, 20))
    red = [{"status": "RED", "lap_start": 20, "lap_end": 21}]
    assert outcome(laps, stints, [], red) == ("PASS", "DRY", True, None)


def test_a_wet_race_has_good_data_but_is_not_eligible():
    assert outcome(*race(compounds=("INTERMEDIATE", "MEDIUM"))) == ("PASS", "WET", False, "wet race")


def test_monaco_has_good_data_but_is_not_eligible():
    assert outcome(*race(), circuit="Monte Carlo") == ("PASS", "DRY", False, "pace not set by tires")
