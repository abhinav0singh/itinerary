"""Weather features for the horizon models from the fog proxy (only used if G3 is accepted).

fog_station    : proxy score at the target station's forecast point for the relevant night
fog_corridor   : max proxy score over the six corridor points for that night
Relevant night: the night (20:00-10:00 IST) containing the scheduled event, or the previous
night when the event is between 10:00 and 20:00.
Lead: H0 uses lead day 1, H1 uses lead day 2, so the forecast run (about N days before the
valid day) precedes the prediction time. H3 gets no weather.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import IST, corridor
from .fogproxy import night_features

LEAD_FOR = {"H0": 1, "H1": 2}


def score_table(fc: pd.DataFrame, model: dict) -> pd.DataFrame:
    parts = []
    for lead in (1, 2):
        nf = night_features(fc, lead_day=lead)
        z = model["intercept"] + sum(model["coef"][f] * nf[f] for f in model["features"])
        nf["score"] = 1 / (1 + np.exp(-z))
        nf["lead_day"] = lead
        parts.append(nf[["point_id", "night", "lead_day", "score"]])
    return pd.concat(parts, ignore_index=True)


def relevant_night(sched_event: pd.Series) -> pd.Series:
    ev = sched_event.dt.tz_convert(IST)
    h = ev.dt.hour
    d = ev.dt.date
    prev = (ev - pd.Timedelta(days=1)).dt.date
    return pd.Series(np.where(h >= 20, d, prev), index=sched_event.index)


def add_weather(X: pd.DataFrame, scores: pd.DataFrame, horizon: str) -> pd.DataFrame:
    lead = LEAD_FOR.get(horizon)
    X = X.copy()
    if lead is None:
        return X
    pt = {c: s["forecast_point"] for c, s in corridor()["stations"].items()}
    s = scores[scores["lead_day"] == lead]
    night = relevant_night(X["sched_event"])
    st = s.set_index(["point_id", "night"])["score"]
    keys = list(zip(X["station_code"].map(pt), night))
    X["fog_station"] = st.reindex(keys).to_numpy()
    cmax = s.groupby("night")["score"].max()
    X["fog_corridor"] = cmax.reindex(night.values).to_numpy()
    return X
