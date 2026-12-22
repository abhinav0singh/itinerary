"""Baseline engine serving object: implements model_api.RiskModel.

Loads models/<version>/ (see docs/model_artifact.md). Used by the replay engine
(history = HistoryView) and the risk Lambda (history = SnapshotHistory).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from .baseline import B1_FEATURES, B1L_FEATURES, Logistic
from .model_api import EvalContext, LegRange, RiskOutput, band_for
from .history import MIN_RUNS

H0_MAX_MIN, H1_MAX_MIN = 720, 72 * 60
LIVE_MAX_HRS = 12.0


def horizon_for(delta_min: float) -> str:
    return "H0" if delta_min <= H0_MAX_MIN else ("H1" if delta_min <= H1_MAX_MIN else "H3")


class SnapshotHistory:
    """Serving-time history from models/<v>/history_last7.parquet (NTES config).

    Same interface as model_api.HistoryView.last_n_delays; filters by visibility < t.
    """

    def __init__(self, df: pd.DataFrame, t):
        self._t = pd.Timestamp(t).tz_convert("UTC")
        self._df = df

    def last_n_delays(self, train_number: str, station_code: str, kind: str = "arr", n: int = 7) -> list[float]:
        d = self._df
        m = (d["train_number"] == train_number) & (d["station_code"] == station_code) & (d["kind"] == kind) \
            & (d["visible_at"] < self._t)
        return d.loc[m].sort_values("start_date")["delay"].tolist()[-n:]


@dataclass
class BaselineEngine:
    model_dir: Path
    version: str = field(init=False)

    def __post_init__(self):
        p = Path(self.model_dir)
        man = json.loads((p / "manifest.json").read_text())
        self.version = man["model_version"]
        self.b1 = Logistic.from_json(json.loads((p / "b1.json").read_text()))
        self.b1l = Logistic.from_json(json.loads((p / "b1l.json").read_text()))
        self.ranges = json.loads((p / "ranges.json").read_text())
        self.levels = json.loads((p / "evidence.json").read_text())
        so = pd.read_parquet(p / "sched_offsets.parquet")
        self.offsets = {(r.era, r.train_number, r.station_code): r.sched_min for r in so.itertuples()}

    def _hrs_to_change(self, era, train, station, change) -> float | None:
        a = self.offsets.get((era, train, station))
        b = self.offsets.get((era, train, change))
        if a is None or b is None or b <= a:
            return None
        return (b - a) / 60.0

    def evaluate(self, ctx: EvalContext) -> RiskOutput:
        j = ctx.journey
        S = j.change_station
        h = horizon_for(ctx.delta_min)
        era = "ntes" if j.service_date.year >= 2026 and j.service_date.month >= 10 else "kaggle"
        warnings: list[str] = ["cancellation_not_modelled"]
        if j.label_quality != "exact":
            warnings.append("approximate_departure_label")
        k2 = "dep" if j.label_quality == "exact" else "arr"
        h1 = ctx.history.last_n_delays(j.leg1.train_number, S, "arr", 7)
        h2 = ctx.history.last_n_delays(j.leg2.train_number, S, k2, 7)
        if len(h1) < MIN_RUNS or len(h2) < MIN_RUNS:
            warnings.append("insufficient_history")
            return RiskOutput(h, False, False, "facts", None, None,
                              (LegRange(None, None, None), LegRange(None, None, None)), self.version,
                              p_internal=None, warnings=tuple(warnings))
        m1, m2 = float(median(h1)), float(median(h2))
        x = {"sched_slack_run_min": j.sched_slack_min, "l1_med7": m1, "l2_med7": m2}
        used_live, key = False, h
        live1 = ctx.live[0] if ctx.live else None
        d1_center = m1
        if h == "H0" and live1 is not None and live1.fresh:
            hrs = self._hrs_to_change(era, j.leg1.train_number, live1.station_code, S)
            if hrs is not None and 0 < hrs <= LIVE_MAX_HRS:
                x |= {"live_delay": float(live1.delay_min), "hrs_to_change": hrs,
                      "live_x_hrs": float(live1.delay_min) * hrs}
                used_live, key = True, "H0_live"
                d1_center = float(live1.delay_min)
        if h == "H0" and not used_live:
            warnings.append("live_unavailable_same_day_model_without_live")
        X = pd.DataFrame([x])
        p = float((self.b1l if used_live else self.b1).predict(X)[0])
        level = self.levels.get(key, "facts")
        if j.label_quality != "exact" and level == "probability":
            level = "band"   # A2
        r1 = self.ranges["l1_arr"]
        r2 = self.ranges[f"l2_{'exact' if j.label_quality == 'exact' else 'approximate'}"]
        legs = (LegRange(round(d1_center + r1["q10"], 1), round(d1_center + r1["q50"], 1), round(d1_center + r1["q90"], 1)),
                LegRange(round(m2 + r2["q10"], 1), round(m2 + r2["q50"], 1), round(m2 + r2["q90"], 1)))
        return RiskOutput(h, used_live, False, level,
                          round(p, 4) if level == "probability" else None,
                          band_for(p) if level != "facts" else None,
                          legs, self.version, p_internal=p, warnings=tuple(warnings),
                          inputs_used=("history",) + (("leg1_live",) if used_live else ()))
