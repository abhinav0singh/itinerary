"""One-time cut of the development-only stop-events slice (FM-ARI-02 D1).

  python -m eval.ari.build_dev_slice --src <full stop_events.parquet> \
      --out <dir>/stop_events_dev.parquet --report <dir>/dev_slice.json --approval FM-ARI-02-D1

Conditions enforced (D1):
  * one scan, filter start_date <= 2026-01-15 evaluated inside the parquet reader
    (pyarrow dataset predicate). Row groups span protected dates, so the reader may decode
    protected bytes internally; no protected row is ever returned to this program.
  * nothing from the source is printed, logged or exported except: its sha256, its footer
    statistics and row count (metadata), and facts about the returned dev rows.
  * the output is re-read and verified (footer and content) before the report is written.
  * the output is never overwritten.

Boundary: protection is by run start_date (= leg-2 service date for a journey's leg 2). A dev
run that starts on 15 Jan may have events on 16 Jan; it is kept whole. The report counts such
runs. No run that starts on or after 16 Jan is present, so no test-window journey can be built.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from eval.ari.isolation import DEV_CUTOFF, IsolationError, check_dev_only_file, footer_start_dates, sha256_file

APPROVAL = "FM-ARI-02-D1"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def cut(src: str, out: str, cutoff: dt.date = DEV_CUTOFF) -> dict:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    if os.path.exists(out):
        raise IsolationError(f"{out} exists; the slice is never overwritten")
    src_meta = footer_start_dates(src)
    src_sha = sha256_file(src)
    dset = ds.dataset(src, format="parquet")
    if dset.schema.field("start_date").type != __import__("pyarrow").date32():
        raise IsolationError(f"start_date type is {dset.schema.field('start_date').type}, expected date32")
    table = dset.to_table(filter=ds.field("start_date") <= ds.scalar(cutoff))  # the one scan
    # verify the returned rows before writing anything
    mx = pc.max(table["start_date"]).as_py()
    if mx is None or mx > cutoff:
        raise IsolationError(f"filter returned start_date {mx} > {cutoff}; nothing written")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out, write_statistics=True)
    return {"src": {"path": os.path.basename(src), "sha256": src_sha,
                    "footer_rows": src_meta["rows"], "footer_row_groups": src_meta["row_groups"],
                    "footer_start_date_min": str(src_meta["min"]), "footer_start_date_max": str(src_meta["max"])},
            "filter": f"start_date <= {cutoff} (pyarrow dataset predicate)"}


def verify(out: str, cutoff: dt.date = DEV_CUTOFF) -> dict:
    """Full verification of the written slice (dev rows only)."""
    import pandas as pd

    foot = check_dev_only_file(out, cutoff)
    df = pd.read_parquet(out)
    sd = pd.to_datetime(df["start_date"]).dt.date
    if sd.max() > cutoff:
        raise IsolationError("content check failed: start_date beyond cutoff")
    end_of_cutoff = pd.Timestamp(dt.datetime.combine(cutoff + dt.timedelta(days=1), dt.time(0), IST))
    last_ev = df[["act_arr", "act_dep"]].max(axis=1)
    runs = df[["train_number", "start_date"]].drop_duplicates()
    late = df.loc[last_ev >= end_of_cutoff, ["train_number", "start_date"]].drop_duplicates()
    return {
        "sha256": sha256_file(out),
        "rows": int(len(df)),
        "runs": int(len(runs)),
        "start_date_min": str(sd.min()), "start_date_max": str(sd.max()),
        "footer_start_date_max": str(foot["max"]),
        "rows_by_source": {k: int(v) for k, v in df["source"].value_counts().sort_index().items()},
        "boundary": {
            "rule": "protected by run start_date; dev runs starting <= cutoff are kept whole",
            "runs_with_events_after_cutoff_day": int(len(late)),
            "of_which_start_date": {str(k): int(v) for k, v in
                                    late["start_date"].astype(str).value_counts().sort_index().items()},
            "runs_starting_after_cutoff": 0,
        },
        "columns": list(df.columns),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--approval", required=True, help=f"must be {APPROVAL}")
    a = ap.parse_args(argv)
    if a.approval != APPROVAL:
        raise SystemExit(f"refused: approval token must be {APPROVAL}")
    rep = cut(a.src, a.out)
    rep["slice"] = verify(a.out)
    rep["cutoff"] = str(DEV_CUTOFF)
    rep["created_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    Path(a.report).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep["slice"][k] for k in ("sha256", "rows", "runs", "start_date_max", "rows_by_source")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
