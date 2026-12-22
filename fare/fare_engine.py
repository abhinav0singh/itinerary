"""FARE serving core plus its two adapters.

  FareCore            : features -> delay predictions -> paired simulation -> calibration
  FareRiskModel       : model_api.RiskModel for the replay engine (history = HistoryView,
                        corridor stress from stop_events visible strictly before t)
  fare.serving.load_engine : backend adapter (Query -> Prediction), see fare/serving.py

Evidence levels are NOT decided here beyond the gate table (models/<v>/gates.json); the
backend's ladder applies caps from the manifest.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import lightgbm as lgb
import numpy as np
import pandas as pd

from .calibrate import Calibrator
from .config import IST, stations
from .features import CAT_CODES, CAT_GROUP, FEATURES, LIVE_FEATURES
from .history import MIN_RUNS
from .residuals import ResidualPool, dist_band, miss_probability, stress_band

H0_MAX_MIN, H1_MAX_MIN = 720, 72 * 60
MCT = 30.0


def horizon_for(delta_min: float) -> str:
    return "H0" if delta_min <= H0_MAX_MIN else ("H1" if delta_min <= H1_MAX_MIN else "H3")


@dataclass
class LegInput:
    train: str
    station: str
    kind: str                 # 'arr' | 'dep'
    category: str | None
    sched_event: pd.Timestamp  # aware
    sched_min_from_origin: float | None
    stop_idx: int | None
    hist: list[float]
    live_delay: float | None = None
    live_age_min: float | None = None
    hrs_to_target: float | None = None


class StressIndex:
    """Mean corridor-train arrival delay at corridor stations in (t-24h, t), point in time."""

    def __init__(self, stop_events: pd.DataFrame):
        x = stop_events[stop_events["station_code"].isin(stations()) & stop_events["act_arr"].notna()
                        & stop_events["arr_delay_min"].notna()]
        vis = x[["act_arr", "act_dep"]].max(axis=1).dt.tz_convert("UTC")
        d = pd.DataFrame({"station": x["station_code"].values, "vis": vis.values.astype("datetime64[us]"),
                          "delay": x["arr_delay_min"].astype(float).values}).sort_values("vis")
        self._all = (d["vis"].to_numpy(), np.cumsum(d["delay"].to_numpy()))
        self._by = {s: (g["vis"].to_numpy(), np.cumsum(g["delay"].to_numpy())) for s, g in d.groupby("station")}

    @staticmethod
    def _mean(arr, t, t0):
        v, cs = arr
        i1 = np.searchsorted(v, t, side="left")
        i0 = np.searchsorted(v, t0, side="left")
        n = i1 - i0
        if n <= 0:
            return np.nan, 0
        s = cs[i1 - 1] - (cs[i0 - 1] if i0 > 0 else 0.0)
        return float(s / n), int(n)

    def at(self, t: pd.Timestamp, station: str) -> dict:
        tu = np.datetime64(pd.Timestamp(t).tz_convert("UTC").tz_localize(None), "us")
        t0 = tu - np.timedelta64(24, "h")
        sm, sn = self._mean(self._by[station], tu, t0) if station in self._by else (np.nan, 0)
        cm, cn = self._mean(self._all, tu, t0)
        return {"stress_station_24h": sm, "stress_station_n": sn, "stress_corridor_24h": cm, "stress_corridor_n": cn}


class FareCore:
    def __init__(self, model_dir: Path):
        d = Path(model_dir)
        self.dir = d
        self.manifest = json.loads((d / "manifest.json").read_text())
        self.version = self.manifest.get("version") or self.manifest["model_version"]
        self.variants = json.loads((d / "variants.json").read_text())
        self.models = {h: (lgb.Booster(model_file=str(d / f"lgb_{h}.txt")) if v != "med7" else None)
                       for h, v in self.variants.items()}
        meta = json.loads((d / "pool_meta.json").read_text())
        self.edges = meta["stress_edges"]
        self.n_draws = int(meta["n_draws"])
        self.paired = bool(meta.get("paired", True))
        self.pool = ResidualPool(pd.read_parquet(d / "residual_pool.parquet"), self.edges)
        self.cal = {h: Calibrator.from_json(json.loads((d / f"calibration_{h}.json").read_text()))
                    for h in ("H3", "H1", "H0")}
        self.gates = json.loads((d / "gates.json").read_text())

    def _row(self, leg: LegInput, h: str, stress: dict) -> dict:
        ev = leg.sched_event.tz_convert(IST)
        doy = ev.dayofyear
        cg = CAT_GROUP.get(leg.category or "", "other")
        med = float(median(leg.hist)) if len(leg.hist) >= MIN_RUNS else np.nan
        r = {"med7": med, "n_hist": min(len(leg.hist), 7), **stress,
             "doy_sin": np.sin(2 * np.pi * doy / 365.25), "doy_cos": np.cos(2 * np.pi * doy / 365.25),
             "weekday": ev.weekday(), "tod_min": ev.hour * 60 + ev.minute,
             "sched_min_from_origin": leg.sched_min_from_origin if leg.sched_min_from_origin is not None else np.nan,
             "stop_idx": leg.stop_idx if leg.stop_idx is not None else np.nan,
             "cat_code": CAT_CODES[cg], "kind_dep": int(leg.kind == "dep"), "_cg": cg}
        if h == "H0":
            has = leg.live_delay is not None
            r |= {"live_delay": leg.live_delay if has else np.nan,
                  "live_age_min": leg.live_age_min if has else np.nan,
                  "hrs_to_target": leg.hrs_to_target if has and leg.hrs_to_target is not None else np.nan,
                  "has_live": int(has)}
        base = r["live_delay"] if (h == "H0" and r.get("has_live")) else r["med7"]
        if np.isnan(base):
            base = r["stress_station_24h"]
        r["base"] = 0.0 if base is None or np.isnan(base) else float(base)
        return r

    def predict(self, t: pd.Timestamp, h: str, legs: tuple[LegInput, LegInput], slack_min: float,
                stress_fn, seed_key: str) -> dict:
        rows = [self._row(l, h, stress_fn(t, l.station)) for l in legs]
        if any(np.isnan(r["med7"]) for r in rows):
            return {"p_raw": None, "p_cal": None, "legs": [(None, None, None)] * 2, "insufficient": True}
        feats = FEATURES + (LIVE_FEATURES if h == "H0" else []) + ["base"]
        X = pd.DataFrame(rows)
        bst = self.models[h]
        d_hat = X["base"].to_numpy(float) + (bst.predict(X[feats]) if bst is not None else 0.0)
        sb = int(stress_band([X["stress_corridor_24h"].iloc[0]], self.edges)[0])
        keys = [(r["_cg"], sb, int(dist_band([r["sched_min_from_origin"]])[0])) for r in rows]
        seed = int(hashlib.sha256(seed_key.encode()).hexdigest()[:8], 16)
        e = self.pool.draw_pair(np.random.default_rng(seed), h, sb, keys, n=self.n_draws, paired=self.paired)
        p_raw = miss_probability(d_hat[0], d_hat[1], slack_min, e, MCT)
        p_cal = float(self.cal[h]([p_raw])[0])
        ranges = []
        for j in range(2):
            q = np.quantile(d_hat[j] + e[:, j], [0.1, 0.5, 0.9])
            if j == 1:
                q = np.maximum(q, 0.0) if legs[1].kind == "dep" else q
            ranges.append(tuple(round(float(v), 1) for v in q))
        return {"p_raw": p_raw, "p_cal": p_cal, "legs": ranges, "d_hat": d_hat.tolist(), "stress_band": sb,
                "insufficient": False}


class FareRiskModel:
    """Replay adapter implementing fare.model_api.RiskModel."""

    def __init__(self, model_dir, stop_events: pd.DataFrame | None = None):
        if stop_events is None:
            import os
            from .config import PROCESSED
            stop_events = pd.read_parquet(os.environ.get("FARE_STOP_EVENTS", PROCESSED / "stop_events.parquet"))
        self.core = FareCore(Path(model_dir))
        self.version = self.core.version
        self.stress = StressIndex(stop_events)
        so = pd.read_parquet(Path(model_dir) / "sched_offsets.parquet")
        self.offsets = {(r.era, r.train_number, r.station_code): r.sched_min for r in so.itertuples()}
        cat = stop_events.drop_duplicates("train_number").set_index("train_number")["category"]
        self.category = cat.to_dict()
        seq = stop_events.drop_duplicates(["train_number", "station_code"])
        self.seq = {(r.train_number, r.station_code): int(r.seq) for r in seq.itertuples()}

    def evaluate(self, ctx):
        from .model_api import LegRange, RiskOutput, band_for
        j = ctx.journey
        S = j.change_station
        h = horizon_for(ctx.delta_min)
        era = "ntes" if (j.service_date.year, j.service_date.month) >= (2026, 10) else "kaggle"
        k2 = "dep" if j.label_quality == "exact" else "arr"
        warnings = ["cancellation_not_modelled"] + (["approximate_departure_label"] if j.label_quality != "exact" else [])
        legs = []
        used_live = False
        used = ["history", "stress"]
        for i, (leg, kind, sched) in enumerate(((j.leg1, "arr", j.sched_arr_change), (j.leg2, k2, j.sched_dep_change))):
            hist = ctx.history.last_n_delays(leg.train_number, S, kind, 7)
            li = LegInput(leg.train_number, S, kind, self.category.get(leg.train_number), pd.Timestamp(sched),
                          self.offsets.get((era, leg.train_number, S)), self.seq.get((leg.train_number, S)), hist)
            live = ctx.live[i] if ctx.live else None
            if h == "H0" and live is not None and live.fresh:
                a = self.offsets.get((era, leg.train_number, live.station_code))
                b = self.offsets.get((era, leg.train_number, S))
                if a is not None and b is not None and b > a:
                    li.live_delay, li.live_age_min, li.hrs_to_target = float(live.delay_min), float(live.age_min), (b - a) / 60
                    used_live = True
                    used.append(f"leg{i + 1}_live")
            legs.append(li)
        out = self.core.predict(pd.Timestamp(ctx.t), h, tuple(legs), j.sched_slack_min,
                                lambda t, s: self.stress.at(t, s), f"{j.pair_id}|{j.service_date}|{ctx.t.isoformat()}")
        if out["insufficient"]:
            warnings.append("insufficient_history")
            return RiskOutput(h, False, False, "facts", None, None,
                              (LegRange(None, None, None), LegRange(None, None, None)), self.version,
                              p_internal=None, warnings=tuple(warnings))
        if h == "H0" and not used_live:
            warnings.append("live_unavailable_same_day_model_without_live")
        level = self.core.gates[h]["evidence_level"]
        if j.label_quality != "exact" and level == "probability":
            level = "band"
        p = out["p_cal"]
        lr = tuple(LegRange(*r) for r in out["legs"])
        return RiskOutput(h, used_live, False, level, round(p, 4) if level == "probability" else None,
                          band_for(p) if level != "facts" else None, lr, self.version, p_internal=p,
                          warnings=tuple(warnings), inputs_used=tuple(used))
