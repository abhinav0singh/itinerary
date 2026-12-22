"""Runner-level guards: refusal happens before any file is opened; FARE never falls back."""
import datetime as dt
import subprocess

import pandas as pd
import pytest

from eval.ari import isolation as I
from eval.ari import run as RUN
from eval.ari import snapshot as S


@pytest.mark.parametrize("start,end", [("2026-01-10", "2026-01-20"), ("2026-12-01", "2026-12-05")])
def test_protected_window_refused_before_any_file_is_opened(start, end, monkeypatch, tmp_path):
    opened = []
    import builtins
    real_open = builtins.open
    monkeypatch.setattr(builtins, "open", lambda *a, **k: opened.append(a[0]) or real_open(*a, **k))
    with pytest.raises(I.IsolationError, match="protected"):
        RUN.main(["--exp", "t", "--model", "baseline", "--model-dir", "/nonexistent/model",
                  "--stop-events", "/nonexistent/stop_events.parquet", "--start", start, "--end", end,
                  "--out", str(tmp_path / "o")])
    assert not any("nonexistent" in str(p) for p in opened)
    assert not (tmp_path / "o").exists()


def test_runner_refuses_to_write_into_reports():
    with pytest.raises(I.IsolationError, match="never overwritten"):
        RUN.main(["--exp", "t", "--model", "baseline", "--model-dir", "x", "--stop-events", "x",
                  "--start", "2026-01-01", "--end", "2026-01-02", "--out", str(RUN.ROOT / "reports")])


def test_dev_fare_model_never_falls_back(monkeypatch):
    from eval.ari.models import DevFareRiskModel
    monkeypatch.delenv("ARI_DEV_STOP_EVENTS", raising=False)
    monkeypatch.setenv("FARE_STOP_EVENTS", "/should/never/be/read.parquet")
    with pytest.raises(I.IsolationError, match="never falls back"):
        DevFareRiskModel("/nonexistent")


def test_dev_fare_model_rejects_protected_rows():
    from eval.ari.models import DevFareRiskModel
    df = pd.DataFrame({"start_date": [dt.date(2026, 1, 15), dt.date(2026, 1, 16)]})
    with pytest.raises(I.IsolationError, match="2026-01-16"):
        DevFareRiskModel("/nonexistent", stop_events=df)


def test_snapshot_includes_untracked_files_without_committing(tmp_path):
    def g(*a):
        subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True)
    g("init", "-q")
    g("config", "user.email", "t@example.invalid")
    g("config", "user.name", "t")
    (tmp_path / "a.py").write_text("x = 1\n")
    g("add", "a.py")
    g("commit", "-qm", "base")
    base = S.snapshot(tmp_path)
    (tmp_path / "new.py").write_text("y = 2\n")
    s1 = S.snapshot(tmp_path)
    assert s1["untracked"] == ["new.py"] and s1["patch_sha256"] != base["patch_sha256"]
    (tmp_path / "new.py").write_text("y = 3\n")
    assert S.snapshot(tmp_path)["patch_sha256"] != s1["patch_sha256"]
    head = subprocess.run(["git", "-C", str(tmp_path), "rev-list", "--count", "HEAD"], capture_output=True, text=True)
    assert head.stdout.strip() == "1"      # no commit was made
