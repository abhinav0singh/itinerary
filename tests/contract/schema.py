"""Validate payloads against the OpenAPI 3.1 component schemas (pure JSON Schema 2020-12)."""

import functools
import os

import yaml
from jsonschema import Draft202012Validator, FormatChecker

SPEC = os.path.join(os.path.dirname(__file__), "..", "..", "api", "openapi.yaml")


@functools.lru_cache(maxsize=1)
def spec():
    with open(SPEC, encoding="utf-8") as f:
        return yaml.safe_load(f)


def validate(name: str, payload) -> None:
    root = dict(spec())
    root["$ref"] = f"#/components/schemas/{name}"
    Draft202012Validator(root, format_checker=FormatChecker()).validate(payload)
