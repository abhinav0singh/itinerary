"""Pair-days: the frozen population joined to observed runs (V4 `pairs` table).

For each population pair and each leg-2 run calling at S, the leg-1 run is the one whose
scheduled arrival at S (in that run's own schedule) is the latest one at least 30 and at
most 240 minutes before leg 2's scheduled departure.

Outcome columns (`missed`, actual times) are only computed for rows outside the protected
windows unless the eval-freeze tag exists (fare.guard).
"""
from __future__ import annotations

import pandas as pd

from .config import MCT_MIN, SLACK_MAX, SLACK_MIN, window
from .guard import protected_mask, require_freeze

USABLE_STATUS = ("completed",)


def split_of(d) -> str:
    for name in ("test", "holdout_2026", "calibration", "residual_fold_1", "residual_fold_2", "training"):
        a, b = window(name)
        if a <= d <= b:
            return name
    return "other"


def build_pair_days(pop: pd.DataFrame, se: pd.DataFrame, include_protected_outcomes: bool = False) -> pd.DataFrame:
    if include_protected_outcomes:
        require_freeze()
    se = se[se["status"].isin(USABLE_STATUS) & se["station_code"].isin(pop["station"].unique())]
    l2 = se[se["sched_dep"].notna()][["source", "train_number", "start_date", "station_code", "seq",
                                      "sched_arr", "sched_dep", "act_arr", "act_dep", "arr_delay_min",
                                      "dep_delay_min", "dep_reported", "arr_reported"]]
    l1 = se[se["sched_arr"].notna()][["source", "train_number", "start_date", "station_code",
                                      "sched_arr", "act_arr", "arr_delay_min", "arr_reported"]]
    a = pop.merge(l2.add_prefix("l2_"), left_on=["station", "leg2_train"],
                  right_on=["l2_station_code", "l2_train_number"])
    a["key_t"] = (a["l2_sched_dep"] - pd.Timedelta(minutes=SLACK_MIN)).dt.tz_convert("UTC")
    b = pop[["pair_id", "station", "leg1_train"]].merge(
        l1.add_prefix("l1_"), left_on=["station", "leg1_train"], right_on=["l1_station_code", "l1_train_number"])
    b["key_t"] = b["l1_sched_arr"].dt.tz_convert("UTC")
    a = a.sort_values("key_t")
    b = b.sort_values("key_t")
    a["src"] = a["l2_source"]
    b["src"] = b["l1_source"]
    m = pd.merge_asof(a, b.drop(columns=["station", "leg1_train"]), on="key_t", by=["pair_id", "src"],
                      direction="backward", tolerance=pd.Timedelta(minutes=SLACK_MAX - SLACK_MIN))
    m = m[m["l1_start_date"].notna()].copy()
    m["sched_slack_run_min"] = ((m["l2_sched_dep"] - m["l1_sched_arr"]).dt.total_seconds() / 60).round().astype(int)
    m = m[(m["sched_slack_run_min"] >= SLACK_MIN) & (m["sched_slack_run_min"] <= SLACK_MAX)]
    m["service_date"] = m["l2_start_date"]
    m["split"] = m["service_date"].map(split_of)
    m["leg2_originates_in_run"] = m["l2_sched_arr"].isna()
    m["label_quality_run"] = m.apply(
        lambda r: "exact" if (r["label_quality"] == "exact" and r["leg2_originates_in_run"]) else "approximate", axis=1)
    m["slack_drift_min"] = m["sched_slack_run_min"] - m["sched_slack_min"]
    # label availability needs only presence of actual times, not their values
    t2_present = m["l2_act_dep"].notna().where(m["label_quality_run"] == "exact", m["l2_arr_delay_min"].notna())
    m["labelled"] = m["l1_act_arr"].notna() & t2_present
    prot = protected_mask(m["service_date"])
    m["protected"] = prot
    # outcomes
    t2 = m["l2_act_dep"].where(m["label_quality_run"] == "exact",
                               m["l2_sched_dep"] + pd.to_timedelta(m["l2_arr_delay_min"].astype("float").clip(lower=0), unit="m"))
    missed = (m["l1_act_arr"] + pd.Timedelta(minutes=MCT_MIN) > t2).astype("boolean")
    missed[~m["labelled"]] = pd.NA
    if not include_protected_outcomes:
        missed[prot] = pd.NA
        for c in ("l1_act_arr", "l1_arr_delay_min", "l2_act_arr", "l2_act_dep", "l2_arr_delay_min",
                  "l2_dep_delay_min", "l1_arr_reported", "l2_arr_reported", "l2_dep_reported"):
            m[c] = m[c].astype("object")
            m.loc[prot, c] = None
    m["missed"] = missed
    m = m.rename(columns={"l2_source": "source"})
    cols = ["pair_id", "service_date", "source", "split", "protected", "station", "leg1_train", "leg2_train",
            "l1_start_date", "l2_start_date", "l1_sched_arr", "l2_sched_dep", "sched_slack_min",
            "sched_slack_run_min", "slack_drift_min", "label_quality", "label_quality_run", "labelled",
            "l1_act_arr", "l1_arr_delay_min", "l2_act_dep", "l2_dep_delay_min", "l2_arr_delay_min", "missed"]
    out = m[cols].sort_values(["pair_id", "service_date"]).reset_index(drop=True)
    assert not out.duplicated(["pair_id", "service_date", "source"]).any()
    return out
