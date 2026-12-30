import pytest
from backtest import backtest
from test_pit_model import race


def test_predicts_hidden_stints_of_a_race_that_follows_the_model():
    laps, stints, _ = race([15, 23, 30, 35])
    result = backtest(laps, stints, [])
    assert result["stints_tested"] == 8
    assert result["model_mae"] == pytest.approx(0, abs=1e-6)
    assert result["model_mae"] < result["no_wear_mae"] < result["constant_mae"]


def test_hidden_laps_are_not_used_for_the_prediction():
    laps, stints, _ = race([15, 23, 30, 35])
    slow = [
        {**lap, "lap_duration": lap["lap_duration"] + 5}
        if lap["driver_number"] == 1 and lap["lap_number"] > 16
        else lap
        for lap in laps
    ]
    # only driver 1's second stint is slow, so only that stint should be badly predicted when hidden
    assert backtest(slow, stints, [])["model_mae"] > 1


def test_a_race_with_nothing_to_test_has_no_error():
    laps, stints, _ = race([25])
    assert backtest(laps, stints, [])["model_mae"] is None
