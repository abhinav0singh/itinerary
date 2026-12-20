import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dev_results_json_matches_reports():
    r = subprocess.run([sys.executable, "tools/export_dev_results.py", "--check"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_dev_results_are_labelled_development():
    sys.path.insert(0, str(ROOT / "tools"))
    import export_dev_results as e
    d = e.build()
    assert d["kind"] == "development"
    assert "2026-01-15" in d["window"]
