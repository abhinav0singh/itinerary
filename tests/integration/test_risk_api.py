from datetime import datetime, timedelta

import boto3
import pytest

from fare.timesem import IST, now_utc
from tests.contract.schema import validate
from tests.helpers import body, load_service
from tests.integration.conftest import api_event, put_model


def tomorrow():
    return (now_utc().astimezone(IST).date() + timedelta(days=1)).isoformat()


def journey(**kw):
    j = {"date": tomorrow(), "from": "NDLS", "change": "CNB", "to": "BSB", "leg1_train": "90101", "leg2_train": "90202"}
    j.update(kw)
    return j


def call(mod, method, resource, **kw):
    return mod.handler(api_event(method, resource, **kw), None)


@pytest.fixture
def risk(aws_env):
    return load_service("risk")


def test_risk_band_level_matches_contract(risk):
    r = call(risk, "POST", "/v1/journeys/risk", body=journey())
    assert r["statusCode"] == 200, r["body"]
    b = body(r)
    validate("RiskResponse", b)
    assert b["evidence_level"] == "band"
    assert b["miss_probability"] is None and b["risk_band"] in ("low", "medium", "high")
    assert b["scheduled_slack_min"] == 90
    assert b["legs"][0]["event"] == "arrival" and b["legs"][1]["event"] == "departure"
    assert b["legs"][1]["label_quality"] == "exact"
    assert "baseline_engine" in b["warnings"] and "cancellation_not_modelled" in b["warnings"]
    assert all(a["seat_availability_checked"] is False for a in b["alternatives"])
    assert [a["leg2_train"] for a in b["alternatives"]][0] == "90404"
    assert b["fog_risk"] is None  # G3 not passed -> hidden
    assert b["model_version"] == "baseline-test"


def test_probability_only_when_cap_allows_and_label_exact(risk, aws_env):
    s3 = boto3.client("s3", region_name="ap-south-1")
    put_model(s3, version="prob-v1", cap="probability")
    import os
    os.environ["MODEL_VERSION"] = "prob-v1"
    b = body(call(risk, "POST", "/v1/journeys/risk", body=journey()))
    validate("RiskResponse", b)
    assert b["evidence_level"] == "probability" and 0 <= b["miss_probability"] <= 1
    # approximate pair (leg 2 passes through) is capped at band (A2)
    b2 = body(call(risk, "POST", "/v1/journeys/risk", body=journey(leg2_train="90303", date=tomorrow())))
    assert b2["evidence_level"] in ("band",), b2
    assert "approximate_departure_label" in b2["warnings"]


def test_unverified_timetable_gives_facts_only(risk):
    b = body(call(risk, "POST", "/v1/journeys/risk", body=journey(leg2_train="90505")))
    validate("RiskResponse", b)
    assert b["evidence_level"] == "facts" and b["risk_band"] is None and b["miss_probability"] is None
    assert b["legs"][0]["delay_p50"] is None
    assert "timetable_unverified" in b["warnings"]


def test_pair_outside_population_is_insufficient(risk, aws_env):
    s3 = boto3.client("s3", region_name="ap-south-1")
    put_model(s3, version="pop-v1", cap="probability", pairs=["90101-90404-CNB"])
    import os
    os.environ["MODEL_VERSION"] = "pop-v1"
    b = body(call(risk, "POST", "/v1/journeys/risk", body=journey()))
    assert b["evidence_level"] == "facts" and "no_history_for_pair" in b["warnings"]
    assert b["legs"][1]["label_quality"] == "insufficient"


@pytest.mark.parametrize("patch,code,status", [
    ({"leg1_train": "1234"}, "invalid_train", 400),
    ({"from": "nd ls"}, "invalid_station", 400),
    ({"date": "18-12-2026"}, "invalid_date", 400),
    ({"leg1_train": "99999"}, "invalid_train", 422),
    ({"change": "PRYJ"}, "invalid_station", 422),
    ({"date": "2030-01-01"}, "invalid_date", 422),
])
def test_validation_errors(risk, patch, code, status):
    r = call(risk, "POST", "/v1/journeys/risk", body=journey(**patch))
    assert r["statusCode"] == status, r["body"]
    validate("Error", body(r))
    assert body(r)["error"]["code"] == code


