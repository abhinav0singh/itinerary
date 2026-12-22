"""Fill the generated blocks of README.md from the saved reports.

CLAUDE.md rule 1: no number in the docs is typed by hand. Every figure in README.md sits
between `<!-- gen:<name> -->` and `<!-- /gen:<name> -->` markers and is written here from
files under reports/. Run after any report changes:

    python tools/render_readme.py          # rewrite README.md in place
    python tools/render_readme.py --check  # exit 1 if README.md is out of date (used by tests)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
README = ROOT / "README.md"


def _load(name: str) -> dict:
    return json.loads((REPORTS / name).read_text())


def _n(x: float) -> str:
    return f"{int(x):,}"


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _f(x: float, d: int = 3) -> str:
    return f"{x:.{d}f}"


def block_problem() -> str:
    dev = _load("g1_audit.json")["dev_window"]
    pop = _load("population_summary.json")
    rate = dev["missed"] / dev["labelled_pair_days"]
    exact_rate = dev["exact_missed"] / dev["exact_pair_days"]
    return (
        f"In our corridor data, **{_n(pop['pairs'])} train pairs** can be joined at "
        f"{len(pop['by_station'])} change stations. Across the development data (leg-2 dates 8 Feb 2025 to 15 Jan 2026), **{_n(dev['missed'])} of "
        f"{_n(dev['labelled_pair_days'])} labelled pair-days ({_pct(rate)})** missed the 30-minute "
        f"change; on pairs where both trains' times are recorded exactly it was "
        f"**{_n(dev['exact_missed'])} of {_n(dev['exact_pair_days'])} ({_pct(exact_rate)})**."
    )


def block_data() -> str:
    se = _load("stop_events_checks.json")
    pop = _load("population_summary.json")
    rows = [
        ("Stop events kept after checks", _n(se["rows_out"])),
        ("Train runs kept", _n(se["runs_out"])),
        ("Runs dropped by checks", _n(se["runs_dropped"])),
        ("Trains calling on the corridor", _n(se["corridor_trains"])),
        ("Frozen journey pairs", _n(pop["pairs"])),
        ("…with exact labels", _n(pop["by_label_quality"]["exact"])),
        ("…with approximate labels", _n(pop["by_label_quality"]["approximate"])),
    ]
    out = ["| Item | Value |", "|---|---|"]
    out += [f"| {a} | {b} |" for a, b in rows]
    out.append("")
    out.append("Pairs by change station: " + ", ".join(
        f"{k} {_n(v)}" for k, v in sorted(pop["by_station"].items(), key=lambda kv: -kv[1])) + ".")
    out.append("")
    out.append("Sources: `reports/stop_events_checks.json`, `reports/population_summary.json`.")
    return "\n".join(out)


def block_gates() -> str:
    g1 = _load("g1_audit.json")
    g3 = _load("g3_fogproxy.json")
    fare = _load("fare_dev_gates.json")
    out = ["| Gate | Rule | Result |", "|---|---|---|"]
    out.append(f"| G1 data audit | enough pairs, labelled pair-days and missed events | "
               f"**{'PASS' if g1['G1_pass'] else 'FAIL'}** |")
    out.append(f"| G3 fog proxy | {g3['rule']} | **{'PASS' if g3['G3_pass'] else 'FAIL'}** "
               f"(Brier skill {_f(g3['brier_skill'])}, hit rate {_pct(g3['check_scores']['hit_rate'])}, "
               f"FAR {_pct(g3['check_scores']['far'])}) |")
    for h in ("H3", "H1", "H0"):
        gx = fare["horizons"][h]["gates"]
        out.append(f"| G4 / G5 at {h} | see below | G4 **{gx['G4'].upper()}**, G5 **{gx['G5'].upper()}** "
                   f"→ shows **{gx['evidence_level']}** |")
    out.append("")
    out.append(f"- G4: {fare['gate_rules']['G4']}.")
    out.append(f"- G5: {fare['gate_rules']['G5']}.")
    out.append("")
    out.append("FARE vs the best baseline on exact pairs (Brier, lower is better; 95% date-bootstrap CI of the difference):")
    out.append("")
    out.append("| Horizon | Pair-days | FARE (calibrated) | Best baseline | Difference [95% CI] | ECE FARE |")
    out.append("|---|---|---|---|---|---|")
    for h in ("H3", "H1", "H0"):
        ex = fare["horizons"][h]["exact"]
        vs = ex["vs_best_baseline"]
        bb = ex["best_baseline"]
        out.append(f"| {h} | {_n(ex['n'])} | {_f(ex['brier']['p_cal'])} | {_f(ex['brier'][bb])} "
                   f"({bb.replace('p_', '').upper()}) | {vs['diff']:+.3f} [{vs['lo']:+.3f}, {vs['hi']:+.3f}] "
                   f"| {_f(ex['ece']['p_cal'])} |")
    out.append("")
    out.append("Sources: `reports/g1_audit.json`, `reports/g3_fogproxy.json`, `reports/fare_dev_gates.json`.")
    return "\n".join(out)


def block_weather() -> str:
    w = _load("weather_ablation.json")
    out = ["| Horizon | MAE without weather (min) | MAE with weather (min) | Weather helps |", "|---|---|---|---|"]
    for h, v in w["horizons"].items():
        s = v["summary"]
        out.append(f"| {h} | {_f(s['no_weather']['mae'], 1)} | {_f(s['weather']['mae'], 1)} | "
                   f"{'yes' if v['weather_helps'] else 'no'} |")
    out.append("")
    out.append("Source: `reports/weather_ablation.json`.")
    return "\n".join(out)


def block_alerts() -> str:
    a = _load("alert_eval_dev_baseline.json")
    t = a["targets"]
    keys = [("lead_time_median_min", "Median warning lead (min)", lambda x: _f(x, 0)),
            ("missed_disruption_rate", "Missed disruptions", _pct),
            ("false_alert_rate", "False alerts", _pct),
            ("alerts_per_journey", "Alerts per journey", lambda x: _f(x, 2)),
            ("flip_flop_share", "Flip-flops", _pct),
            ("api_calls_per_journey", "Feed calls per journey", lambda x: _f(x, 1))]
    head = "| Scenario | " + " | ".join(lbl for _, lbl, _ in keys) + " |"
    out = [head, "|" + "---|" * (len(keys) + 1)]
    for sc, v in a["results"]["a4"].items():
        m = v["exact"]["metrics"]
        out.append(f"| {sc} | " + " | ".join(fmt(m[k]["median"]) for k, _, fmt in keys) + " |")
    tgt = ", ".join(f"{k} {v['op']} {v['value']}" for k, v in t.items())
    out.append("")
    out.append(f"Model `{a['model_version']}`, A4 polling policy, exact pairs, {a['window']['start']} to "
               f"{a['window']['end']}, median over seeds {', '.join(map(str, a['seeds']))}; "
               f"{_n(a['n_replays'])} replays in total. Targets from the spec: {tgt}.")
    out.append("")
    out.append("Source: `reports/alert_eval_dev_baseline.json` (written by `eval/run_replays.py`).")
    return "\n".join(out)


def block_alert_fix() -> str:
    ci = {(r["run"], r["policy"], r["scenario"]): r for r in json.loads((REPORTS / "ari/stage2/rate_ci.json").read_text())}
    cfg = json.loads((REPORTS / "ari/stage2/E3cfg_baseline_B01.manifest.json").read_text())["config"]

    def cell(name: str, which: str) -> dict:
        d = json.loads((REPORTS / f"ari/stage2/{name}.vsA00.json").read_text())
        return d[which]["a4"]["base"]["exact"]["median_over_seeds"]

    rows = [("baseline-v1", "current rule (2 live reports)", cell("E3_baseline_B01", "ref_cells"), ci[("E1_baseline_A00", "a4", "base")]),
            ("baseline-v1", "B01 (1 fresh live report)", cell("E3_baseline_B01", "cand_cells"), ci[("E3cfg_baseline_B01", "a4", "base")]),
            ("fare-v1", "current rule (2 live reports)", cell("E3_fare_B01", "ref_cells"), None),
            ("fare-v1", "B01 (1 fresh live report)", cell("E3_fare_B01", "cand_cells"), None)]
    out = ["| Model | Escalation rule | Missed disruptions | 95% CI (pooled, date-clustered) | False alerts | Median warning lead (min) |",
           "|---|---|---|---|---|---|"]
    for model, rule, m, c in rows:
        cis = f"{_pct(c['pooled_missed_rate'])} [{_pct(c['ci95_date_clustered'][0])}, {_pct(c['ci95_date_clustered'][1])}]" if c else "n/a"
        out.append(f"| {model} | {rule} | {_pct(m['missed_disruption_rate'])} | {cis} | {_pct(m['false_alert_rate'])} | {_f(m['lead_time_median_min'], 0)} |")
    out.append("")
    out.append(f"A4 polling, base feed scenario, exact pairs, {cfg['start']} to {cfg['end']}, median over seeds "
               f"{cfg['seeds'].replace(',', ', ')}. Development data only, used to choose the rule, so not an independent test.")
    out.append("")
    out.append("Sources: `reports/ari/stage2/rate_ci.json`, `reports/ari/stage2/E3_baseline_B01.vsA00.json`, "
               "`reports/ari/stage2/E3_fare_B01.vsA00.json` (written by `eval/ari/experiment.py` and `eval/ari/rate_ci.py`).")
    return "\n".join(out)


BLOCKS = {
    "problem": block_problem,
    "data": block_data,
    "gates": block_gates,
    "weather": block_weather,
    "alerts": block_alerts,
    "alert_fix": block_alert_fix,
}


def render(text: str) -> str:
    for name, fn in BLOCKS.items():
        pat = re.compile(rf"(<!-- gen:{name} -->\n).*?(\n<!-- /gen:{name} -->)", re.S)
        if not pat.search(text):
            raise SystemExit(f"README.md has no gen:{name} block")
        body = fn()
        text = pat.sub(lambda m: m.group(1) + body + m.group(2), text)
    return text


def main() -> int:
    cur = README.read_text()
    new = render(cur)
    if "--check" in sys.argv:
        if new != cur:
            print("README.md is out of date: run python tools/render_readme.py")
            return 1
        return 0
    README.write_text(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
