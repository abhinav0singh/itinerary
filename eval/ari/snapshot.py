"""Source snapshot without commits (FM-ARI-02 'Reproducibility').

An experiment's code identity = pinned base commit + hash of the complete working-tree
difference against it, *including untracked files*. No commit, no index change.

  snapshot(root) -> {"base_commit", "patch_sha256", "tracked_changed", "untracked", "patch_path"?}

The patch is the exact text `git diff --binary <base>` plus, for each untracked file
(sorted, honouring .gitignore), a new-file diff against /dev/null. Applying it to the base
commit with `git apply` reproduces the tree.
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path


def _git(root, *args, ok=(0,)) -> bytes:
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if p.returncode not in ok:
        raise RuntimeError(f"git {' '.join(args)} failed: {p.stderr.decode()[:300]}")
    return p.stdout


def build_patch(root) -> tuple[str, bytes, list[str], list[str]]:
    base = _git(root, "rev-parse", "HEAD").decode().strip()
    tracked = _git(root, "diff", "--binary", base)
    changed = sorted(x for x in _git(root, "diff", "--name-only", base).decode().splitlines() if x)
    untracked = sorted(x for x in _git(root, "ls-files", "--others", "--exclude-standard").decode().splitlines() if x)
    parts = [tracked]
    for rel in untracked:
        # exit code 1 means "differences found", which is the normal case here
        parts.append(_git(root, "diff", "--binary", "--no-index", "/dev/null", rel, ok=(0, 1)))
    return base, b"".join(parts), changed, untracked


def snapshot(root, save_dir: str | Path | None = None) -> dict:
    base, patch, changed, untracked = build_patch(root)
    h = hashlib.sha256(patch).hexdigest()
    out = {"base_commit": base, "patch_sha256": h, "patch_bytes": len(patch),
           "tracked_changed": changed, "untracked": untracked}
    if save_dir is not None:
        p = Path(save_dir) / f"source-{base[:12]}-{h[:12]}.patch"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(patch)
        out["patch_path"] = str(p)
    return out
