"""Corridor configuration and date windows, loaded from data/corridor.yaml."""
from __future__ import annotations

import datetime as dt
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30), "IST")
RAW_DIR = ROOT / "data" / "raw" / "hf"
PROCESSED = ROOT / "data" / "processed"
KAGGLE_GLOB = str(RAW_DIR / "2025-02-08_2026-02-07" / "**" / "*.parquet")
NTES_GLOB = str(RAW_DIR / "data" / "**" / "*.parquet")


@lru_cache
def corridor() -> dict:
    with open(ROOT / "data" / "corridor.yaml") as f:
        return yaml.safe_load(f)


def stations() -> list[str]:
    return list(corridor()["stations"])


def change_stations() -> list[str]:
    return [c for c, s in corridor()["stations"].items() if s["role"] == "change"]


def window(name: str) -> tuple[dt.date, dt.date]:
    a, b = corridor()["windows"][name]
    return dt.date.fromisoformat(a), dt.date.fromisoformat(b)


def in_window(d: dt.date, name: str) -> bool:
    a, b = window(name)
    return a <= d <= b


MCT_MIN: int = 30
SLACK_MIN, SLACK_MAX = 30, 240
