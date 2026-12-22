"""Isolation utilities: synthetic fixtures only (FM-ARI-02 stage 1)."""
import datetime as dt
import json
from pathlib import Path

import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq  # noqa: E402

from eval.ari import isolation as I  # noqa: E402
from eval.ari import build_dev_slice as B  # noqa: E402

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
D = dt.date


@pytest.mark.parametrize("start,end", [
    (D(2026, 1, 1), D(2026, 1, 15)),
    (D(2025, 12, 1), D(2025, 12, 31)),
    (D(2025, 2, 8), D(2025, 2, 8)),
])
def test_window_inside_development_passes(start, end):
    I.check_window(start, end)


@pytest.mark.parametrize("start,end", [
    (D(2026, 1, 1), D(2026, 1, 16)),     # one day into test
    (D(2026, 1, 16), D(2026, 2, 7)),     # the test window
    (D(2026, 2, 8), D(2026, 2, 9)),      # after test, outside development
    (D(2026, 12, 1), D(2026, 12, 2)),    # holdout
    (D(2025, 2, 7), D(2025, 2, 8)),      # before development
    (D(2026, 1, 10), D(2026, 1, 5)),     # reversed
])
def test_window_refused(start, end):
    with pytest.raises(I.IsolationError):
        I.check_window(start, end)


def test_window_requires_both_ends():
    with pytest.raises(I.IsolationError):
        I.check_window(None, D(2026, 1, 1))


def _stop_table(dates, sources=None):
    n = len(dates)
    t0 = [dt.datetime.combine(d, dt.time(23, 0), IST) for d in dates]
    return pa.table({
        "train_number": [f"{10000 + i:05d}" for i in range(n)],
        "start_date": pa.array(dates, pa.date32()),
        "seq": list(range(n)),
        "station_code": ["CNB"] * n,
        "sched_arr": t0, "sched_dep": t0,
        "act_arr": [x + dt.timedelta(hours=2) for x in t0],   # overnight: next calendar day
        "act_dep": [x + dt.timedelta(hours=2) for x in t0],
        "source": sources or ["kaggle"] * n,
    })


def _write(tmp_path, name, table, row_group_size=None):
    p = tmp_path / name
    pq.write_table(table, p, row_group_size=row_group_size)
    return p


def test_footer_refuses_protected_file_without_reading_rows(tmp_path, monkeypatch):
    p = _write(tmp_path, "mixed.parquet", _stop_table([D(2026, 1, 14), D(2026, 1, 20)]))
    import pandas as pd
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rows read")))
    with pytest.raises(I.IsolationError, match="not a development-only file"):
        I.check_dev_only_file(p)


def test_footer_accepts_dev_file(tmp_path):
    p = _write(tmp_path, "dev.parquet", _stop_table([D(2026, 1, 14), D(2026, 1, 15)]))
    st = I.check_dev_only_file(p)
    assert st["max"] == D(2026, 1, 15) and st["rows"] == 2


def test_footer_fails_closed_without_statistics(tmp_path):
    p = tmp_path / "nostats.parquet"
    pq.write_table(_stop_table([D(2026, 1, 1)]), p, write_statistics=False)
    with pytest.raises(I.IsolationError, match="statistics"):
        I.check_dev_only_file(p)


def test_slice_keeps_only_dev_runs_and_whole_boundary_runs(tmp_path):
    dates = [D(2026, 1, 13), D(2026, 1, 15), D(2026, 1, 16), D(2026, 2, 1), D(2026, 12, 5)]
    src = _write(tmp_path, "src.parquet",
                 _stop_table(dates, ["kaggle", "kaggle", "kaggle", "kaggle", "ntes"]), row_group_size=3)
    out = tmp_path / "out" / "dev.parquet"
    meta = B.cut(str(src), str(out))
    v = B.verify(str(out))
    assert v["rows"] == 2 and v["start_date_max"] == "2026-01-15"
    assert v["rows_by_source"] == {"kaggle": 2}
    # the 15 Jan run arrives on 16 Jan IST and is kept whole
    assert v["boundary"]["runs_with_events_after_cutoff_day"] == 1
    assert v["boundary"]["of_which_start_date"] == {"2026-01-15": 1}
    assert meta["src"]["footer_start_date_max"] == "2026-12-05"   # metadata only
    with pytest.raises(I.IsolationError, match="never overwritten"):
        B.cut(str(src), str(out))


def test_slice_refuses_without_approval(tmp_path):
    with pytest.raises(SystemExit):
        B.main(["--src", "x", "--out", str(tmp_path / "o"), "--report", str(tmp_path / "r"), "--approval", "no"])


def test_verify_model_dir(tmp_path):
    d = tmp_path / "m"
    d.mkdir()
    (d / "a.json").write_text("{}")
    (d / "manifest.json").write_text(json.dumps({"version": "x", "files_sha256": {"a.json": I.sha256_file(d / "a.json")}}))
    assert I.verify_model_dir(d)["files_verified"] == 1
    (d / "a.json").write_text('{"tampered": 1}')
    with pytest.raises(I.IsolationError, match="do not match"):
        I.verify_model_dir(d)
