"""POST /v1/journeys/explain — plain-language explanation in English or Hindi (R8).

The risk is recomputed server-side from the journey request (clients cannot inject fields),
then Amazon Bedrock (Converse API, Claude via India/global cross-Region inference) rewords
*only* the response fields. Guardrails, all deterministic:
  * every number in the model's text must already appear in the response fields;
  * no percentage unless the evidence level is 'probability';
  * fog must not be called a visibility forecast;
  * on any failure, timeout or check failure the deterministic template is returned
    (source='template'), so the endpoint never depends on Bedrock being up.
"""

from __future__ import annotations

import json
import re
from typing import Optional, Set

from fare.timesem import now_utc, parse
from fogcommon import aws, log
from fogcommon.config import Config
from fogcommon.context import deps as load_deps
from fogcommon.http import ApiError, json_body, respond
from fogcommon.messages import explanation
from fogcommon.riskcore import compute, validate_request

from app import dispatch

SYSTEM = (
    "You explain train connection risk to a passenger. Rewrite the JSON facts you are given as 2-4 short, "
    "calm sentences in {lang_name}. Rules: use only facts present in the JSON; do not invent numbers, times, "
    "trains or causes; give a percentage only if miss_probability is not null, otherwise describe risk_band "
    "(low/medium/high) or say the evidence is insufficient; if fog_risk is present, call it fog risk estimated "
    "from forecast humidity and wind, never a visibility forecast; mention that seat availability is not "
    "checked if you mention an alternative. Output plain text only."
)
LANG_NAME = {"en": "English", "hi": "Hindi (Devanagari script)"}
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
NUM = re.compile(r"\d+(?:\.\d+)?")


def _facts(r: dict) -> dict:
    """The subset of the response the model may see."""
    def leg(l):
        return {k: l.get(k) for k in ("leg", "train", "train_name", "at", "event", "scheduled", "delay_p10", "delay_p50", "delay_p90", "label_quality", "run_status")} | {
            "live": {k: (l.get("live") or {}).get(k) for k in ("delay_min", "age_min", "age_basis", "fresh")}
        }

    return {
        "evidence_level": r["evidence_level"],
        "miss_probability_percent": None if r["miss_probability"] is None else round(100 * r["miss_probability"]),
        "risk_band": r["risk_band"],
        "scheduled_slack_min": r["scheduled_slack_min"],
        "min_connection_min": r.get("min_connection_min", 30),
        "legs": [leg(l) for l in r["legs"]],
        "fog_risk": None if not r.get("fog_risk") else {"band": r["fog_risk"]["band"], "driver": r["fog_risk"]["driver"]},
        "alternatives": [{k: a[k] for k in ("leg2_train", "depart", "risk_band")} for a in r["alternatives"][:2]],
        "warnings": r["warnings"],
    }


def _allowed_numbers(facts: dict) -> Set[str]:
    out: Set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, bool) or v is None:
            return
        elif isinstance(v, (int, float)):
            out.add(str(round(v)))
            out.add(str(abs(round(v))))
        elif isinstance(v, str):
            if re.match(r"^\d{4}-\d{2}-\d{2}T", v):
                dt = parse(v)
                out.update({dt.strftime("%H:%M"), dt.strftime("%H"), dt.strftime("%M"), str(dt.hour), str(dt.day), str(dt.minute)})
            for n in NUM.findall(v):
                out.add(n)

    walk(facts)
    return out


def check(text: str, facts: dict) -> Optional[str]:
    """Return a reason string if the generated text breaks a rule, else None."""
    t = text.translate(DEVANAGARI_DIGITS)
    allowed = _allowed_numbers(facts)
    for m in re.finditer(r"\d{1,2}:\d{2}|\d+(?:\.\d+)?", t):
        tok = m.group(0)
        if tok not in allowed and tok.split(".")[0] not in allowed:
            return f"unsupported_number:{tok}"
    if facts["miss_probability_percent"] is None and ("%" in t or "percent" in t.lower() or "प्रतिशत" in t):
        return "percentage_without_probability"
    if re.search(r"visibility forecast|दृश्यता का पूर्वानुमान है", t, re.I) and "not a visibility forecast" not in t.lower():
        return "visibility_claim"
    if not t.strip() or len(t) > 1200:
        return "length"
    return None


def bedrock_text(cfg: Config, facts: dict, lang: str) -> Optional[str]:
    if not cfg.bedrock_model_id:
        return None
    client = aws.client("bedrock-runtime", cfg.bedrock_region)
    r = client.converse(
        modelId=cfg.bedrock_model_id,
        system=[{"text": SYSTEM.format(lang_name=LANG_NAME[lang])}],
        messages=[{"role": "user", "content": [{"text": json.dumps(facts, ensure_ascii=False)}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.2},
    )
    parts = r["output"]["message"]["content"]
    return "".join(p.get("text", "") for p in parts).strip()


def explain(event, cfg: Config):
    body = json_body(event)
    lang = body.get("lang", "en")
    req = validate_request(body)
    now = now_utc()
    res = compute(req, now, load_deps(cfg, now))
    r = res.response
    facts = _facts(r)
    text, source, reason = None, "template", None
    try:
        text = bedrock_text(cfg, facts, lang)
        if text is not None:
            reason = check(text, facts)
            if reason is None:
                source = "bedrock"
    except Exception as e:  # noqa: BLE001
        reason = f"bedrock_error:{type(e).__name__}"
    if source != "bedrock":
        text = explanation(r, lang)
    log.event("explain", journey_id=r["journey_id"], source=source, reason=reason, lang=lang)
    log.metric("ExplainSource", 1, Source=source)
    return respond(200, {
        "journey_id": r["journey_id"], "lang": lang, "text": text, "source": source,
        "bedrock_model": cfg.bedrock_model_id if source == "bedrock" else None,
        "model_version": r["model_version"], "evidence_level": r["evidence_level"],
    })


def handler(event, context):
    return dispatch(event, {("POST", "/v1/journeys/explain"): explain})
