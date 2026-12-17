"""Public replay files: the engine's internal document -> the API/S3 ReplayResponse.

The shape matches the frontend contract (web replay-frame.contract.ts, openapi
ReplayResponse). Every frame is self-contained and holds nothing later than its own
t; ``outcome`` is null on every frame except the last. ``assert_no_future`` is the
same check the UI runs, and the build refuses to write a file that fails it.

Internal-only fields (summary, outcome, observed_events with their future reveal
times) never leave this module except through the last frame's outcome.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Mapping

from .timeutil import from_iso, to_iso

_EVENT = {"arr": "arrival", "dep": "departure"}
_ACTION_RANK = ("alert", "all_clear", "suppressed_cap", "rate_limited", "close", "transition", "stale_hold",
                "not_confirmed", "no_signal", "hold", "no_new_evidence")


def _primary(actions: list[dict]) -> dict:
    if not actions:
        return {}
    return min(actions, key=lambda a: _ACTION_RANK.index(a["type"]) if a.get("type") in _ACTION_RANK else 99)


def _latency_params(sc: Mapping) -> dict:
    lat = sc["latency"]
    src = "placeholder" if "placeholder" in lat.get("label", "") else "E2"
    if lat["kind"] == "uniform":
        rng = {"min": lat["lo_min"], "max": lat["hi_min"]}
    else:
        rng = {"min": None, "max": None}
    return {"latency_min": rng, "latency_source": src, "missing_share": sc["missing_report_share"]}


def _journey_stops(doc: Mapping) -> list[dict]:
    """Leg 1 from boarding to the change station, leg 2 from the change station to alighting."""
    j = doc["journey"]
    out = []
    for leg in (1, 2):
        lg = j["legs"][leg - 1]
        seq = [s for s in doc["stops"] if s["leg"] == leg]
        codes = [s["station"] for s in seq]
        i0 = codes.index(lg["from"]) if lg["from"] in codes else 0
        i1 = codes.index(lg["to"]) if lg["to"] in codes else len(seq) - 1
        out += seq[i0:i1 + 1]
    return out


def to_replay_response(doc: Mapping, title: str | None = None, train_names: Mapping[str, str] | None = None,
                       selection: Mapping | None = None, station_names: Mapping[str, str] | None = None) -> dict:
    j = doc["journey"]
    train_names = train_names or {}
    station_names = station_names or {}
    obs_all = doc["observed_events"]
    frames_out = []
    n = len(doc["frames"])
    for idx, fr in enumerate(doc["frames"]):
        t = from_iso(fr["t"])
        observed = []
        for o in obs_all:
            if not o["reported"] or from_iso(o["provider_report_time"]) > t:
                continue
            rec = o.get("received_at")
            observed.append({
                "leg": o["leg"], "station": o["station_code"], "event": _EVENT[o["kind"]],
                "event_time": o["event_time"], "delay_min": o["delay_min"],
                "reported_at": o["provider_report_time"],
                "received_at": rec if rec is not None and from_iso(rec) <= t else None,
            })
        feed = []
        for f in fr["feed"]:
            r = f["reading"]
            # gaps behind the train that are knowable at t: stops before the latest reported
            # position with no report by t
            latest_seq = max((o["seq"] for o in obs_all if o["leg"] == f["leg"] and o["reported"]
                              and from_iso(o["provider_report_time"]) <= t), default=None)
            missing = 0
            if latest_seq is not None:
                seqs_reported = {o["seq"] for o in obs_all if o["leg"] == f["leg"] and o["reported"]
                                 and from_iso(o["provider_report_time"]) <= t}
                seqs_all = {o["seq"] for o in obs_all if o["leg"] == f["leg"] and o["seq"] < latest_seq}
                missing = len(seqs_all - seqs_reported)
            feed.append({
                "leg": f["leg"],
                "delay_min": r["delay_min"] if r else None,
                "last_station": r["station_code"] if r else None,
                "reported_at": r["provider_report_time"] if r else None,
                "received_at": r["receipt_time"] if r else None,
                "age_min": r["age_min"] if r else None,
                "age_basis": r["age_basis"] if r else "unknown",
                "fresh": bool(r and r["fresh"]),
                "missing_reports": missing,
                "polled": f["polled"],
            })
        m = fr["model"]
        acts = fr["alert"]["actions"]
        fare = None
        if m is not None:
            fare = {
                "prediction_time": fr["t"], "horizon": m["horizon"], "evidence_level": m["evidence_level"],
                "miss_probability": m["miss_probability"], "risk_band": m["risk_band"],
                # facts level backs no range (V4 evidence ladder): ranges are withheld
                "legs": [dict(leg=i + 1, **({k: None for k in lr} if m["evidence_level"] == "facts" else lr))
                         for i, lr in enumerate(m["legs"])],
                "forecast_age_min": fr["forecast"]["age_min"] if fr["forecast"] else None,
                "evidence_key": fr["evidence"]["key"],
                "new_evidence": not any(a.get("type") == "no_new_evidence" for a in acts),
                "warnings": m.get("warnings", []),
            }
        pa = _primary(acts)
        alert = {"state": fr["alert"]["state"], "action": pa.get("type", "none"),
                 "transition": pa.get("transition"), "alert_id": pa.get("alert_id"), "reason": pa.get("reason")}
        outcome = None
        if idx == n - 1 and doc["outcome"].get("missed") is not None:
            oc = doc["outcome"]
            outcome = {"connection": "missed" if oc["missed"] else "connected",
                       "leg1_arrival": oc["leg1_actual_arr_change"], "leg2_departure": oc["leg2_departure_change"],
                       "margin_min": oc["margin_after_mct_min"], "label_quality": oc["label_quality"],
                       "leg2_departure_basis": oc["leg2_departure_basis"]}
        frames_out.append({"t": fr["t"], "phase": fr["phase"], "observed": observed, "feed": feed,
                           "fare": fare, "alert": alert, "outcome": outcome})

    legs = j["legs"]
    sc = doc["scenario"]
    resp = {
        "replay_id": doc["replay_id"],
        "banner": doc["banner"],
        "scenario": sc["name"],
        "seed": doc["seed"],
        "journey": {
            "title": title or (f"{station_names.get(legs[0]['from'], legs[0]['from'])} to "
                               f"{station_names.get(legs[1]['to'], legs[1]['to'])} via "
                               f"{station_names.get(j['change_station'], j['change_station'])}"),
            "service_date": j["service_date"],
            "change": j["change_station"],
            "scheduled_slack_min": j["sched_slack_min"],
            "min_connection_min": 30,
            "connection_time": j["sched_dep_change"],
            "legs": [{"leg": l["leg"], "train": l["train"], "train_name": train_names.get(l["train"], l["train"]),
                      "from": l["from"], "to": l["to"], "label_quality": j["label_quality"]} for l in legs],
        },
        "scenario_params": _latency_params(sc),
        "window": {"start": doc["timeline"]["start"], "end": doc["timeline"]["end"], "step_min": doc["polling"]["tick_min"]},
        "stops": [dict({k: s[k] for k in ("leg", "station", "sched_arr", "sched_dep")},
                       name=station_names.get(s["station"])) for s in _journey_stops(doc)],
        "selection": dict(selection) if selection else {"window": doc["window"], "rule": "unspecified", "chosen_at": None},
        "model_version": doc["model_version"],
        "synthetic": doc["synthetic"],
        "provenance": {"engine_version": doc["engine_version"], "alerts_impl": doc["alerts_impl"],
                       "run_id": doc["run_id"], "polling_policy": doc["polling"]["policy"],
                       "age_definition": doc["age_definition"], "input_hashes": doc["input_hashes"],
                       "scenario": sc},
        "frames": frames_out,
    }
    assert_no_future(resp)
    return resp


_TIME_KEYS = ("event_time", "reported_at", "received_at", "prediction_time")


def assert_no_future(resp: Mapping) -> None:
    """Every timestamp inside a frame is <= that frame's t; outcome only on the last frame."""
    frames = resp["frames"]
    for i, fr in enumerate(frames):
        t = from_iso(fr["t"])

        def walk(x, path):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k in _TIME_KEYS and v is not None and from_iso(v) > t:
                        raise AssertionError(f"frame {i} ({fr['t']}): {path}.{k}={v} is after t")
                    walk(v, f"{path}.{k}")
            elif isinstance(x, list):
                for j, v in enumerate(x):
                    walk(v, f"{path}[{j}]")

        walk({k: v for k, v in fr.items() if k != "outcome"}, "frame")
        if fr["outcome"] is not None and i != len(frames) - 1:
            raise AssertionError(f"outcome present on frame {i}, not the last")


def frames_until(resp: Mapping, t: datetime | str) -> dict:
    """API helper for GET /v1/replays/{id}?t= : the response truncated to frames with frame.t <= t."""
    t = from_iso(t) if isinstance(t, str) else t
    out = dict(resp)
    out["frames"] = [f for f in resp["frames"] if from_iso(f["t"]) <= t] or resp["frames"][:1]
    return out


def write_response(resp: Mapping, out_dir: str) -> str:
    d = os.path.join(out_dir, resp["replay_id"])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{resp['scenario']}.json")
    with open(path, "w") as f:
        json.dump(resp, f, separators=(",", ":"))
    return path
