"""API contract: the OpenAPI document is valid and every published example matches it."""

import glob
import json
import os

import pytest
import yaml
from openapi_spec_validator import validate as validate_spec

from tests.contract.schema import SPEC, validate

EXAMPLES = os.path.join(os.path.dirname(SPEC), "examples")
SCHEMA_FOR = {"risk": "RiskResponse", "explain": "Explanation", "health": "Health", "corridor": "Corridor",
              "replays": "ReplayIndex", "subscribe": "SubscribeResponse", "error": "Error"}


def test_openapi_document_is_valid():
    validate_spec(yaml.safe_load(open(SPEC)))


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(EXAMPLES, "*.json"))))
def test_example_matches_contract(path):
    name = os.path.basename(path).split(".")[0]
    validate(SCHEMA_FOR[name], json.load(open(path)))


def test_probability_null_unless_probability_level():
    for path in glob.glob(os.path.join(EXAMPLES, "risk.*.json")):
        r = json.load(open(path))
        if r["evidence_level"] != "probability":
            assert r["miss_probability"] is None
        if r["evidence_level"] == "facts":
            assert r["risk_band"] is None
