"""Lazy boto3 clients (created once per container, after env is set; easy to mock)."""

from __future__ import annotations

import functools
import os

import boto3
from botocore.config import Config as BotoConfig

_BOTO = BotoConfig(retries={"max_attempts": 3, "mode": "standard"}, connect_timeout=3, read_timeout=10)


def _region() -> str:
    return os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "ap-south-1"))


@functools.lru_cache(maxsize=None)
def resource(name: str):
    return boto3.resource(name, region_name=_region(), config=_BOTO)


@functools.lru_cache(maxsize=None)
def client(name: str, region: str | None = None):
    return boto3.client(name, region_name=region or _region(), config=_BOTO)


def table(name: str):
    return resource("dynamodb").Table(name)


def reset() -> None:
    """Tests: drop cached clients so a new moto context is used."""
    resource.cache_clear()
    client.cache_clear()
    from fogcommon import secrets

    secrets.clear()
