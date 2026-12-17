"""Load Phase-1 tables into replay inputs.

stop_events: the Phase-1 contract table (pandas DataFrame, any source format).
population:  eval/population.parquet (pair_id, station, leg1_train, leg2_train,
             sched_slack_min, label_quality). Column names are checked, not guessed:
             a mismatch raises with the columns found (CLAUDE.md rule 7).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Iterable, Iterator, Mapping, Sequence

from .model_api import Journey, Leg, StopEvent

STOP_COLS = ("train_number", "start_date", "seq", "station_code", "sched_arr", "sched_dep", "act_arr", "act_dep")
POP_COLS = ("pair_id", "station", "leg1_train", "leg2_train", "label_quality")
SLACK_MIN, SLACK_MAX = 30, 240

# Corridor order, Delhi end first, as listed in the V4.1 Phase-1 corridor definition
# (New Delhi, Kanpur, Lucknow, Prayagraj, Varanasi, Pt DD Upadhyaya, Patna). Lucknow's two
# stations share a rank. Used only to tell forward journeys from ones that double back.
CORRIDOR_RANK = {"NDLS": 0, "CNB": 1, "LKO": 2, "LJN": 2, "PRYJ": 3, "BSB": 4, "DDU": 5, "PNBE": 6}


def direction(board: str, change: str, alight: str) -> str:
    """'forward' if board -> change -> alight moves one way along the corridor,
    'backtrack' if leg 2 heads back the way leg 1 came, 'unknown' off the ranked stations."""
    r = [CORRIDOR_RANK.get(x) for x in (board, change, alight)]
    if None in r:
        return "unknown"
    return "forward" if (r[0] < r[1] < r[2]) or (r[0] > r[1] > r[2]) else "backtrack"


def _ts(v) -> datetime | None:
    if v is None:
        return None
    try:
        import pandas as pd
        if pd.isna(v):
            return None
        v = pd.Timestamp(v).to_pydatetime()
    except ImportError:  # pragma: no cover
        pass
    if v.tzinfo is None:
        raise ValueError(f"naive timestamp in stop_events: {v!r} (contract requires tz-aware IST)")
    return v


def _d(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _check_cols(found: Iterable[str], need: Sequence[str], table: str):
    missing = [c for c in need if c not in set(found)]
    if missing:
        raise KeyError(f"{table}: missing columns {missing}; found {sorted(found)}")


def _flag(v):
    try:
        import pandas as pd
        if v is None or pd.isna(v):
            return None
    except ImportError:  # pragma: no cover
        if v is None:
            return None
    return bool(v)


def _reported(r) -> bool | None:
    """'reported', or the data thread's split arr_reported/dep_reported: False if either is False."""
    if "reported" in r:
        return _flag(r["reported"])
    flags = [f for f in (_flag(r.get("arr_reported")), _flag(r.get("dep_reported"))) if f is not None]
    if not flags:
        return None
    return all(flags)


def _num(v):
    try:
        import pandas as pd
        return None if v is None or pd.isna(v) else float(v)
    except ImportError:  # pragma: no cover
        return None if v is None else float(v)


def stop_events_from_df(df) -> list[StopEvent]:
    _check_cols(df.columns, STOP_COLS, "stop_events")
    out = []
    for r in df.to_dict("records"):
        out.append(StopEvent(
            train_number=str(r["train_number"]).zfill(5), start_date=_d(r["start_date"]), seq=int(r["seq"]),
            station_code=str(r["station_code"]), sched_arr=_ts(r.get("sched_arr")), sched_dep=_ts(r.get("sched_dep")),
            act_arr=_ts(r.get("act_arr")), act_dep=_ts(r.get("act_dep")),
            arr_delay_min=_num(r.get("arr_delay_min")), dep_delay_min=_num(r.get("dep_delay_min")),
            reported=_reported(r),
            source=str(r.get("source", "unknown")), category=r.get("category") or None))
    return out


class RunIndex:
    """Stop events grouped by run (train_number, start_date), seq-ordered."""

    def __init__(self, rows: Iterable[StopEvent]):
        runs: dict[tuple[str, date], list[StopEvent]] = defaultdict(list)
        for r in rows:
            runs[r.run_key].append(r)
        for v in runs.values():
            v.sort(key=lambda s: s.seq)
        self.runs = dict(runs)

    def all_rows(self) -> list[StopEvent]:
        return [s for v in self.runs.values() for s in v]

    def run(self, train: str, start: date) -> list[StopEvent] | None:
        return self.runs.get((train, start))

    def runs_of(self, train: str) -> list[tuple[str, date]]:
        return sorted(k for k in self.runs if k[0] == train)


def _stop_at(stops: Sequence[StopEvent], station: str) -> StopEvent | None:
    return next((s for s in stops if s.station_code == station), None)


def build_journey(pop_row: Mapping, leg2_start: date, idx: RunIndex) -> Journey | None:
    """Pair one population row with the leg-2 run starting on ``leg2_start`` and the leg-1 run
    (started that day or up to 2 days earlier) whose scheduled arrival gives 30-240 min slack."""
    st, t1, t2 = str(pop_row["station"]), str(pop_row["leg1_train"]).zfill(5), str(pop_row["leg2_train"]).zfill(5)
    run2 = idx.run(t2, leg2_start)
    if not run2:
        return None
    s2 = _stop_at(run2, st)
    if s2 is None or s2.sched_dep is None:
        return None
    for back in (0, 1, 2):
        run1 = idx.run(t1, leg2_start - timedelta(days=back))
        if not run1:
            continue
        s1 = _stop_at(run1, st)
        if s1 is None or s1.sched_arr is None:
            continue
        slack = (s2.sched_dep - s1.sched_arr).total_seconds() / 60
        if SLACK_MIN <= slack <= SLACK_MAX:
            # board/alight at the population's corridor stations when given, else origin/terminus
            c1 = [s.station_code for s in run1 if s.seq < s1.seq]
            c2 = [s.station_code for s in run2 if s.seq > s2.seq]
            b = [x for x in str(pop_row.get("leg1_boardings") or "").split(",") if x in c1]
            d = [x for x in str(pop_row.get("leg2_destinations") or "").split(",") if x in c2]
            # prefer a forward board/alight combination; among those the farthest board and alight
            combos = [(x, y) for x in b for y in d if direction(x, st, y) == "forward"]
            if combos:
                board = min((x for x, _ in combos), key=c1.index)
                alight = max((y for x_, y in combos if x_ == board), key=c2.index)
            else:
                board = min(b, key=c1.index) if b else run1[0].station_code
                alight = max(d, key=c2.index) if d else run2[-1].station_code
            return Journey(pair_id=str(pop_row["pair_id"]), service_date=leg2_start, change_station=st,
                           leg1=Leg(t1, s1.start_date, board, st),
                           leg2=Leg(t2, leg2_start, st, alight),
                           sched_arr_change=s1.sched_arr, sched_dep_change=s2.sched_dep,
                           label_quality=str(pop_row["label_quality"]))
    return None


def journeys_from_population(pop_df, idx: RunIndex, start: date, end: date) -> Iterator[Journey]:
    _check_cols(pop_df.columns, POP_COLS, "population")
    for row in pop_df.to_dict("records"):
        t2 = str(row["leg2_train"]).zfill(5)
        for _, d in idx.runs_of(t2):
            if start <= d <= end:
                j = build_journey(row, d, idx)
                if j is not None:
                    yield j
