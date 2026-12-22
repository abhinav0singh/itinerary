"""Model adapters for FM-ARI experiments.

DevFareRiskModel is fare.fare_engine.FareRiskModel with one change: its corridor-stress
history must be an explicit development-only table. It never falls back to
FARE_STOP_EVENTS or data/processed/stop_events.parquet (the unrestricted file).

  DevFareRiskModel(model_dir)                    reads the path in $ARI_DEV_STOP_EVENTS, after
                                                 proving from the parquet footer that it holds
                                                 no run starting after 2026-01-15
  DevFareRiskModel(model_dir, stop_events=df)    checks df's start_date itself
"""
from __future__ import annotations

import os

import pandas as pd

from eval.ari.isolation import DEV_CUTOFF, IsolationError, check_dev_only_file
from fare.fare_engine import FareRiskModel

ENV = "ARI_DEV_STOP_EVENTS"


def _check_df(df: pd.DataFrame) -> pd.DataFrame:
    if "start_date" not in df.columns:
        raise IsolationError("stress history has no start_date column")
    mx = pd.to_datetime(df["start_date"]).dt.date.max()
    if mx is None or mx > DEV_CUTOFF:
        raise IsolationError(f"stress history holds runs starting {mx} > {DEV_CUTOFF}")
    return df


class DevFareRiskModel(FareRiskModel):
    def __init__(self, model_dir, stop_events: pd.DataFrame | None = None):
        if stop_events is None:
            path = os.environ.get(ENV)
            if not path:
                raise IsolationError(f"{ENV} is not set; DevFareRiskModel never falls back to the unrestricted table")
            check_dev_only_file(path)
            stop_events = pd.read_parquet(path)
        super().__init__(model_dir, stop_events=_check_df(stop_events))
