"""SSM SecureString reads, cached per container (V4 security: key read at start, never logged)."""

from __future__ import annotations

from typing import Dict, Optional

from fogcommon import aws

_CACHE: Dict[str, str] = {}


def get(name: str) -> Optional[str]:
    if name in _CACHE:
        return _CACHE[name]
    try:
        r = aws.client("ssm").get_parameter(Name=name, WithDecryption=True)
    except Exception:
        return None
    v = r["Parameter"]["Value"]
    _CACHE[name] = v
    return v


def clear() -> None:
    _CACHE.clear()
