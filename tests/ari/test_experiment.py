"""Synthetic tests for the stage-2 harness: variants patch only what they name, B01 changes
escalation only, the protected window is refused first, attribution stages are exclusive."""
from __future__ import annotations

import datetime as dt
from datetime import timedelta, timezone

import pytest

from eval.ari import experiment as X
from eval.ari.attribution import STAGES, flags, stage
from eval.ari.isolation import IsolationError
from fare import alerts, polling
from fare.alerts import AlertConfig, Observation, initial_state, step
from fare.evidence import EvidenceBasis

T0 = dt.datetime(2026, 1, 5, 6, 0, tzinfo=timezone.utc)


@pytest.fixture
def restore():
    saved = (alerts._streak_satisfied, polling.is_fresh, polling.effective_interval)
    yield
    alerts._streak_satisfied, polling.is_fresh, polling.effective_interval = saved


def _obs(minute, band, report_minute, fresh=True):
    rt = (T0 + timedelta(minutes=report_minute)).isoformat()
    return Observation(t=T0 + timedelta(minutes=minute), p=None, band=band, evidence_level="band",
                       kind="live", basis=EvidenceBasis(live_report_times=(rt, None)), fresh=fresh,
                       model_version="m")


def _run(seq):
    s = initial_state(confirmed=True)
    out = []
    for o in seq:
        s, acts = step(s, o, AlertConfig())
        out.append([a.type for a in acts])
    return s, out


def test_parse_variant_union_and_conflict():
    assert X.parse_variant("A00") == {}
    assert X.parse_variant("B01+B04") == {"esc_min_live": 1, "fresh_mult": 2.0}
    with pytest.raises(SystemExit):
        X.parse_variant("B03+B04")
    with pytest.raises(SystemExit):
        X.parse_variant("B99")


def test_original_needs_two_reports_15_min_apart(restore):
    s, acts = _run([_obs(0, "high", -5)])
    assert s.state == "elevated" and "alert" not in acts[0]
    s, acts = _run([_obs(0, "high", -5), _obs(5, "high", 0)])           # 5-min span
    assert "alert" not in acts[1]
    s, acts = _run([_obs(0, "high", -5), _obs(15, "high", 10)])         # 15-min span
    assert "alert" in acts[1]


def test_b01_single_qualifying_reading_alerts(restore):
    X.apply_variant(X.parse_variant("B01patch"))
    s, acts = _run([_obs(0, "high", -5)])
    assert "alert" in acts[0] and s.state == "alerted"


def test_b01_does_not_alert_on_stale_or_old_or_medium(restore):
    X.apply_variant(X.parse_variant("B01patch"))
    assert "alert" not in _run([_obs(0, "high", -5, fresh=False)])[1][0]
    assert "alert" not in _run([_obs(0, "medium", -5)])[1][0]
    s, acts = _run([_obs(0, "low", -5), _obs(15, "high", -5)])          # same report: not new
    assert acts[1] == ["no_new_evidence"]


def test_b01_leaves_clearing_unchanged(restore):
    base_seq = [_obs(0, "high", -5), _obs(15, "high", 10), _obs(30, "low", 25)]
    s_orig, a_orig = _run(base_seq)
    assert s_orig.state == "alerted"                                    # one Low does not clear
    X.apply_variant(X.parse_variant("B01patch"))
    s1, a1 = _run([_obs(0, "high", -5), _obs(30, "low", 25)])
    assert s1.state == "alerted"                                        # still needs two Lows
    s2, a2 = _run([_obs(0, "high", -5), _obs(30, "low", 25), _obs(35, "low", 30)])
    assert s2.state == "cleared"                                        # two distinct, no span, as before


def test_b02_drops_span_only(restore):
    X.apply_variant(X.parse_variant("B02"))
    assert "alert" not in _run([_obs(0, "high", -5)])[1][0]
    assert "alert" in _run([_obs(0, "high", -5), _obs(5, "high", 0)])[1][1]


def test_fresh_mult_and_poll15(restore):
    assert polling.is_fresh(70, 120) is False
    X.apply_variant({"fresh_mult": 1.5})
    assert polling.is_fresh(70, 120) is True and polling.is_fresh(95, 120) is False
    assert polling.effective_interval(300) == 120.0
    X.apply_variant({"poll15": True})
    assert polling.effective_interval(300) == 15.0 and polling.effective_interval(900) is None