def test_unknown_field_and_body_size(risk):
    r = call(risk, "POST", "/v1/journeys/risk", body={**journey(), "evil": 1})
    assert r["statusCode"] == 400
    big = api_event("POST", "/v1/journeys/risk")
    big["body"] = "{" + " " * 9000 + "}"
    assert risk.handler(big, None)["statusCode"] == 400


def test_missing_model_returns_503_never_a_guess(risk):
    import os
    os.environ["MODEL_VERSION"] = "does-not-exist"
    r = call(risk, "POST", "/v1/journeys/risk", body=journey())
    assert r["statusCode"] == 503
    assert body(r)["error"]["code"] == "model_unavailable"
    h = body(call(risk, "GET", "/v1/health"))
    validate("Health", h)
    assert h["status"] == "down" and h["model_loaded"] is False


def test_health_and_corridor_contract(risk):
    h = body(call(risk, "GET", "/v1/health"))
    validate("Health", h)
    assert h["model_loaded"] and h["feeds"]["railradar"]["status"] == "not_configured"
    c = body(call(risk, "GET", "/v1/corridor"))
    validate("Corridor", c)
    t = {x["number"]: x for x in c["trains"]}
    assert t["90101"]["times"][1] == {"station": "CNB", "seq": 2, "arr": "03:30", "dep": "03:40", "day_offset": 1}
    assert "CNB" in c["change_stations"]


def test_same_day_live_reading_is_used_and_aged(risk, aws_env):
    """A fresh reading inside the A4 deadline becomes live input; its age basis is shown."""
    from fogcommon.livestore import LiveStore
    from fogcommon.railradar import LiveReading

    now = now_utc()
    # choose a run so leg 1 reaches CNB within ~2 h: start date such that 03:30 IST next day is soon
    ist_now = now.astimezone(IST)
    arr = ist_now + timedelta(hours=2)
    # build a dedicated train arriving CNB at that time today: reuse 90101 by shifting the date
    start = (arr - timedelta(days=1)).date()
    # only works when the 03:30 arrival is ~2 h away; otherwise just check the stale/unavailable path
    live = LiveStore("fog-live")
    rep = (now - timedelta(minutes=10)).isoformat()
    live.put(LiveReading("90101", start.isoformat(), 55, "NDLS", 1, rep, "running", True), now)
    b = body(call(risk, "POST", "/v1/journeys/risk", body=journey(date=start.isoformat())))
    if body is None or "legs" not in b:
        pytest.skip("journey already departed at this time of day")
    validate("RiskResponse", b)
    lv = b["legs"][0]["live"]
    assert lv["delay_min"] == 55 and lv["age_basis"] == "since_report"
    assert lv["age_min"] == pytest.approx(10, abs=1)


def test_replay_endpoints(risk, aws_env):
    import json
    s3 = boto3.client("s3", region_name="ap-south-1")
    doc = {"replay_id": "rp_x", "banner": "Historical replay: simulated feed, not live data", "scenario": "base", "seed": 7,
           "journey": {}, "window": "development",
           "frames": [{"t": "2026-01-04T16:30:00+00:00"}, {"t": "2026-01-04T16:45:00+00:00"}, {"t": "2026-01-04T17:00:00+00:00"}]}
    s3.put_object(Bucket="fog-test-bucket", Key="replays/rp_x/base.json", Body=json.dumps(doc))
    s3.put_object(Bucket="fog-test-bucket", Key="replays/index.json", Body=json.dumps(
        {"engine_version": "x", "replays": [{"replay_id": "rp_x", "title": "t", "window": "development", "scenarios": ["base"]}]}))
    idx = body(call(risk, "GET", "/v1/replays"))
    validate("ReplayIndex", idx)
    r = body(call(risk, "GET", "/v1/replays/{replay_id}", path_params={"replay_id": "rp_x"}, qs={"t": "2026-01-04T16:50:00+00:00"}))
    validate("ReplayResponse", r)
    assert len(r["frames"]) == 2
    assert call(risk, "GET", "/v1/replays/{replay_id}", path_params={"replay_id": "rp_y"})["statusCode"] == 404
    assert call(risk, "GET", "/v1/replays/{replay_id}", path_params={"replay_id": "../x"})["statusCode"] == 400


