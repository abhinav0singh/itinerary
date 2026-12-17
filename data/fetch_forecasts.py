"""Archived forecasts (Open-Meteo Previous Runs API) for the six corridor points, lead days 0-2.

Writes data/raw/openmeteo/<point>.json and data/processed/forecast_archive.parquet with
point_id, valid_time (UTC), lead_day, rh, dewpoint_c, temp_c, wind_kmh, low_cloud_pct,
weather_code, model ('best_match'), forecast_issue_time (null: the API exposes no run time; E3).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd  # noqa: E402

from fare.config import PROCESSED, ROOT, corridor  # noqa: E402

VARS = {"relative_humidity_2m": "rh", "dew_point_2m": "dewpoint_c", "temperature_2m": "temp_c",
        "wind_speed_10m": "wind_kmh", "cloud_cover_low": "low_cloud_pct", "weather_code": "weather_code"}
RANGES = [("2024-12-01", "2025-06-30"), ("2025-07-01", "2026-02-07"), ("2026-10-01", "2026-12-16")]
URL = "https://previous-runs-api.open-meteo.com/v1/forecast"


def fetch(lat, lon, start, end) -> dict:
    hv = []
    for v in VARS:
        hv += [v, f"{v}_previous_day1", f"{v}_previous_day2"]
    q = (f"{URL}?latitude={lat}&longitude={lon}&hourly={','.join(hv)}&start_date={start}&end_date={end}"
         f"&timezone=GMT")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(q, timeout=120) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"fetch failed {lat},{lon},{start}")


def main() -> None:
    out = ROOT / "data" / "raw" / "openmeteo"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for pid, p in corridor()["forecast_points"].items():
        for a, b in RANGES:
            f = out / f"{pid}_{a}_{b}.json"
            if not f.exists():
                f.write_text(json.dumps(fetch(p["lat"], p["lon"], a, b)))
            d = json.loads(f.read_text())["hourly"]
            t = pd.to_datetime(d["time"]).tz_localize("UTC")
            for lead, suf in ((0, ""), (1, "_previous_day1"), (2, "_previous_day2")):
                df = pd.DataFrame({"point_id": pid, "valid_time": t, "lead_day": lead})
                for v, name in VARS.items():
                    df[name] = d.get(v + suf)
                rows.append(df)
    fa = pd.concat(rows, ignore_index=True)
    fa["model"] = "best_match"
    fa["forecast_issue_time"] = pd.NaT
    fa = fa.dropna(subset=["rh", "dewpoint_c"], how="all")
    fa.to_parquet(PROCESSED / "forecast_archive.parquet", index=False)
    cov = fa.groupby(["point_id", "lead_day"]).size().to_dict()
    (ROOT / "reports" / "e3_openmeteo.json").write_text(json.dumps({
        "variables": list(VARS), "lead_days": [0, 1, 2], "run_time_exposed": False,
        "rows_by_point_lead": {f"{k[0]}|{k[1]}": int(v) for k, v in cov.items()},
        "valid_time_min": str(fa["valid_time"].min()), "valid_time_max": str(fa["valid_time"].max())}, indent=2))
    print(len(fa), cov)


if __name__ == "__main__":
    main()
