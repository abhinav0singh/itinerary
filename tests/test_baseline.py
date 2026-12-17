import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from fare.config import IST
from fare.history import delay_series, last_n_median
from tests.conftest import ROOT, need


def _se(delays, start=dt.date(2025, 3, 1)):
    rows = []
    for i, d in enumerate(delays):
        sd = start + dt.timedelta(days=i)
        sa = pd.Timestamp(f"{sd} 10:00", tz=IST)
        rows.append(dict(train_number="11111", station_code="CNB", start_date=sd, sched_arr=sa,
                         act_arr=sa + pd.Timedelta(minutes=d), act_dep=pd.NaT, arr_delay_min=d,
                         dep_delay_min=None))
    df = pd.DataFrame(rows)
    df["act_dep"] = pd.to_datetime(df["act_dep"]).dt.tz_localize(IST)
    return df


def test_last_n_median_only_sees_past():
    se = _se([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
    s = delay_series(se, "arr")
    # query at day 5 09:00 -> runs of days 0..4 visible (each arrives 10:00+delay on its day)
    t = pd.Timestamp("2025-03-06 09:00", tz=IST)
    q = pd.DataFrame({"train_number": ["11111"], "station_code": ["CNB"], "t": [t],
                      "run_start_date": [dt.date(2025, 3, 6)]})
    r = last_n_median(s, q)
    assert r["n_runs"].iloc[0] == 5 and r["med7"].iloc[0] == 30
    # exactly at visibility time of day 4's event: not visible (strictly before)
    t2 = pd.Timestamp("2025-03-05 10:50", tz=IST)
    q2 = q.assign(t=[t2], run_start_date=[dt.date(2025, 3, 5)])
    assert last_n_median(s, q2)["n_runs"].iloc[0] == 4


def test_last_n_median_refuses_same_or_later_run():
    se = _se([10, 20, 30, 40])
    s = delay_series(se, "arr")
    q = pd.DataFrame({"train_number": ["11111"], "station_code": ["CNB"],
                      "t": [pd.Timestamp("2025-03-10", tz=IST)], "run_start_date": [dt.date(2025, 3, 2)]})
    with pytest.raises(AssertionError):
        last_n_median(s, q)


def test_logistic_raw_matches_standardised():
    from fare.baseline import Logistic
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(60, 30, 500), "b": rng.normal(40, 50, 500)})
    y = (rng.random(500) < 1 / (1 + np.exp(-(-1 - 0.02 * X["a"] + 0.03 * X["b"])))).astype(int)
    m = Logistic(["a", "b"]).fit(X, y)
    raw = m.raw()
    z = raw["intercept"] + raw["coef"]["a"] * X["a"] + raw["coef"]["b"] * X["b"]
    assert np.allclose(1 / (1 + np.exp(-z)), m.predict(X))


def test_backend_artifacts_shape():
    d = need(ROOT / "models" / "baseline-v1" / "baseline.json").parent
    man = json.loads((d / "manifest.json").read_text())
    for k in ("version", "engine", "files", "evidence_cap", "variant_caps", "gates", "pairs"):
        assert k in man
    assert man["evidence_cap"] in ("probability", "band", "facts")
    b = json.loads((d / "baseline.json").read_text())
    assert set(b["b1"]) >= {"intercept", "slack", "leg1_delay"}
    assert b["default_delay"]["p50"] is None  # never a guessed default


def test_engine_on_model_api():
    d = need(ROOT / "models" / "baseline-v1" / "manifest.json").parent
    from fare.engine import BaselineEngine
    from fare.model_api import EvalContext, Journey, Leg, LiveReading
    eng = BaselineEngine(d)

    class H:
        def last_n_delays(self, train, station, kind="arr", n=7):
            return [30, 40, 50, 60, 70]
    t2 = pd.Timestamp("2026-01-05 14:00", tz=IST).to_pydatetime()
    t1 = pd.Timestamp("2026-01-05 13:00", tz=IST).to_pydatetime()
    j = Journey("CNB-11111-22222", dt.date(2026, 1, 5), "CNB", Leg("11111", dt.date(2026, 1, 5), "NDLS", "CNB"),
                Leg("22222", dt.date(2026, 1, 5), "CNB", "BSB"), t1, t2, "exact")
    far = EvalContext(t2 - dt.timedelta(hours=40), j, (None, None), None, H())
    out = far.journey and eng.evaluate(far)
    assert out.horizon == "H1" and out.used_live is False and out.p_internal is not None
    assert out.evidence_level in ("facts", "band", "probability")
    if out.evidence_level != "probability":
        assert out.p is None
    lr = LiveReading("11111", "XXXX", 3, "dep", 120.0, t2 - dt.timedelta(hours=3), t2 - dt.timedelta(hours=3),
                     10.0, "since_report", True)
    near = EvalContext(t2 - dt.timedelta(hours=3), j, (lr, None), None, H())
    o2 = eng.evaluate(near)
    assert o2.horizon == "H0"