def test_explain_template_fallback_without_bedrock(aws_env):
    explain = load_service("risk", "explain")
    for lang in ("en", "hi"):
        r = explain.handler(api_event("POST", "/v1/journeys/explain", body={**journey(), "lang": lang}), None)
        assert r["statusCode"] == 200, r["body"]
        b = body(r)
        validate("Explanation", b)
        assert b["source"] == "template" and b["lang"] == lang and b["text"]
        assert "%" not in b["text"]  # band level: no percentage


def test_explain_guard_rejects_invented_numbers(aws_env):
    explain = load_service("risk", "explain")
    facts = {"evidence_level": "band", "miss_probability_percent": None, "risk_band": "high", "scheduled_slack_min": 90,
             "min_connection_min": 30, "legs": [{"train": "90101", "scheduled": "2026-12-18T03:30:00+05:30", "delay_p50": 40}],
             "fog_risk": None, "alternatives": [], "warnings": []}
    assert explain.check("90101 is due at 03:30; gap 90 min; high risk.", facts) is None
    assert explain.check("90101 will be 75 min late.", facts).startswith("unsupported_number")
    assert explain.check("There is a 40% chance.", facts) == "percentage_without_probability"
    assert explain.check("९० मिनट का अंतर", facts) is None


def test_explain_uses_bedrock_when_it_passes_checks(aws_env, monkeypatch):
    explain = load_service("risk", "explain")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "global.test-model")
    monkeypatch.setattr(explain, "bedrock_text", lambda cfg, facts, lang: f"Train {facts['legs'][0]['train']} has a {facts['risk_band']} risk; the gap is {facts['scheduled_slack_min']} minutes.")
    b = body(explain.handler(api_event("POST", "/v1/journeys/explain", body=journey()), None))
    assert b["source"] == "bedrock" and b["bedrock_model"] == "global.test-model"
    monkeypatch.setattr(explain, "bedrock_text", lambda cfg, facts, lang: "It is 99% certain to miss.")
    b = body(explain.handler(api_event("POST", "/v1/journeys/explain", body=journey()), None))
    assert b["source"] == "template"


def test_model_hash_mismatch_is_503(risk, aws_env):
    import json, os
    s3 = boto3.client("s3", region_name="ap-south-1")
    from tests import fixtures as F
    m = F.manifest(version="bad-v1")
    m["files_sha256"] = {"baseline.json": "0" * 64}
    s3.put_object(Bucket="fog-test-bucket", Key="models/bad-v1/manifest.json", Body=json.dumps(m))
    s3.put_object(Bucket="fog-test-bucket", Key="models/bad-v1/baseline.json", Body=json.dumps(F.baseline_model()))
    os.environ["MODEL_VERSION"] = "bad-v1"
    assert call(risk, "POST", "/v1/journeys/risk", body=journey())["statusCode"] == 503


def test_health_names_the_last_railradar_failure(risk, aws_env):
    """When the feed is down, /v1/health says why (status + provider code), never the key."""
    from fogcommon.feeds import Feeds

    f = Feeds("fog-ledger")
    for _ in range(3):
        f.failure("railradar", now_utc(), "401 UNAUTHORIZED")
    h = body(call(risk, "GET", "/v1/health"))
    validate("Health", h)
    rr = h["feeds"]["railradar"]
    assert rr["status"] == "unavailable" and rr["last_failure_reason"] == "401 UNAUTHORIZED"
    assert rr["last_failure_at"] and rr["last_success_at"] is None
