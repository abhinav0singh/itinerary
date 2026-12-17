"""Write the frozen population: eval/population.parquet and eval/population.sha256.

Refuses to overwrite an existing population (A9: never extended).
Usage: python -m eval.build_population [--force-first-build]
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from fare.config import PROCESSED, ROOT
from fare.population import build_population, population_sha256

OUT = ROOT / "eval" / "population.parquet"
SHA = ROOT / "eval" / "population.sha256"


def main() -> None:
    if OUT.exists() and "--force-first-build" not in sys.argv:
        raise SystemExit("population.parquet exists and is frozen; refusing to rebuild")
    stops = pd.read_parquet(PROCESSED / "timetable_stops.parquet")
    trains = pd.read_parquet(PROCESSED / "timetable_trains.parquet")
    pop = build_population(stops, trains)
    pop.to_parquet(OUT, index=False)
    SHA.write_text(population_sha256(OUT) + "  population.parquet\n")
    summ = {"pairs": int(len(pop)),
            "by_station": pop.groupby("station").size().to_dict(),
            "by_label_quality": pop.groupby("label_quality").size().to_dict()}
    (ROOT / "reports" / "population_summary.json").write_text(json.dumps(summ, indent=2))
    print(summ)


if __name__ == "__main__":
    main()
