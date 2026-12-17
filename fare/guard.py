"""Leakage guard: test-window and holdout outcomes stay unread until eval-freeze.

Any code that computes outcomes (missed flags, actual times, metrics) for the
final test window or the Dec 2026 holdout must call `require_freeze()` first.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess

import pandas as pd

from .config import ROOT, window

FREEZE_TAG = "eval-freeze"


class FreezeRequired(RuntimeError):
    pass


def freeze_tag_exists() -> bool:
    try:
        out = subprocess.run(["git", "tag", "--list", FREEZE_TAG], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return out.strip() == FREEZE_TAG


def require_freeze() -> None:
    if os.environ.get("FARE_UNIT_TEST_FAKE_FREEZE") == "1":
        return
    if not freeze_tag_exists():
        raise FreezeRequired(
            "Test-window / holdout outcomes are locked until the 'eval-freeze' git tag exists "
            "(CLAUDE.md rule 2, V4.1 A1/A9).")


def protected(d: dt.date) -> bool:
    """True if outcomes on this leg-2 start_date are protected."""
    for name in ("test", "holdout_2026"):
        a, b = window(name)
        if a <= d <= b:
            return True
    return False


def protected_mask(dates: pd.Series) -> pd.Series:
    d = pd.to_datetime(dates).dt.date
    return d.map(protected).astype(bool)


def drop_protected(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """Remove rows whose date is in a protected window (use before reading outcomes)."""
    return df.loc[~protected_mask(df[date_col])].copy()
