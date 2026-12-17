"""Per-container dependencies for risk evaluation (timetable, model, caches)."""

from __future__ import annotations

from datetime import datetime

from fogcommon import engine as engine_mod
from fogcommon import timetable as tt_mod
from fogcommon.config import Config
from fogcommon.feeds import Feeds
from fogcommon.forecast import ForecastStore, serving
from fogcommon.livestore import LiveStore
from fogcommon.riskcore import Deps


def deps(cfg: Config, now: datetime) -> Deps:
    manifest, eng = engine_mod.load(cfg.bucket, cfg.model_version)
    tt = tt_mod.load(cfg.table_timetable)
    fc_feed = Feeds(cfg.table_ledger).get("forecast")
    return Deps(
        timetable=tt,
        manifest=manifest,
        engine=eng,
        live=LiveStore(cfg.table_live),
        forecast_store=ForecastStore(cfg.table_forecast),
        forecast=serving(fc_feed, now),
    )
