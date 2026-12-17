"""Backend adapter: load_engine(manifest, model_dir) -> Engine with predict(Query) -> Prediction.

Serving-time inputs the backend does not send are read from the model directory:
  history_last7.parquet  : last-7 delays per (train, station, kind) from the NTES config
  sched_offsets.parquet  : scheduled minutes from origin (era 'ntes') and stop index
  stress_snapshot.json   : corridor stress from the latest NTES data, with its as_of time;
                           used only when as_of is within 48 h of t, else treated as missing
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .fare_engine import FareCore, LegInput, horizon_for
from .serving_api import LegPrediction, ModelUnavailable, Prediction, Query

STRESS_MAX_AGE_H = 48


class FareServingEngine:
    def __init__(self, manifest: dict, model_dir: str):
        d = Path(model_dir)
        try:
            self.core = FareCore(d)
            self.hist = pd.read_parquet(d / "history_last7.parquet")
            so = pd.read_parquet(d / "sched_offsets.parquet")
            so = so[so["era"] == "ntes"]
            self.offsets = {(r.train_number, r.station_code): r.sched_min for r in so.itertuples()}
            st = pd.read_parquet(d / "timetable_stops.parquet")
            self.seq = {(r.train_number, r.station_code): int(r.seq) for r in st.itertuples()}
            self.stress = json.loads((d / "stress_snapshot.json").read_text())
        except Exception as e:  # noqa: BLE001
            raise ModelUnavailable(f"fare model files invalid: {type(e).__name__}: {e}")
        self.version = manifest.get("version", self.core.version)
        self.pairs = set(manifest.get("pairs") or [])

    def _hist(self, train, station, kind, t) -> list[float]:
        h = self.hist
        m = (h["train_number"] == train) & (h["station_code"] == station) & (h["kind"] == kind) \
            & (h["visible_at"] < pd.Timestamp(t).tz_convert("UTC"))
        return h.loc[m].sort_values("start_date")["delay"].tolist()[-7:]

    def _stress(self, t, station) -> dict:
        as_of = pd.Timestamp(self.stress["as_of"])
        age_h = (pd.Timestamp(t) - as_of).total_seconds() / 3600
        if age_h < 0 or age_h > STRESS_MAX_AGE_H:
            return {"stress_station_24h": np.nan, "stress_station_n": 0,
                    "stress_corridor_24h": np.nan, "stress_corridor_n": 0}
        s = self.stress["by_station"].get(station, {"mean": None, "n": 0})
        c = self.stress["corridor"]
        return {"stress_station_24h": np.nan if s["mean"] is None else s["mean"], "stress_station_n": s["n"],
                "stress_corridor_24h": np.nan if c["mean"] is None else c["mean"], "stress_corridor_n": c["n"]}

    def predict(self, q: Query) -> Prediction:
        legs = []
        used_live = False
        notes = []
        h = q.horizon if q.horizon in ("H0", "H1", "H3") else horizon_for(
            (q.legs[1].scheduled - q.t).total_seconds() / 60)
        for lq in q.legs:
            kind = "arr" if lq.event == "arrival" else ("dep" if lq.origin_is_at else "arr")
            li = LegInput(lq.train, lq.at, kind, lq.category, pd.Timestamp(lq.scheduled),
                          self.offsets.get((lq.train, lq.at)), self.seq.get((lq.train, lq.at)),
                          self._hist(lq.train, lq.at, kind, q.t))
            lv = lq.live
            if h == "H0" and lv is not None and lv.fresh and getattr(lv, "hrs_to_change", None) is not None:
                li.live_delay, li.live_age_min, li.hrs_to_target = float(lv.delay_min), float(lv.age_min), float(lv.hrs_to_change)
                used_live = True
            legs.append(li)
        out = self.core.predict(pd.Timestamp(q.t), h, tuple(legs), float(q.slack_min), self._stress,
                                f"{q.pair_id}|{q.t.isoformat()}")
        pair_known = (not self.pairs) or (q.pair_id in self.pairs)
        if out["insufficient"]:
            return Prediction(None, [LegPrediction(None, None, None)] * 2, "primary", pair_known=False,
                              used_live=False, notes=["insufficient_history"])
        if np.isnan(self._stress(q.t, q.legs[0].at)["stress_corridor_24h"]):
            notes.append("corridor_stress_unavailable")
        return Prediction(p_miss=out["p_cal"], legs=[LegPrediction(*r) for r in out["legs"]],
                          variant="primary" if h != "H0" or used_live else "h1_sameday",
                          pair_known=pair_known, used_live=used_live, notes=notes)


def load_engine(manifest: dict, model_dir: str) -> FareServingEngine:
    return FareServingEngine(manifest, model_dir)
