"""README numbers must match the saved reports (CLAUDE.md rule 1)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_numbers_match_reports():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "render_readme.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_readme_screenshots_exist():
    import re
    text = (ROOT / "README.md").read_text()
    for path in re.findall(r"(docs/screenshots/[\w.-]+)", text):
        assert (ROOT / path).exists(), path
