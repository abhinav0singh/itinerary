"""SSM SecureString reads, cached per container for a few minutes (V4 security: never logged).

The cache expires so that a rotated key (e.g. a re-saved RailRadar key) is picked up by warm
Lambda containers without a redeploy."""

from __future__ import annotations

import time
from typing import Dict, Optional, Tuple

from fogcommon import aws

TTL_S = 300
_CACHE: Dict[str, Tuple[float, str]] = {}


def get(name: str) -> Optional[str]:
    hit = _CACHE.get(name)
    if hit and time.monotonic() - hit[0] < TTL_S:
        return hit[1]
    try:
        r = aws.client("ssm").get_parameter(Name=name, WithDecryption=True)
    except Exception:
        return None
    v = r["Parameter"]["Value"]
    _CACHE[name] = (time.monotonic(), v)
    return v


def clear() -> None:
    _CACHE.clear()
