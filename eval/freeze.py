"""Write eval/freeze.json: SHA-256 of code, config, model files and the population (V4.1 A1/A9).

Run after the last development change, commit, then `git tag eval-freeze`.
Usage: python -m eval.freeze
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess

from fare.config import ROOT

GLOBS = ["fare/*.py", "eval/*.py", "data/*.py", "data/corridor.yaml", "models/fare-v1/*", "models/baseline-v1/*",
         "models/fogproxy-v1.json", "eval/population.parquet", "eval/feed_q.json"]


def main() -> None:
    files = {}
    for g in GLOBS:
        for p in sorted(ROOT.glob(g)):
            if p.is_file() and "__pycache__" not in p.parts and p.name != "freeze.json":
                files[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    doc = {"created_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "git_commit_before_tag": commit or None,
           "population_sha256": (ROOT / "eval" / "population.sha256").read_text().split()[0], "files": files}
    (ROOT / "eval" / "freeze.json").write_text(json.dumps(doc, indent=2))
    print(f"{len(files)} files hashed")


def verify() -> list[str]:
    """Return files whose hash differs from eval/freeze.json (empty = intact)."""
    doc = json.loads((ROOT / "eval" / "freeze.json").read_text())
    bad = []
    for rel, h in doc["files"].items():
        p = ROOT / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            bad.append(rel)
    return bad


if __name__ == "__main__":
    main()
