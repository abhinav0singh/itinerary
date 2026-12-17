"""Frozen journey population (V4.1 A9), defined from the timetable alone.

A pair (leg1, leg2) at change station S is eligible when:
  * leg1 has a scheduled arrival at S (S is not leg1's origin);
  * leg2 has a scheduled departure at S (S is not leg2's destination);
  * leg1 != leg2, both trains verified in the timetable;
  * scheduled slack = (leg2 dep time-of-day - leg1 arr time-of-day) mod 1440 in [30, 240]
    (crossing midnight where needed);
  * direction: leg1 calls at some corridor station B before S, leg2 calls at some corridor
    station D after S, D != B, and D is not one of leg1's stops before S (no doubling back).
label_quality: exact if S is leg2's origin, else approximate.
No outcome is read here.
"""
from __future__ import annotations

import hashlib

import pandas as pd

from .config import SLACK_MAX, SLACK_MIN, change_stations, stations

POP_COLUMNS = ["pair_id", "station", "leg1_train", "leg2_train", "sched_arr_min_leg1",
               "sched_dep_min_leg2", "sched_slack_min", "label_quality",
               "leg1_boardings", "leg2_destinations", "timetable_version"]


def build_population(stops: pd.DataFrame, trains: pd.DataFrame) -> pd.DataFrame:
    ok = set(trains.loc[trains["verified"], "train_number"])
    st = stops[stops["train_number"].isin(ok)]
    corr = set(stations())
    route = {t: g.sort_values("seq") for t, g in st.groupby("train_number")}
    rows = []
    for S in change_stations():
        at = st[st["station_code"] == S]
        arr = at[at["sched_arr_min"].notna()]
        dep = at[at["sched_dep_min"].notna()]
        for _, a in arr.iterrows():
            r1 = route[a["train_number"]]
            before = [c for c in r1.loc[r1["seq"] < a["seq"], "station_code"] if c in corr]
            if not before:
                continue
            for _, d in dep.iterrows():
                if d["train_number"] == a["train_number"]:
                    continue
                slack = (int(d["sched_dep_min"]) - int(a["sched_arr_min"])) % 1440
                if not (SLACK_MIN <= slack <= SLACK_MAX):
                    continue
                r2 = route[d["train_number"]]
                after = [c for c in r2.loc[r2["seq"] > d["seq"], "station_code"] if c in corr]
                dests = [c for c in after if c not in before]
                if not dests:
                    continue
                rows.append({
                    "station": S, "leg1_train": a["train_number"], "leg2_train": d["train_number"],
                    "sched_arr_min_leg1": int(a["sched_arr_min"]), "sched_dep_min_leg2": int(d["sched_dep_min"]),
                    "sched_slack_min": int(slack),
                    "label_quality": "exact" if bool(d["is_origin"]) else "approximate",
                    "leg1_boardings": ",".join(before), "leg2_destinations": ",".join(dests),
                    "timetable_version": a["timetable_version"],
                })
    pop = pd.DataFrame(rows).sort_values(["station", "leg1_train", "leg2_train"]).reset_index(drop=True)
    pop.insert(0, "pair_id", [f"{r.station}-{r.leg1_train}-{r.leg2_train}" for r in pop.itertuples()])
    assert pop["pair_id"].is_unique
    return pop[POP_COLUMNS]


def population_sha256(path) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pair_direction(pop: pd.DataFrame) -> pd.Series:
    """Per pair: 'forward' if some boarding station of leg 1 and some destination of leg 2
    give a one-way board -> change -> alight trip along the corridor order (fare.replay_io),
    'backtrack' if every such trip doubles back, 'unknown' if no station is ranked.
    An annotation only: the frozen population is never filtered or extended (V4.1 A1)."""
    from .replay_io import direction

    def one(r) -> str:
        ds = {direction(b, r["station"], d)
              for b in str(r["leg1_boardings"]).split(",") for d in str(r["leg2_destinations"]).split(",")}
        if "forward" in ds:
            return "forward"
        return "backtrack" if "backtrack" in ds else "unknown"

    return pop.apply(one, axis=1).rename("direction")