def test_shadow_model_reexpresses_internal_score():
    from fare.model_api import LegRange, RiskOutput

    class M:
        version = "m"

        def evaluate(self, ctx):
            return RiskOutput("H1", False, False, "facts", None, None,
                              (LegRange(None, None, None),) * 2, "m", p_internal=0.7)
    a = X.ShadowModel(M(), "band_internal").evaluate(None)
    assert a.evidence_level == "band" and a.band == "high" and a.p is None
    b = X.ShadowModel(M(), "prob_no_single").evaluate(None)
    assert b.evidence_level == "probability" and b.p == 0.7
    assert "p_internal" not in b.to_json() and "0.7" not in str(a.to_json())


def test_protected_window_refused_before_any_file(tmp_path, monkeypatch):
    import pandas as pd
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read")))
    with pytest.raises(IsolationError):
        X.main(["--exp", "t", "--model", "baseline", "--model-dir", str(tmp_path), "--stop-events",
                str(tmp_path / "x.parquet"), "--start", "2026-01-10", "--end", "2026-01-20",
                "--out", str(tmp_path / "o")])
    assert not (tmp_path / "o").exists()


def _rec(first, **counts):
    return {"first_alert_min_before": first, "missed": True,
            "attr": {"counts": counts, "max_esc": counts.pop("esc", 0)}}


def test_attribution_stages_are_exclusive_and_ordered():
    assert stage(_rec(90)) == "detected" and stage(_rec(30)) == "late"
    assert stage(_rec(None)) == "S1_no_signal"
    assert stage(_rec(None, signal=3)) == "S2_never_high"
    assert stage(_rec(None, signal=3, high=1)) == "S3_high_not_qualifying"
    assert stage(_rec(None, signal=3, high=1, high_live_fresh_new=1, esc=1)) == "S4_single_qualifying"
    assert stage(_rec(None, signal=3, high=2, high_live_fresh_new=2, esc=2)) == "S5_streak_not_sent"
    assert len(set(STAGES)) == 7
    assert "leg2_never_fresh" in flags(_rec(None, live_fresh=1, leg1_fresh=1, used_live=1))


def _run_cfg(seq, cfg):
    s = initial_state(confirmed=True)
    out = []
    for o in seq:
        s, acts = step(s, o, cfg)
        out.append([a.type for a in acts])
    return s, out


def test_config_default_is_original_rule():
    assert AlertConfig().escalate_min_live_reports == 2


def test_config_b01_matches_patch_form(restore):
    seqs = [[_obs(0, "high", -5)], [_obs(0, "high", -5, fresh=False)], [_obs(0, "medium", -5)],
            [_obs(0, "high", -5), _obs(30, "low", 25)],
            [_obs(0, "high", -5), _obs(30, "low", 25), _obs(35, "low", 30)],
            [_obs(0, "low", -5), _obs(15, "high", -5)]]
    cfg = AlertConfig(escalate_min_live_reports=1)
    via_cfg = [_run_cfg(q, cfg) for q in seqs]
    X.apply_variant(X.parse_variant("B01patch"))
    via_patch = [_run_cfg(q, AlertConfig()) for q in seqs]
    assert via_cfg == via_patch


def test_config_b01_clearing_identical_to_original():
    """Once alerted, the clearing ticks (Low, Low -> all clear) behave the same under both
    settings. Re-elevation after clearing is escalation, so it may differ: with 1 report the
    first High after a clear tries to alert at once (here it is rate limited)."""
    lows = [_obs(30, "low", 25), _obs(35, "low", 30), _obs(40, "high", 35), _obs(60, "low", 55)]
    a = _run_cfg([_obs(0, "high", -5), _obs(15, "high", 10)] + lows, AlertConfig())
    b = _run_cfg([_obs(0, "high", -5), _obs(15, "high", 10)] + lows, AlertConfig(escalate_min_live_reports=1))
    assert a[1][2:4] == b[1][2:4] == [['hold'], ['all_clear']]
    assert b[1][4] == ['transition', 'rate_limited'] and a[1][4] == ['transition', 'hold']


def test_rate_ci_clusters_by_date():
    from eval.ari.rate_ci import rate_ci
    recs = []
    for d, und in (("2026-01-01", 1), ("2026-01-02", 0)):
        for seed in (1, 2):
            recs.append({"policy": "a4", "scenario": "base", "missed": True, "service_date": d, "seed": seed,
                         "first_alert_min_before": None if und else 90})
    recs.append({"policy": "a4", "scenario": "base", "missed": False, "service_date": "2026-01-01",
                 "seed": 1, "first_alert_min_before": None})
    r = rate_ci(recs, "a4", "base", n_boot=200)
    assert r["pooled_missed_rate"] == 0.5 and r["service_dates"] == 2 and r["seed_runs"] == 4
    assert r["ci95_date_clustered"][0] == 0.0 and r["ci95_date_clustered"][1] == 1.0
    assert rate_ci(recs, "a4", "base", n_boot=200) == r          # deterministic
