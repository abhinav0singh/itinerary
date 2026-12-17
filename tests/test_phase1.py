import datetime as dt

import pandas as pd
import pytest

from fare import guard
from fare.config import IST
from fare.data_contracts import check_runs
from fare.pairs import build_pair_days
from fare.population import population_sha256
from fare.timetable import day_offset_from_times
from tests.conftest import PROCESSED, ROOT, need


def ts(s):
    return pd.Timestamp(s, tz=IST)


def test_freeze_required_without_tag(monkeypatch):
    monkeypatch.delenv("FARE_UNIT_TEST_FAKE_FREEZE", raising=False)
    monkeypatch.setattr(guard, "freeze_tag_exists", lambda: False)
    with pytest.raises(guard.FreezeRequired):
        guard.require_freeze()


def test_protected_windows():
    assert guard.protected(dt.date(2026, 1, 16))
    assert guard.protected(dt.date(2026, 2, 7))
    assert guard.protected(dt.date(2026, 12, 5))
    assert not guard.protected(dt.date(2026, 1, 15))
    assert not guard.protected(dt.date(2025, 12, 31))


def test_day_offset_heuristic():
    t = dt.time
    assert day_offset_from_times([t(20), t(23), t(1), None, t(5), t(4)]) == [0, 0, 1, 1, 1, 2]


def _run(train, d, stops, src="kaggle"):
    rows = []
    for i, (st, sa, sd, aa, ad) in enumerate(stops, 1):
        rows.append(dict(train_number=train, start_date=d, seq=i, station_code=st,
                         sched_arr=sa, sched_dep=sd, act_arr=aa, act_dep=ad,
                         arr_delay_min=None if aa is None else int((aa - sa).total_seconds() // 60),
                         dep_delay_min=None if ad is None else int((ad - sd).total_seconds() // 60),
                         arr_reported=None, dep_reported=None, source=src, category="SUF",
                         status="completed", run_quality=None, train_name="X"))
    return rows


def test_contract_drops_backwards_run_whole():
    d = dt.date(2025, 3, 1)
    good = _run("11111", d, [("NDLS", None, ts("2025-03-01 10:00"), None, ts("2025-03-01 10:05")),
                             ("CNB", ts("2025-03-01 15:00"), None, ts("2025-03-01 15:10"), None)])
    bad = _run("22222", d, [("NDLS", None, ts("2025-03-01 10:00"), None, ts("2025-03-01 12:00")),
                            ("CNB", ts("2025-03-01 15:00"), None, ts("2025-03-01 11:00"), None)])
    df = pd.DataFrame(good + bad)
    for c in ("sched_arr", "sched_dep", "act_arr", "act_dep"):
        df[c] = pd.to_datetime(df[c])
    clean, rep = check_runs(df)
    assert set(clean["train_number"]) == {"11111"}
    assert rep["runs_dropped"] == 1 and rep["fail_actual_backwards_runs"] == 1


def _pairs_fixture(d2):
    d = d2
    leg1 = _run("11111", d, [("NDLS", None, ts(f"{d} 06:00"), None, ts(f"{d} 06:00")),
                             ("CNB", ts(f"{d} 11:00"), ts(f"{d} 11:05"), ts(f"{d} 11:50"), None)])
    leg2 = _run("33333", d, [("CNB", None, ts(f"{d} 12:00"), None, ts(f"{d} 12:10")),
                             ("BSB", ts(f"{d} 17:00"), None, ts(f"{d} 17:10"), None)])
    se = pd.DataFrame(leg1 + leg2)
    for c in ("sched_arr", "sched_dep", "act_arr", "act_dep"):
        se[c] = pd.to_datetime(se[c])
    pop = pd.DataFrame([dict(pair_id="CNB-11111-33333", station="CNB", leg1_train="11111", leg2_train="33333",
                             sched_arr_min_leg1=660, sched_dep_min_leg2=720, sched_slack_min=60,
                             label_quality="exact", leg1_boardings="NDLS", leg2_destinations="BSB",
                             timetable_version="t")])
    return pop, se


def test_pair_day_missed_from_actuals_dev_window():
    pop, se = _pairs_fixture(dt.date(2025, 3, 1))
    out = build_pair_days(pop, se)
    assert len(out) == 1
    r = out.iloc[0]
    assert r["label_quality_run"] == "exact" and r["split"] == "training"
    # leg1 arrives 11:50, +30 = 12:20 > leg2 actual dep 12:10 -> missed
    assert bool(r["missed"]) is True


def test_pair_day_outcomes_hidden_in_test_window(monkeypatch):
    pop, se = _pairs_fixture(dt.date(2026, 1, 20))
    out = build_pair_days(pop, se)
    r = out.iloc[0]
    assert r["protected"] and r["labelled"]
    assert pd.isna(r["missed"]) and r["l1_act_arr"] is None and r["l2_act_dep"] is None
    monkeypatch.setattr(guard, "freeze_tag_exists", lambda: False)
    monkeypatch.delenv("FARE_UNIT_TEST_FAKE_FREEZE", raising=False)
    with pytest.raises(guard.FreezeRequired):
        build_pair_days(pop, se, include_protected_outcomes=True)


def test_population_frozen_hash():
    p = need(ROOT / "eval" / "population.parquet")
    want = (ROOT / "eval" / "population.sha256").read_text().split()[0]
    assert population_sha256(p) == want


def test_population_rules():
    pop = pd.read_parquet(need(ROOT / "eval" / "population.parquet"))
    assert pop["pair_id"].is_unique
    assert pop["sched_slack_min"].between(30, 240).all()
    assert (pop["leg1_train"] != pop["leg2_train"]).all()
    for r in pop.itertuples():
        assert not set(r.leg2_destinations.split(",")) & set(r.leg1_boardings.split(","))


def test_stop_events_contract():
    se = pd.read_parquet(need(PROCESSED / "stop_events.parquet"))
    assert not se.duplicated(["source", "train_number", "start_date", "seq"]).any()
    assert (se["train_number"].str.len() == 5).all()
    for c in ("sched_arr", "sched_dep", "act_arr", "act_dep"):
        assert se[c].dt.tz is not None
    for c in ("arr_delay_min", "dep_delay_min"):
        v = se[c].dropna()
        assert v.between(-120, 1440).all()


def test_pair_direction_forward_and_backtrack():
    import pandas as pd
    from fare.population import pair_direction
    pop = pd.DataFrame({"station": ["BSB", "BSB", "CNB"],
                        "leg1_boardings": ["NDLS,PRYJ", "NDLS,PRYJ", "NDLS"],
                        "leg2_destinations": ["LKO", "DDU,LKO", "LKO"]})
    assert pair_direction(pop).tolist() == ["backtrack", "forward", "forward"]
