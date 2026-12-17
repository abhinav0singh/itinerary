"""API Gateway proxy helpers: JSON responses, CORS, typed errors, body size cap."""

from __future__ import annotations

import base64
import json
import os
from decimal import Decimal
from typing import Any, Dict, Optional

MAX_BODY_BYTES = 8 * 1024


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def _default(o: Any):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    raise TypeError(f"not JSON serialisable: {type(o)}")


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=_default, ensure_ascii=False, separators=(",", ":"))


def cors_headers() -> Dict[str, str]:
    origin = os.environ.get("CORS_ORIGIN", "*")
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Headers": "Content-Type,X-Subscription-Token",
        "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
    }


def respond(status: int, body: Any, extra_headers: Optional[dict] = None, cache_s: int = 0) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8", **cors_headers()}
    headers["Cache-Control"] = f"public, max-age={cache_s}" if cache_s else "no-store"
    if extra_headers:
        headers.update(extra_headers)
    return {"statusCode": status, "headers": headers, "body": dumps(body)}


def error(e: ApiError) -> dict:
    err = {"code": e.code, "message": e.message}
    if e.details:
        err["details"] = e.details
    return respond(e.status, {"error": err})


def json_body(event: dict) -> dict:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8", errors="replace")
    if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
        raise ApiError(400, "bad_request", "Request body too large")
    if not raw:
        raise ApiError(400, "bad_request", "Missing JSON body")
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        raise ApiError(400, "bad_request", "Body is not valid JSON")
    if not isinstance(body, dict):
        raise ApiError(400, "bad_request", "Body must be a JSON object")
    return body


def header(event: dict, name: str) -> Optional[str]:
    for k, v in (event.get("headers") or {}).items():
        if k.lower() == name.lower():
            return v
    return None


def route_key(event: dict) -> str:
    return f"{event.get('httpMethod', 'GET')} {event.get('resource', event.get('path', ''))}"
