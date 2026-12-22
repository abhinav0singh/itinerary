"""Data isolation for FM-ARI experiments (CLAUDE.md rule 2, FM-ARI-02 D1).

Every check here runs BEFORE any stop-event row is read:

  check_window(start, end)        refuse an evaluation window that is not inside
                                  development (2025-02-08 .. 2026-01-15) or that touches a
                                  protected window (test 2026-01-16 .. 02-07, holdout Dec 2026)
  footer_start_dates(path)        min/max start_date from the parquet footer statistics
                                  (no row decoded); fails closed when statistics are missing
  check_dev_only_file(path)       refuse a stop-events file whose footer shows any run that
                                  starts after the development cutoff
  verify_model_dir(dir)           recompute every model file hash against its manifest

Protected rows are defined by run start_date (the frozen leg-2 service-date contract: a
journey's service date is its leg-2 start_date). A dev file therefore holds only runs with
start_date <= 2026-01-15; such a run may still have events on 16 Jan (overnight trains).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from fare.config import window
from fare.guard import protected

DEV_START, DEV_CUTOFF = window("development")
PROTECTED_WINDOWS = ("test", "holdout_2026")


class IsolationError(RuntimeError):
    """A check that must pass before data is read did not pass. Nothing was read."""


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _overlaps(a0: dt.date, a1: dt.date, b0: dt.date, b1: dt.date) -> bool:
    return a0 <= b1 and b0 <= a1


def check_window(start: dt.date, end: dt.date) -> None:
    """Refuse any evaluation window outside development or overlapping a protected window."""
    if start is None or end is None:
        raise IsolationError("an explicit --start and --end are required")
    if start > end:
        raise IsolationError(f"start {start} is after end {end}")
    for name in PROTECTED_WINDOWS:
        a, b = window(name)
        if _overlaps(start, end, a, b):
            raise IsolationError(f"window {start}..{end} overlaps protected window '{name}' {a}..{b}")
    if start < DEV_START or end > DEV_CUTOFF:
        raise IsolationError(f"window {start}..{end} is not inside development {DEV_START}..{DEV_CUTOFF}")
    # belt and braces: the guard's own definition, day by day
    d = start
    while d <= end:
        if protected(d):
            raise IsolationError(f"{d} is protected (fare.guard)")
        d += dt.timedelta(days=1)


def footer_start_dates(path: str | Path, column: str = "start_date") -> dict:
    """min/max of `column` and row count, from parquet footer statistics only."""
    import pyarrow.parquet as pq

    f = pq.ParquetFile(path)
    md = f.metadata
    names = f.schema_arrow.names
    if column not in names:
        raise IsolationError(f"{path}: no column {column!r}; found {names}")
    ci = names.index(column)
    lo = hi = None
    for rg in range(md.num_row_groups):
        st = md.row_group(rg).column(ci).statistics
        if st is None or not st.has_min_max:
            raise IsolationError(f"{path}: row group {rg} has no {column} statistics; cannot prove isolation")
        a, b = st.min, st.max
        if isinstance(a, dt.datetime):
            a, b = a.date(), b.date()
        lo = a if lo is None else min(lo, a)
        hi = b if hi is None else max(hi, b)
    return {"min": lo, "max": hi, "rows": md.num_rows, "row_groups": md.num_row_groups}


def check_dev_only_file(path: str | Path, cutoff: dt.date = DEV_CUTOFF) -> dict:
    """Refuse a stop-events file that may hold any run starting after `cutoff`."""
    st = footer_start_dates(path)
    if st["max"] is None or st["max"] > cutoff:
        raise IsolationError(f"{path}: footer max start_date {st['max']} > cutoff {cutoff}; "
                             "this is not a development-only file")
    return st


def verify_model_dir(d: str | Path) -> dict:
    """Recompute sha256 of every model file listed in the manifest; raise on any mismatch."""
    d = Path(d)
    man_path = d / "manifest.json"
    man = json.loads(man_path.read_text())
    listed = man.get("all_files_sha256") or man.get("files_sha256")
    if not listed:
        raise IsolationError(f"{d}: manifest lists no file hashes")
    got, bad = {}, []
    for rel, want in sorted(listed.items()):
        p = d / rel
        if not p.exists():
            bad.append(f"{rel}: missing")
            continue
        h = sha256_file(p)
        got[rel] = h
        if h != want:
            bad.append(f"{rel}: {h} != manifest {want}")
    if bad:
        raise IsolationError(f"{d}: model files do not match manifest: {bad}")
    unlisted = sorted(p.name for p in d.iterdir() if p.is_file() and p.name not in listed and p.name != "manifest.json")
    return {"dir": str(d), "version": man.get("version") or man.get("model_version"),
            "manifest_sha256": sha256_file(man_path), "manifest_git_commit": man.get("git_commit"),
            "files_verified": len(got), "unlisted_files": unlisted,
            "unlisted_sha256": {n: sha256_file(d / n) for n in unlisted}}
