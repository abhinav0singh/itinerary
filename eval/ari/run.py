"""FM-ARI experiment runner: isolation checks, then the ORIGINAL replay runner, unchanged.

  python -m eval.ari.run --exp A00_head --model baseline --stop-events <dev slice> \
      --start 2026-01-01 --end 2026-01-15 --out <bulk dir>/A00_head [--scenarios base] [--policies a4]

Order of operations (nothing is read before 1-4 pass):
  1. check_window(start, end)                 development only, no protected overlap
  2. check_dev_only_file(stop_events)         parquet footer: no run starting after 2026-01-15
  3. verify_model_dir(model_dir)              every model file hash matches its manifest
  4. population hash == eval/population.sha256
  5. source snapshot (base commit + patch hash incl. untracked files; no commit)
  6. eval.run_replays.main(...) with --frames none; per-replay records are captured from
     its own aggregate() call, so metrics come from the unmodified metric code
  7. outputs: alert_eval.json (runner's own), records.jsonl.gz, manifest.json

The original report reports/alert_eval_dev_baseline.json is never written.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path

from eval.ari.isolation import (IsolationError, check_dev_only_file, check_window, sha256_file,
                                verify_model_dir)
from eval.ari.snapshot import snapshot

ROOT = Path(__file__).resolve().parents[2]
MODELS = {"baseline": "fare.engine:BaselineEngine", "fare": "eval.ari.models:DevFareRiskModel"}
PROTECTED_OUT = (ROOT / "reports" / "alert_eval_dev_baseline.json").resolve()


def _versions() -> dict:
    out = {"python": platform.python_version()}
    for m in ("pandas", "numpy", "pyarrow", "lightgbm", "sklearn"):
        try:
            out[m] = __import__(m).__version__
        except Exception:  # noqa: BLE001
            out[m] = None
    return out


def records_sha256(records: list[dict], drop: tuple[str, ...] = ()) -> str:
    recs = [{k: v for k, v in r.items() if k not in drop} for r in records]
    return hashlib.sha256(json.dumps(recs, sort_keys=True).encode()).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--model", choices=sorted(MODELS), required=True)
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--stop-events", required=True)
    ap.add_argument("--population", default=str(ROOT / "eval" / "population.parquet"))
    ap.add_argument("--q-file", default=str(ROOT / "eval" / "feed_q.json"))
    ap.add_argument("--start", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--end", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--scenarios", default="base,slow,patchy,degraded")
    ap.add_argument("--policies", default="a4,fixed_120")
    ap.add_argument("--seeds", default="101,202,303,404,505")
    ap.add_argument("--label-quality", default="exact,approximate")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    out = Path(a.out).resolve()
    if out == PROTECTED_OUT.parent or PROTECTED_OUT.is_relative_to(out):
        raise IsolationError("refusing to write into reports/ (original baseline report is never overwritten)")
    check_window(a.start, a.end)                                   # 1
    slice_meta = check_dev_only_file(a.stop_events)                # 2
    model_meta = verify_model_dir(a.model_dir)                     # 3
    pop = sha256_file(a.population)                                # 4
    want = (ROOT / "eval" / "population.sha256").read_text().split()[0]
    if pop != want:
        raise IsolationError(f"population hash {pop} != frozen {want}")
    out.mkdir(parents=True, exist_ok=True)
    snap = snapshot(ROOT, save_dir=out)                            # 5

    import eval.run_replays as R                                   # 6
    captured: list = []
    orig = R.aggregate

    def _capture(records):
        if not captured:
            captured.extend(records)
        return orig(records)

    R.aggregate = _capture
    os.environ["ARI_DEV_STOP_EVENTS"] = str(Path(a.stop_events).resolve())
    t0, c0 = time.time(), time.process_time()
    rc = R.main(["--stop-events", a.stop_events, "--population", a.population, "--start", str(a.start),
                 "--end", str(a.end), "--q-file", a.q_file, "--model", MODELS[a.model], "--model-dir", a.model_dir,
                 "--label-quality", a.label_quality, "--scenarios", a.scenarios, "--policies", a.policies,
                 "--seeds", a.seeds, "--workers", str(a.workers), "--frames", "none", "--out", str(out)])
    wall = time.time() - t0
    R.aggregate = orig

    with gzip.open(out / "records.jsonl.gz", "wt") as f:          # 7
        for r in captured:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    import resource
    manifest = {
        "experiment": a.exp, "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "argv": sys.argv, "config": {k: (str(v) if isinstance(v, dt.date) else v) for k, v in vars(a).items()},
        "source": snap, "packages": _versions(),
        "inputs": {"stop_events": {"path": a.stop_events, "sha256": sha256_file(a.stop_events),
                                   "footer": {k: str(v) for k, v in slice_meta.items()}},
                   "population_sha256": pop, "q_file_sha256": sha256_file(a.q_file), "model": model_meta,
                   "corridor_yaml_sha256": sha256_file(ROOT / "data" / "corridor.yaml")},
        "n_records": len(captured),
        "records_sha256": records_sha256(captured),
        "records_sha256_without_direction": records_sha256(captured, drop=("direction",)),
        "resources": {"wall_s": round(wall, 1), "parent_cpu_s": round(time.process_time() - c0, 1),
                      "children_cpu_s": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime, 1),
                      "parent_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "children_max_rss_kib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                      "workers": a.workers},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps({"exp": a.exp, "n_records": len(captured), "records_sha256": manifest["records_sha256"],
                      "wall_s": manifest["resources"]["wall_s"]}))
    return rc


if __name__ == "__main__":
    sys.exit(main())
