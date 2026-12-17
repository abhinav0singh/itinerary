"""SYNTHETIC corridor fixtures for tests and the local mock API. Train numbers 9xxxx do
not exist; nothing here is a real timetable or a real result."""

ALL_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
TT_VERSION = "synthetic-2026-12-16-0000"


def _train(number, name, origin, stops, verified=True, days=ALL_DAYS):
    items = [{"train": number, "seq": 0, "name": name, "origin": origin, "verified": verified,
              "running_days": days, "latest_observed_run": "2026-12-15", "timetable_version": TT_VERSION,
              "category": "Express"}]
    for i, (code, name_, arr, dep, arr_d, dep_d, km) in enumerate(stops, start=1):
        it = {"train": number, "seq": i, "station_code": code, "station_name": name_,
              "arr_day_offset": arr_d, "dep_day_offset": dep_d, "distance_km": km}
        if arr:
            it["sched_arr"] = arr
        if dep:
            it["sched_dep"] = dep
        items.append(it)
    return items


def timetable_items():
    t = []
    t += _train("90101", "SYNTHETIC Delhi–Lucknow Exp", "NDLS", [
        ("NDLS", "New Delhi", None, "22:00", 0, 0, 0),
        ("CNB", "Kanpur Central", "03:30", "03:40", 1, 1, 440),
        ("LKO", "Lucknow Charbagh", "05:10", None, 1, 1, 512),
    ])
    t += _train("90202", "SYNTHETIC Kanpur–Varanasi Exp", "CNB", [
        ("CNB", "Kanpur Central", None, "05:00", 0, 0, 0),
        ("PRYJ", "Prayagraj Jn", "07:45", "07:55", 0, 0, 195),
        ("BSB", "Varanasi Jn", "10:30", None, 0, 0, 330),
    ])
    t += _train("90303", "SYNTHETIC Delhi–Varanasi Mail", "NDLS", [
        ("NDLS", "New Delhi", None, "23:00", 0, 0, 0),
        ("CNB", "Kanpur Central", "04:40", "04:50", 1, 1, 440),
        ("BSB", "Varanasi Jn", "11:00", None, 1, 1, 770),
    ])
    t += _train("90404", "SYNTHETIC Kanpur–Varanasi Intercity", "CNB", [
        ("CNB", "Kanpur Central", None, "08:00", 0, 0, 0),
        ("BSB", "Varanasi Jn", "13:30", None, 0, 0, 330),
    ])
    t += _train("90505", "SYNTHETIC Unverified Passenger", "CNB", [
        ("CNB", "Kanpur Central", None, "06:30", 0, 0, 0),
        ("BSB", "Varanasi Jn", "14:00", None, 0, 0, 330),
    ], verified=False)
    return t


def baseline_model():
    return {
        "delay": {
            "90101|CNB|arr": {"p10": 5, "p50": 40, "p90": 150, "n": 7, "as_of": "2026-12-15"},
            "90202|CNB|dep": {"p10": 0, "p50": 5, "p90": 25, "n": 7, "as_of": "2026-12-15"},
            "90303|CNB|arr": {"p10": 0, "p50": 30, "p90": 120, "n": 7, "as_of": "2026-12-15"},
            "90404|CNB|dep": {"p10": 0, "p50": 3, "p90": 15, "n": 7, "as_of": "2026-12-15"},
        },
        "default_delay": {"p10": None, "p50": None, "p90": None},
        "b1": {"intercept": 0.5, "slack": -0.03, "leg1_delay": 0.04},
        "b1_live": {"intercept": -0.4, "coef": {"sched_slack_run_min": -0.032, "live_delay": 0.031, "hrs_to_change": 0.046,
                                                "live_x_hrs": -0.0007, "l1_med7": 0.015, "l2_med7": -0.016}},
    }


def manifest(version="baseline-test", cap="band", pairs=None, fog=False):
    m = {
        "version": version,
        "engine": "baseline",
        "files": {"model": "baseline.json"},
        "evidence_cap": cap,
        "variant_caps": {"baseline": cap, "h0_live": cap},
        "gates": {"G1": "pass", "G3": "pass" if fog else "pending", "G4": "pending", "G5": "pending"},
        "git_commit": "test",
        "data_hash": "synthetic",
        "created_at": "2026-12-16T00:00:00+00:00",
        "synthetic": True,
    }
    if pairs is not None:
        m["pairs"] = pairs
    if fog:
        m["fog_proxy"] = {"intercept": -12.0, "coef": {"dewpoint_spread_min": -1.0, "rh_max": 0.12, "wind_min": -0.15,
                                                         "fog_code_any": 1.0},
                          "band_low_max": 0.2, "band_high_min": 0.5}
    return m
