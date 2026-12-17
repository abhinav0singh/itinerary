"""Replay reference model: a transparent PLACEHOLDER so the replay engine and its
alert metrics run before FARE and the baselines exist.

It is not FARE and not baseline B1. Its numbers must never appear in the writeup.
It uses only what EvalContext exposes: last-7-run medians from the point-in-time
history view, persistence of a fresh live delay, and an optional fog_risk value
in the forecast snapshot.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median

from .model_api import EvalContext, LegRange, RiskOutput, MCT_MIN, band_for

Z90 = 1.2816


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


@dataclass
class ReferenceModel:
    version: str = "replay-reference-v0"
    ladder: str = "probability"   # or "band" to exercise band-only alerting

    def evaluate(self, ctx: EvalContext) -> RiskOutput:
        j = ctx.journey
        delta = ctx.delta_min
        horizon = "H0" if delta <= 720 else ("H1" if delta <= 72 * 60 else "H3")
        warnings: list[str] = ["placeholder_model"]

        hist1 = ctx.history.last_n_delays(j.leg1.train_number, j.change_station, "arr")
        kind2 = "dep" if j.label_quality == "exact" else "arr"
        hist2 = ctx.history.last_n_delays(j.leg2.train_number, j.change_station, kind2)
        d1 = median(hist1) if hist1 else 0.0
        d2 = max(0.0, median(hist2)) if hist2 else 0.0
        if not hist1 or not hist2:
            warnings.append("no_history_for_leg")

        live1, live2 = ctx.live
        used_live = False
        if horizon == "H0":
            if live1 is not None and live1.fresh:
                d1, used_live = live1.delay_min, True
            if live2 is not None and live2.fresh:
                d2, used_live = max(0.0, live2.delay_min), True
            if not used_live:
                warnings.append("live_unavailable_same_day_uses_H1")
            # a stale reading still bounds the delay from below
            if live1 is not None and not live1.fresh:
                d1 = max(d1, live1.delay_min)
                warnings.append("live_stale")

        fog = 0.0
        used_forecast = False
        if ctx.forecast is not None and horizon in ("H0", "H1"):
            vals = [v.get("fog_risk") for pt in ctx.forecast.values.values() for v in pt.values()
                    if isinstance(v, dict) and v.get("fog_risk") is not None]
            if vals:
                fog, used_forecast = max(vals), True

        if used_live:
            sigma = 20.0 + 50.0 * min(delta, 720.0) / 720.0
        else:
            sigma = 75.0 if horizon == "H1" else 90.0
        if not used_live:
            d1 += 30.0 * fog
        sigma *= 1.0 + 0.5 * fog

        margin = j.sched_slack_min - MCT_MIN - d1 + d2
        p = min(max(_phi(-margin / sigma), 0.0), 1.0)
        s_leg = sigma / math.sqrt(2)
        legs = (LegRange(round(d1 - Z90 * s_leg, 1), round(d1, 1), round(d1 + Z90 * s_leg, 1)),
                LegRange(round(max(0.0, d2 - Z90 * s_leg), 1), round(d2, 1), round(d2 + Z90 * s_leg, 1)))
        if self.ladder == "probability":
            return RiskOutput(horizon, used_live, used_forecast, "probability", round(p, 4), band_for(p), legs,
                              self.version, p_internal=p, warnings=tuple(warnings))
        return RiskOutput(horizon, used_live, used_forecast, "band", None, band_for(p), legs, self.version,
                          p_internal=p, warnings=tuple(warnings))
