import datetime as dt

import numpy as np
import pandas as pd
import pytest

from fare.config import IST
from fare.features import add_live, build, target_rows
from fare.residuals import ResidualPool, miss_probability
from tests.conftest import PROCESSED, ROOT, need


def ts(s):
    return pd.Timestamp(s, tz=IST)


def test_live_feature_only_from_earlier_stops_and_before_t():
    rows = pd.DataFrame({"train_number": ["1"], "start_date": [dt.date(2025, 3, 1)], "seq": [3],
                         "_t": pd.Series([ts("2025-03-01 12:00")]).dt.tz_convert("UTC").astype("datetime64[us, UTC]"),
                         "sched_event": [ts("2025-03-01 15:00")]})
    rep = pd.DataFrame({"train_number": ["1"] * 4, "start_date": [dt.date(2025, 3, 1)] * 4, "seq": [1, 2, 3, 4],
                        "station_code": list("ABCD"),
                        "sched": pd.Series([ts("2025-03-01 08:00"), ts("2025-03-01 10:00"), ts("2025-03-01 15:00"),
                                            ts("2025-03-01 17:00")]).dt.tz_convert("UTC").astype("datetime64[us, UTC]"),
                        "report_time": pd.Series([ts("2025-03-01 08:20"), ts("2025-03-01 12:30"), ts("2025-03-01 11:00"),
                                                  ts("2025-03-01 11:30")]).dt.tz_convert("UTC").astype("datetime64[us, UTC]"),
                        "delay": [10.0, 99.0, 77.0, 66.0]})
    out = add_live(rows, rep)
    # stop 2 reported after t, stops 3-4 are the target or later: only stop 1 is usable
    assert out["live_delay"].iloc[0] == 10.0
    assert out["live_age_min"].iloc[0] == pytest.approx(220.0)
    assert out["hrs_to_target"].iloc[0] == pytest.approx(7.0)


def test_build_drops_rows_whose_event_already_happened():
    se = pd.read_parquet(need(PROCESSED / "stop_events.parquet"))
    rows = target_rows(se).head(3000)
    X = build(se, rows, "H0", seed=1, q_missing=0.01)
    assert (X["act_event"].dt.tz_convert("UTC").astype("datetime64[us, UTC]") > X["_t"]).all()
    assert (X["_t"] < X["sched_event"].dt.tz_convert("UTC").astype("datetime64[us, UTC]")).all()
    assert (X["live_age_min"].dropna() > 0).all()


def test_miss_probability_formula():
    e = np.zeros((10, 2))
    # slack 60, leg1 +40 late, leg2 on time: 40 + 30 > 60 -> miss
    assert miss_probability(40, 0, 60, e) == 1.0
    assert miss_probability(20, 0, 60, e) == 0.0
    # leg2 late helps; negative leg2 delay is floored at 0
    assert miss_probability(40, 20, 60, e) == 0.0
    assert miss_probability(20, -50, 60, e) == 0.0


def test_pool_bucket_merges_when_small():
    rng = np.random.default_rng(0)
    rows = pd.DataFrame({"horizon": "H1", "cat_group": ["express"] * 250 + ["premium"] * 20,
                         "stress_corridor_24h": rng.uniform(0, 100, 270), "sched_min_from_origin": 100.0,
                         "event_date": [dt.date(2025, 12, 1 + i % 20) for i in range(270)], "resid": rng.normal(0, 30, 270)})
    pool = ResidualPool(rows, [33.0, 66.0])
    lv, key = pool.bucket("H1", "premium", 1, 0)
    assert lv == ("horizon",)
    e = pool.draw_pair(rng, "H1", 1, [("express", 1, 0), ("premium", 1, 0)], n=100)
    assert e.shape == (100, 2)


def test_fare_serving_engine_query():
    d = need(ROOT / "models" / "fare-v1" / "manifest.json").parent
    import json
    from fare.serving import load_engine
    from fare.serving_api import LegQuery, LiveInput, Query
    man = json.loads((d / "manifest.json").read_text())
    eng = load_engine(man, str(d))
    pop = pd.read_parquet(ROOT / "eval" / "population.parquet")
    r = pop[pop["label_quality"] == "exact"].iloc[0]
    day = dt.date(2026, 12, 16)
    s1 = pd.Timestamp(f"{day} 00:00", tz=IST) + pd.Timedelta(minutes=int(r.sched_arr_min_leg1))
    s2 = s1 + pd.Timedelta(minutes=int(r.sched_slack_min))
    t = s2 - pd.Timedelta(hours=30)
    q = Query(t=t.to_pydatetime(), horizon="H1",
              legs=[LegQuery(1, r.leg1_train, day, None, r.station, "arrival", s1.to_pydatetime(), False, None, None),
                    LegQuery(2, r.leg2_train, day, None, r.station, "departure", s2.to_pydatetime(), True, None, None)],
              slack_min=int(r.sched_slack_min), mct_min=30, pair_id=f"{r.leg1_train}-{r.leg2_train}-{r.station}")
    p = eng.predict(q)
    assert p.p_miss is None or 0.0 <= p.p_miss <= 1.0
    q0 = Query(t=(s2 - pd.Timedelta(hours=3)).to_pydatetime(), horizon="H0",
               legs=[LegQuery(1, r.leg1_train, day, None, r.station, "arrival", s1.to_pydatetime(), False, None,
                              LiveInput(90, 10.0, True, None, 2.0)),
                     LegQuery(2, r.leg2_train, day, None, r.station, "departure", s2.to_pydatetime(), True, None, None)],
               slack_min=int(r.sched_slack_min), mct_min=30, pair_id="x")
    p0 = eng.predict(q0)
    if p0.p_miss is not None:
        assert p0.used_live


def test_final_test_refuses_without_freeze(monkeypatch):
    from fare import guard
    import eval.final_test as ft
    monkeypatch.delenv("FARE_UNIT_TEST_FAKE_FREEZE", raising=False)
    monkeypatch.setattr(guard, "freeze_tag_exists", lambda: False)
    with pytest.raises(guard.FreezeRequired):
        ft.main()


def test_stress_index_strictly_before_t():
    from fare.fare_engine import StressIndex
    t0 = ts("2025-03-01 10:00")
    arr = pd.Series([t0, t0 + pd.Timedelta(hours=1), t0 + pd.Timedelta(hours=2)])
    se = pd.DataFrame({"station_code": ["CNB", "CNB", "CNB"], "act_arr": arr,
                       "act_dep": arr.where(arr.isna()), "arr_delay_min": [10, 20, 90]})
    si = StressIndex(se)
    r = si.at(t0 + pd.Timedelta(hours=1), "CNB")       # event at exactly t is not visible
    assert r["stress_station_24h"] == 10 and r["stress_station_n"] == 1
    r = si.at(t0 + pd.Timedelta(hours=26), "CNB")      # 24 h window
    assert r["stress_station_n"] == 1 and r["stress_station_24h"] == 90
