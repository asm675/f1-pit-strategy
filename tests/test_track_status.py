from track_status import track_periods


def msg(time, lap, message, flag=None, scope=None, sector=None):
    return {"date": time, "lap_number": lap, "message": message, "flag": flag, "scope": scope, "sector": sector}


def summary(messages):
    return [(p["status"], p["sector"], p["lap_start"], p["lap_end"]) for p in track_periods(messages)]


CLEAR = ("TRACK CLEAR", "CLEAR", "Track")
CHEQUERED = ("CHEQUERED FLAG", "CHEQUERED", "Track")


def test_safety_car_lasts_until_the_track_is_clear():
    # Sakhir 2025
    messages = [
        msg("15:56:09", 32, "SAFETY CAR DEPLOYED"),
        msg("16:02:20", 35, "SAFETY CAR IN THIS LAP"),
        msg("16:03:55", 35, *CLEAR),
    ]
    assert track_periods(messages) == [
        {
            "status": "SAFETY_CAR",
            "sector": None,
            "started_at": "15:56:09",
            "lap_start": 32,
            "ended_at": "16:03:55",
            "lap_end": 35,
        }
    ]


def test_race_that_finishes_behind_the_safety_car():
    # Montreal 2025: the track clear message only came after the finish
    messages = [
        msg("19:27:32", 67, "SAFETY CAR DEPLOYED"),
        msg("19:34:56", 70, *CHEQUERED),
        msg("19:39:45", 70, *CLEAR),
    ]
    assert summary(messages) == [("SAFETY_CAR", None, 67, 70)]


def test_virtual_safety_car_that_becomes_a_red_flag():
    messages = [
        msg("1", 5, "VIRTUAL SAFETY CAR DEPLOYED"),
        msg("2", 6, "RED FLAG", "RED", "Track"),
        msg("3", 7, *CLEAR),
    ]
    assert summary(messages) == [("VSC", None, 5, 6), ("RED", None, 6, 7)]


def test_yellow_flags_are_tracked_by_sector():
    messages = [
        msg("1", 3, "YELLOW IN TRACK SECTOR 4", "YELLOW", "Sector", 4),
        msg("2", 3, "YELLOW IN TRACK SECTOR 9", "YELLOW", "Sector", 9),
        msg("3", 4, "DOUBLE YELLOW IN TRACK SECTOR 4", "DOUBLE YELLOW", "Sector", 4),
        msg("4", 5, "CLEAR IN TRACK SECTOR 4", "CLEAR", "Sector", 4),
        msg("5", 6, *CLEAR),
    ]
    assert summary(messages) == [("YELLOW", 4, 3, 5), ("YELLOW", 9, 3, 6)]


def test_green_light_ends_a_yellow_but_not_a_safety_car():
    messages = [
        msg("1", 1, "YELLOW IN TRACK SECTOR 2", "YELLOW", "Sector", 2),
        msg("2", 1, "SAFETY CAR DEPLOYED"),
        msg("3", 2, "GREEN LIGHT - PIT EXIT OPEN", "GREEN", "Track"),
        msg("4", 3, *CLEAR),
    ]
    assert summary(messages) == [("YELLOW", 2, 1, 2), ("SAFETY_CAR", None, 1, 3)]


def test_nothing_is_recorded_after_the_finish_or_for_a_quiet_race():
    late_yellow = msg("2", 53, "YELLOW IN TRACK SECTOR 1", "YELLOW", "Sector", 1)
    assert summary([msg("1", 53, *CHEQUERED), late_yellow]) == []
    assert summary([]) == []


def test_messages_with_the_same_time_give_the_same_answer_in_any_order():
    # Miami 2025: sector 13 was cleared and flagged again within the same second
    messages = [
        msg("20:06:00", 2, "DOUBLE YELLOW IN TRACK SECTOR 13", "DOUBLE YELLOW", "Sector", 13),
        msg("20:08:51", 3, "CLEAR IN TRACK SECTOR 13", "CLEAR", "Sector", 13),
        msg("20:08:51", 3, "DOUBLE YELLOW IN TRACK SECTOR 13", "DOUBLE YELLOW", "Sector", 13),
        msg("20:09:08", 3, *CLEAR),
    ]
    assert len(track_periods(messages)) == 2
    assert track_periods(messages) == track_periods(messages[::-1])
