"""Deterministic texts: alert emails and the template explanation (Bedrock fallback).

Every sentence is built only from response fields and respects the evidence ladder: a
percentage appears only at evidence level 'probability'; fog is always 'fog risk
(estimated from forecast humidity and wind)', never a visibility forecast.
"""

from __future__ import annotations

from typing import Optional, Tuple

from fare.alerts import Action
from fare.timesem import parse

BAND_EN = {"low": "low", "medium": "medium", "high": "high"}
BAND_HI = {"low": "कम", "medium": "मध्यम", "high": "अधिक"}


def _hm(iso: Optional[str]) -> str:
    if not iso:
        return "?"
    return parse(iso).strftime("%H:%M")


def _date(iso: Optional[str]) -> str:
    if not iso:
        return "?"
    return parse(iso).strftime("%d %b")


def _risk_phrase(r: dict, lang: str) -> str:
    lvl = r["evidence_level"]
    if lvl == "probability" and r.get("miss_probability") is not None:
        pct = round(100 * r["miss_probability"])
        return f"about {pct}% chance of missing the connection" if lang == "en" else f"कनेक्शन छूटने की संभावना लगभग {pct}%"
    if lvl == "band" and r.get("risk_band"):
        b = r["risk_band"]
        return f"{BAND_EN[b]} risk of missing the connection" if lang == "en" else f"कनेक्शन छूटने का जोखिम {BAND_HI[b]}"
    return "not enough evidence to estimate the risk; facts only" if lang == "en" else "जोखिम का अनुमान लगाने के लिए पर्याप्त प्रमाण नहीं; केवल तथ्य"


def explanation(r: dict, lang: str = "en") -> str:
    l1, l2 = r["legs"][0], r["legs"][1]
    at = l1["at"]
    slack = r["scheduled_slack_min"]
    parts = []
    if lang == "hi":
        parts.append(f"{l1['train']} का {at} पर पहुँचने का निर्धारित समय {_hm(l1['scheduled'])} है और {l2['train']} {_hm(l2['scheduled'])} पर निकलती है, यानी {slack} मिनट का अंतर।")
        parts.append(f"अभी: {_risk_phrase(r, 'hi')}।")
        if l1.get("delay_p50") is not None:
            parts.append(f"{l1['train']} की अनुमानित देरी {round(l1['delay_p50'])} मिनट (सीमा {round(l1['delay_p10'] or 0)}–{round(l1['delay_p90'] or 0)} मिनट)।")
        lv = l1.get("live") or {}
        if lv.get("delay_min") is not None:
            parts.append(f"लाइव जानकारी: {lv['delay_min']} मिनट देर, {round(lv['age_min'] or 0)} मिनट पुरानी।")
        fog = r.get("fog_risk")
        if fog:
            parts.append(f"कोहरे का जोखिम {BAND_HI[fog['band']]} (पूर्वानुमानित नमी और हवा से अनुमानित; दृश्यता का पूर्वानुमान नहीं){', ' + fog['driver'] if fog.get('driver') else ''}।")
        if r.get("alternatives"):
            a = r["alternatives"][0]
            parts.append(f"विकल्प: {a['leg2_train']}, {_hm(a['depart'])} पर (सीट उपलब्धता जाँची नहीं गई)।")
    else:
        parts.append(f"{l1['train']} is due at {at} at {_hm(l1['scheduled'])} and {l2['train']} leaves at {_hm(l2['scheduled'])}, a scheduled gap of {slack} min.")
        parts.append(f"Right now there is {_risk_phrase(r, 'en')}.")
        if l1.get("delay_p50") is not None:
            parts.append(f"{l1['train']} is expected about {round(l1['delay_p50'])} min late at {at} (range {round(l1['delay_p10'] or 0)} to {round(l1['delay_p90'] or 0)} min).")
        lv = l1.get("live") or {}
        if lv.get("delay_min") is not None:
            basis = "since its last report" if lv.get("age_basis") == "since_report" else "since we received it"
            parts.append(f"Latest live reading: {lv['delay_min']} min late, {round(lv['age_min'] or 0)} min old ({basis}).")
        fog = r.get("fog_risk")
        if fog:
            parts.append(f"Fog risk is {fog['band']} (estimated from forecast humidity and wind, not a visibility forecast){', driven by ' + fog['driver'] if fog.get('driver') else ''}.")
        if r.get("alternatives"):
            a = r["alternatives"][0]
            parts.append(f"Alternative: {a['leg2_train']} leaving {_hm(a['depart'])} (seat availability not checked).")
    return " ".join(parts)


def render_email(cfg, item: dict, action: Action, r: Optional[dict], token: str) -> Tuple[str, str]:
    lang = item.get("lang", "en")
    unsub = f"{cfg.web_base_url}/unsubscribe?sub={item['sub_id']}&token={token}"
    j = item["journey"]
    route = f"{j.get('leg1_train')} → {j.get('leg2_train')} at {j.get('change')}"
    if action.type == "all_clear":
        subject = f"Fog Mode: all clear for {route}" if lang == "en" else f"Fog Mode: {route} — अब जोखिम कम"
        lead = "Your connection risk has dropped back." if lang == "en" else "आपके कनेक्शन का जोखिम कम हो गया है।"
    else:
        again = action.transition == "alerted->alerted"
        if lang == "en":
            subject = f"Fog Mode: {'risk rising again' if again else 'connection at risk'} — {route}"
            lead = "Your connection risk has risen further." if again else "Your connection may fail. Consider the alternatives below."
        else:
            subject = f"Fog Mode: {route} — कनेक्शन जोखिम में"
            lead = "आपका कनेक्शन छूट सकता है। नीचे विकल्प देखें।"
    body = [lead, ""]
    if item.get("demo_driven"):
        # A8 replay drive: the state machine and SNS are real, the running data is a recorded
        # development-window night. Never let it read as a train running now.
        replay = item.get("demo_replay") or "a recorded journey"
        subject = f"[Replay demo] {subject}" if lang == "en" else f"[रीप्ले डेमो] {subject}"
        body = [
            f"REPLAY DEMO: this alert was generated from recorded running data ({replay}), not from a train running now."
            if lang == "en" else
            f"रीप्ले डेमो: यह अलर्ट रिकॉर्ड किए गए डेटा ({replay}) से बना है, अभी चल रही ट्रेन से नहीं।",
            "",
        ] + body
    if r:
        body.append(explanation(r, lang))
        body.append("")
        body.append(f"Evidence level: {r['evidence_level']} · model {r['model_version']} · computed {_date(r['predicted_at'])} {_hm(r['predicted_at'])} IST")
    body += [
        "",
        f"Alert id: {action.alert_id}  (alerts are delivered at least once; a rare duplicate shows the same id)",
        f"Unsubscribe: {unsub}",
        "Fog Mode does not check seat availability and does not model cancellations.",
    ]
    return subject, "\n".join(body)
