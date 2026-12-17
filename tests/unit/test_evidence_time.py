from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from fare.evidence import EvidenceBasis, evidence_key, forecast_content_hash, latest_live_report_time, new_evidence
from fare import timesem as ts


def test_evidence_key_ignores_nothing_but_new_evidence_ignores_model_version():
    b = EvidenceBasis(("2026-12-18T10:00:00+00:00", None), "abc", None)
    assert evidence_key(b, "v1") != evidence_key(b, "v2")
    assert new_evidence(b, b) == (False, False)


def test_new_evidence_components():
    a = EvidenceBasis(("2026-12-18T10:00:00+00:00", None), "abc", None)
    b = EvidenceBasis(("2026-12-18T10:20:00+00:00", None), "abc", None)
    c = EvidenceBasis(("2026-12-18T10:00:00+00:00", None), "def", None)
    assert new_evidence(a, b) == (True, False)
    assert new_evidence(a, c) == (False, True)
    assert new_evidence(None, a) == (True, True)
    assert new_evidence(None, EvidenceBasis()) == (False, False)


def test_forecast_hash_ignores_fetch_metadata_and_order_and_decimal():
    rows = [
        {"point_id": "LKO", "valid_time": "2026-12-18T00:00:00+00:00", "rh": 97.0, "fetched_at": "x"},
        {"point_id": "DLI", "valid_time": "2026-12-18T00:00:00+00:00", "rh": 91.2, "fetched_at": "x"},
    ]
    rows2 = [
        {"point_id": "DLI", "valid_time": "2026-12-18T00:00:00+00:00", "rh": Decimal("91.2"), "fetched_at": "y"},
        {"point_id": "LKO", "valid_time": "2026-12-18T00:00:00+00:00", "rh": Decimal("97"), "fetched_at": "y"},
    ]
    assert forecast_content_hash(rows) == forecast_content_hash(rows2)
    rows2[0]["rh"] = Decimal("91.3")
    assert forecast_content_hash(rows) != forecast_content_hash(rows2)


def test_latest_report_time_compares_instants_across_offsets():
    b = EvidenceBasis(("2026-12-18T15:00:00+05:30", "2026-12-18T10:00:00+00:00"))
    assert latest_live_report_time(b) == "2026-12-18T10:00:00+00:00"


def test_parse_rejects_naive_and_converts():
    with pytest.raises(ValueError):
        ts.parse("2026-12-18T10:00:00")
    assert ts.to_utc_iso("2026-12-18T15:30:00+05:30") == "2026-12-18T10:00:00+00:00"
    assert ts.to_ist_iso("2026-12-18T10:00:00Z") == "2026-12-18T15:30:00+05:30"


def test_live_age_prefers_provider_time_and_labels_basis():
    t = "2026-12-18T10:30:00+00:00"
    a = ts.live_age(t, "2026-12-18T10:00:00+00:00", "2026-12-18T10:05:00+00:00")
    assert a.minutes == 30 and a.basis == "since_report"
    a = ts.live_age(t, None, "2026-12-18T10:05:00+00:00")
    assert a.minutes == 25 and a.basis == "since_received"
    assert ts.live_age(t, None, None).basis == "unknown"


def test_forecast_age_and_freshness_rule():
    t = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)
    a = ts.forecast_age(t, None, t - timedelta(hours=5))
    assert a.basis == "since_fetched" and ts.forecast_freshness(a) == "fresh"
    assert ts.forecast_freshness(ts.forecast_age(t, t - timedelta(hours=7), None)) == "aging"
    assert ts.forecast_freshness(ts.forecast_age(t, None, t - timedelta(hours=13))) == "stale"
    assert ts.forecast_freshness(ts.Age(None, "unknown")) == "stale"
