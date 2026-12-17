"""weather_obs from GHCNh PSV files + E4 time-zone check.

Writes data/processed/weather_obs.parquet and reports/e4_ghcnh_timezone.json.
Documentation statement (ghcnh_DOCUMENTATION.pdf): observation date-time is in UTC.
E4 pass rule: hours with visibility < 1 km peak between 02:00 and 09:00 IST after conversion.
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd  # noqa: E402

from fare.config import IST, PROCESSED, ROOT  # noqa: E402

RAW = ROOT / "data" / "raw" / "ghcnh"
COLS = ["STATION", "DATE", "visibility", "visibility_Quality_Code", "temperature", "dew_point_temperature",
        "relative_humidity", "wind_speed"]


def main() -> None:
    parts = []
    for f in sorted(glob.glob(str(RAW / "GHCNh_*.psv"))):
        d = pd.read_csv(f, sep="|", usecols=lambda c: c in COLS, low_memory=False)
        parts.append(d)
    w = pd.concat(parts, ignore_index=True).rename(columns={"STATION": "ghcnh_id"})
    w["obs_time_utc"] = pd.to_datetime(w["DATE"]).dt.tz_localize("UTC")
    w["obs_time_ist"] = w["obs_time_utc"].dt.tz_convert(IST)
    w["visibility_km"] = pd.to_numeric(w["visibility"], errors="coerce")
    w = w.drop(columns=["DATE", "visibility"]).drop_duplicates(["ghcnh_id", "obs_time_utc"])
    w.to_parquet(PROCESSED / "weather_obs.parquet", index=False)
    fog = w[w["visibility_km"] < 1.0]
    by_hour = fog["obs_time_ist"].dt.hour.value_counts().sort_index()
    share_02_09 = float(by_hour.loc[2:9].sum() / by_hour.sum())
    peak = int(by_hour.idxmax())
    res = {"documentation_statement": "GHCNh documentation: date-time in Coordinated Universal Time (UTC)",
           "fog_obs": int(len(fog)), "fog_hour_counts_ist": {int(k): int(v) for k, v in by_hour.items()},
           "peak_hour_ist": peak, "share_02_09_ist": share_02_09, "pass": 2 <= peak <= 9,
           "visibility_units_note": "visibility in km per GHCNh documentation"}
    (ROOT / "reports" / "e4_ghcnh_timezone.json").write_text(json.dumps(res, indent=2))
    print(res)


if __name__ == "__main__":
    main()
