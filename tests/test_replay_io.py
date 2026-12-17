from datetime import date

import pandas as pd
import pytest

from fare import synthetic as S
from fare.replay_io import RunIndex, build_journey, journeys_from_population, stop_events_from_df


def _df():
    j, a, b, h = S.synthetic_journey(date(2026, 1, 5), S.MISSED_LEG1, S.MISSED_LEG2, history_days=3)
    return pd.DataFrame([r.__dict__ for r in a + b + h])


def test_round_trip_and_leg1_found_across_midnight():
    rows = stop_events_from_df(_df())
    idx = RunIndex(rows)
    pop = pd.DataFrame([{"pair_id": "p1", "station": "CNB", "leg1_train": "90101", "leg2_train": "90202",
                         "label_quality": "exact"}])
    j = build_journey(pop.iloc[0], date(2026, 1, 5), idx)
    assert j.leg1.start_date == date(2026, 1, 4) and j.sched_slack_min == 90
    assert j.leg1.board_station == "NDLS" and j.leg2.alight_station == "BSB"
    js = list(journeys_from_population(pop, idx, date(2026, 1, 1), date(2026, 1, 5)))
    assert len(js) == 4


def test_missing_columns_are_reported_not_guessed():
    with pytest.raises(KeyError, match="missing columns"):
        stop_events_from_df(_df().drop(columns=["act_arr"]))


def test_direction_rule():
    from fare.replay_io import direction
    assert direction("NDLS", "CNB", "BSB") == "forward"
    assert direction("PNBE", "BSB", "CNB") == "forward"
    assert direction("PRYJ", "BSB", "CNB") == "backtrack"
    assert direction("CNB", "LKO", "LJN") == "backtrack"     # same rank: not progress
    assert direction("XYZ", "CNB", "BSB") == "unknown"


def test_board_and_alight_prefer_a_forward_combination():
    rows = stop_events_from_df(_df())
    idx = RunIndex(rows)
    row = {"pair_id": "p1", "station": "CNB", "leg1_train": "90101", "leg2_train": "90202",
           "label_quality": "exact", "leg1_boardings": "NDLS", "leg2_destinations": "PRYJ,BSB"}
    j = build_journey(row, date(2026, 1, 5), idx)
    assert (j.leg1.board_station, j.leg2.alight_station) == ("NDLS", "BSB")
