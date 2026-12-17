"""Build data/processed/timetable_{stops,trains}.parquet and reports/timetable.json."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd  # noqa: E402

from fare.config import PROCESSED, ROOT  # noqa: E402
from fare.timetable import build_timetable  # noqa: E402

se = pd.read_parquet(PROCESSED / "stop_events.parquet")
stops, trains = build_timetable(se)
stops.to_parquet(PROCESSED / "timetable_stops.parquet", index=False)
trains.to_parquet(PROCESSED / "timetable_trains.parquet", index=False)
rep = {"timetable_version": stops["timetable_version"].iloc[0], "trains": int(len(trains)),
       "verified": int(trains["verified"].sum()), "stops": int(len(stops)),
       "day_offset_heuristic_disagreements": int((stops["day_offset"] != stops["day_offset_heuristic"]).sum())}
(ROOT / "reports" / "timetable.json").write_text(json.dumps(rep, indent=2))
print(rep)
