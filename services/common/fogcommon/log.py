"""Structured JSON logging. Never pass an email address or token to these functions."""

from __future__ import annotations

import json
import logging
import re
import sys

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_logger = logging.getLogger("fog")
if not _logger.handlers:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(h)
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _scrub(v):
    if isinstance(v, str):
        return _EMAIL.sub("<email>", v)
    if isinstance(v, dict):
        return {k: _scrub(x) for k, x in v.items() if k not in ("email", "token", "unsubscribe_token")}
    if isinstance(v, (list, tuple)):
        return [_scrub(x) for x in v]
    return v


def event(name: str, **fields) -> None:
    _logger.info(json.dumps({"event": name, **_scrub(fields)}, default=str))


def metric(name: str, value: float = 1, unit: str = "Count", **dims) -> None:
    """CloudWatch Embedded Metric Format: becomes a real metric with no API call."""
    import time

    doc = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {"Namespace": "FogMode", "Dimensions": [list(dims.keys())] if dims else [[]], "Metrics": [{"Name": name, "Unit": unit}]}
            ],
        },
        name: value,
        **{k: str(v) for k, v in dims.items()},
    }
    _logger.info(json.dumps(doc))
