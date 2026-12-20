"""Write web/public/eval/dev-results.json for the Results page from the saved reports.

These are DEVELOPMENT-data results (leg-2 dates up to 2026-01-15), not the final test. The final
test stays locked behind `eval-freeze` (CLAUDE.md rule 2). No number here is typed by hand.
    python tools/export_dev_results.py          # rewrite the file
    python tools/export_dev_results.py --check  # exit 1 if it is out of date (used by tests)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = ROOT / "web" / "public" / "eval" / "dev-results.json"


def build() -> dict:
    fare = json.loads((REPORTS / "fare_dev_gates.json").read_text())
    g3 = json.loads((REPORTS / "g3_fogproxy.json").read_text())
    rows = []
    for h in ("H3", "H1", "H0"):
        hz = fare["horizons"][h]
        ex = hz["exact"]
        bb = ex["best_baseline"]
        rows.append({
            "horizon": h,
            "pair_days": ex["n"],
            "fare_brier": round(ex["brier"]["p_cal"], 3),
            "best_baseline": bb.replace("p_", "").upper(),
            "baseline_brier": round(ex["brier"][bb], 3),
            "diff": round(ex["vs_best_baseline"]["diff"], 3),
            "diff_lo": round(ex["vs_best_baseline"]["lo"], 3),
            "diff_hi": round(ex["vs_best_baseline"]["hi"], 3),
            "ece": round(ex["ece"]["p_cal"], 3),
            "g4": hz["gates"]["G4"], "g5": hz["gates"]["G5"],
            "shows": hz["gates"]["evidence_level"],
        })
    return {
        "kind": "development",
        "window": "leg-2 dates up to 2026-01-15",
        "model_version": fare["version"],
        "g3_pass": bool(g3["G3_pass"]),
        "horizons": rows,
        "sources": ["reports/fare_dev_gates.json", "reports/g3_fogproxy.json"],
    }


def main() -> int:
    text = json.dumps(build(), indent=1) + "\n"
    if "--check" in sys.argv:
        ok = OUT.exists() and OUT.read_text() == text
        print("dev-results.json up to date" if ok else "dev-results.json is stale; run tools/export_dev_results.py")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
