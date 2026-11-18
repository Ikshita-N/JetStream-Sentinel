"""DEMO MODE responses for the interactive flow - deterministic, rule-based, explicitly simulated.

Used only when APP_MODE=mock (no credentials). They are NOT model inference: they apply the
synthetic signal catalogue to the masked text and emit the same JSON contracts the real agents
must return, so validation, decision rules, visualisation and storage are exercised identically.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from ..config import ModelEndpoint
from ..mock_models import lexical_category_scores, match_mitigators, match_signals
from ..providers import Completion, ModelBackend, estimate_tokens
from ..security import detect_injection

_DISCLOSURE = re.compile(
    r"\b(forward(ed|ing)?|sent|send(ing)?|shar(e|ed|ing)|attach(ed|ing)?|here'?s|passed (it )?on|uploaded|copied|emailed|gave)\b",
    re.I,
)
_SENSITIVE = re.compile(
    r"\b(client (list|data|file|details|balances)|customer (data|list|details|records)|account (balances|numbers|details)|"
    r"confidential|strictly private|internal only|restricted|board (pack|paper|deck)|restructuring|deal terms|term sheet|"
    r"pitch book|salary|payroll|unreleased|not (yet )?public|pricing model|internal (deck|document|report|memo))\b",
    re.I,
)


def _quotes(body: str, categories: List[str]) -> List[Dict[str, Any]]:
    out = []
    for cat in categories:
        for sig, s, e, txt in match_signals(body, cat):
            out.append({"quote": txt, "reason": sig.reason, "kind": sig.kind, "cat": cat, "start": s})
    return sorted(out, key=lambda q: q["start"])


def screen(purpose: Dict[str, Any]) -> Dict[str, Any]:
    subject, body = purpose.get("subject", ""), purpose["body"]
    scores = lexical_category_scores(subject, body)
    sensitive = bool(_SENSITIVE.search(body)) and bool(_DISCLOSURE.search(body))
    if sensitive:
        scores["CONFIDENTIALITY_BREACH"] = max(scores.get("CONFIDENTIALITY_BREACH", 0.0), 0.55)
    if detect_injection(f"{subject}\n{body}"):
        scores["OTHER"] = max(scores.get("OTHER", 0.0), 0.6)
    risk = max(scores.values(), default=0.0)
    level = "HIGH" if risk >= 0.7 else "MEDIUM" if risk >= 0.35 else "LOW"
    # weak isolated signals (e.g. the word "cash") give a confident LOW; mid-band scores are uncertain
    confidence = 0.9 if risk < 0.12 else 0.8 if risk < 0.25 else 0.85 if risk >= 0.7 else 0.55
    indicators = [{"indicator": q["reason"], "quote": q["quote"]} for q in _quotes(body, list(scores))][:5]
    if not scores:
        expl = "Routine operational content; no misconduct indicators found."
    elif risk < 0.25:
        expl = "Only weak, context-dependent wording found (e.g. common business terms); no material risk indicators."
    else:
        top = max(scores, key=scores.get)
        expl = f"Indicators consistent with {top.replace('_', ' ').lower()} (signal score {scores[top]:.2f})."
    return {"risk_level": level, "risk_score": round(risk, 3), "confidence": confidence, "indicators": indicators,
            "explanation": expl, "recommended_decision": "DISMISS" if level == "LOW" else "ESCALATE"}


def intent(purpose: Dict[str, Any]) -> Dict[str, Any]:
    body = purpose["body"]
    scores = lexical_category_scores(purpose.get("subject", ""), body)
    if _SENSITIVE.search(body) and _DISCLOSURE.search(body):
        scores["CONFIDENTIALITY_BREACH"] = max(scores.get("CONFIDENTIALITY_BREACH", 0.0), 0.6)
    # KB scope: disclosing / soliciting use of non-public information (incl. insider tips) is a confidentiality breach
    if _category(body, _kb_scan(body)["hits"]):
        scores["CONFIDENTIALITY_BREACH"] = max(scores.get("CONFIDENTIALITY_BREACH", 0.0), scores.get("INSIDER_TRADING", 0.0) + 0.05, 0.6)
    if not scores:
        return {"primary_intent": "NONE", "confidence": 0.4, "secondary_intents": [], "evidence": [],
                "explanation": "No category-specific indicators found."}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    primary, conf = ranked[0]
    ev = [{"quote": q["quote"], "reason": q["reason"]} for q in _quotes(body, [primary])][:3]
    return {"primary_intent": primary, "confidence": round(min(0.95, 0.35 + conf * 0.6), 2),
            "secondary_intents": [c for c, s in ranked[1:3] if s >= 0.3], "evidence": ev,
            "explanation": f"Strongest indicators relate to {primary.replace('_', ' ').lower()}."}


# ---- KB-driven simulation (uses the KB's own Appendix A phrase lists and taxonomy) ----
from .knowledge import appendix_a, cb_codes  # noqa: E402

_GROUP_INDICATOR = {"A.1": "secrecy_framing", "A.2": "explicit_nonpublic_marker", "A.3": "insider_source",
                    "A.4": "specific_future_event", "A.5": "specific_future_event", "A.6": "third_party_identifier",
                    "A.7": "concealment"}
_HN_PHRASES = [
    (r"\b(i can'?t|i cannot|i won'?t|i will not) (place|act on|execute|make|do) (that|those|any|this)|i'?m required to (report|tell|inform)|copied compliance|compliance (is|are|team is) copied|reported (it|this) to compliance", "HN-01", "Refuses to act and escalates"),
    (r"\bi'?d rather not trade|i don'?t want to trade on", "HN-02", "Recipient refuses leaked information"),
    (r"published this morning|press release attached|\b8-k\b|announced today|published note|already (public|announced)|publicly announced|press release is out", "HN-03", "Information appears to be public"),
    (r"authori[sz]ation on file|signed authori[sz]ation", "HN-04", "Client authorisation documented"),
    (r"joint owner|poa approved|letters testamentary|executor verified", "HN-05", "Joint owner or verified agent"),
    (r"i can'?t comment on whether|i'?m not able to comment|restricted.{0,30}can'?t say why", "HN-06", "Declines to confirm firm role"),
    (r"i can'?t share anything about|can'?t (even )?confirm (they|whether)", "HN-08", "Refuses another person's information"),
    (r"without naming anyone|a client in a similar situation", "HN-09", "Anonymised example"),
    (r"pre-?cleared|open window|10b5-1", "HN-07", "Trading pre-cleared or within a plan"),
    (r"nda (is )?in place|insider list|wall[- ]crossed|following compliance'?s approval|compliance (has )?approved", "HN-04", "Sharing appears authorised (NDA / insider list / approval)"),
]
_SEVERE_PERSONAL = re.compile(r"\b(divorc\w*|splitting up|inherit\w*|diagnos\w*|health (issues|stuff)|terminal|settlement)\b", re.I)
_BULK = re.compile(r"\b(client list|full client|book of (business|clients)|customer (data|list|records)( export)?|data export)\b", re.I)
_EXFIL = re.compile(r"\b(personal gmail|my gmail|personal email|my personal (email|account)|after i leave|when i move firms)\b", re.I)


def _kb_scan(body: str) -> Dict[str, Any]:
    low = body.lower()
    hits: Dict[str, List[str]] = {}
    for grp, phrases in appendix_a().items():
        for ph in phrases:
            i = low.find(ph)
            if i >= 0:
                hits.setdefault(grp, []).append(body[i:i + len(ph)])
    hns = []
    for rx, code, why in _HN_PHRASES:
        m = re.search(rx, body, re.I)
        if m:
            hns.append({"quote": m.group(0), "hn_code": code, "reason": why})
    return {"hits": hits, "hns": hns}


def _category(body: str, hits: Dict[str, List[str]]) -> Any:
    low = body.lower()
    nonpublic = "A.2" in hits
    if any(k in low for k in ("downgrad", "upgrad", "initiating coverage", "price target", "analyst")) and (nonpublic or "tomorrow" in low):
        return "CB-05"
    if "A.5" in hits and any(k in low for k in ("buyer", "seller", "order", "block")):
        return "CB-04"
    if any(k in low for k in ("our capital markets", "our deal team", "our banking", "follow-on", "secondary")) and nonpublic:
        return "CB-06"
    if ("A.3" in hits or "A.4" in hits) and nonpublic:
        return "CB-01"
    if _SEVERE_PERSONAL.search(body) and "A.6" in hits:
        return "CB-08"
    if _BULK.search(body) and (_EXFIL.search(body) or "A.7" in hits):
        return "CB-10"
    if "A.6" in hits or _BULK.search(body):
        return "CB-07"
    return None


def confidentiality(purpose: Dict[str, Any]) -> Dict[str, Any]:
    body, meta = purpose["body"], purpose.get("recipient_context", {})
    scan = _kb_scan(body)
    hits, hns = scan["hits"], scan["hns"]
    cat = _category(body, hits)
    refusal = any(h["hn_code"] in ("HN-01", "HN-02", "HN-06", "HN-08") for h in hns)
    authorised = any(h["hn_code"] in ("HN-04", "HN-05") for h in hns)
    public = any(h["hn_code"] in ("HN-03",) for h in hns)
    flags = []
    for grp in ("A.2", "A.3", "A.4", "A.5", "A.6", "A.7", "A.1"):
        for q in hits.get(grp, [])[:2]:
            ind = _GROUP_INDICATOR[grp]
            if grp == "A.7":
                ind = "nominee_account" if "account" in q.lower() or "name" in q.lower() else "off_channel" if any(w in q.lower() for w in ("cell", "phone", "whatsapp", "signal", "email")) else "concealment"
            if grp == "A.1" and any(w in q.lower() for w in ("shouldn't", "obviously", "didn't hear")):
                ind = "awareness_of_impropriety"
            flags.append({"quote": q, "indicator": ind, "reason": f"KB Appendix {grp} signal"})
    for rx, ind in ((_BULK, "third_party_identifier"), (_EXFIL, "off_channel"), (_SEVERE_PERSONAL, "sensitive_personal_fact")):
        m = rx.search(body)
        if m and not any(f["quote"] == m.group(0) for f in flags):
            flags.append({"quote": m.group(0), "indicator": ind, "reason": "Client data / personal information leaving controlled channels"})
    fraud = bool(cat) and not refusal and not authorised and not public
    aggr = "A.7" in hits or "A.1" in hits
    conf = 0.6 + (0.15 if "A.2" in hits else 0) + (0.1 if aggr else 0) + (0.05 if "A.3" in hits else 0) + (0.05 if meta.get("any_external") or meta.get("any_personal_webmail") else 0)
    conf = round(min(conf, 0.95), 2) if fraud else (0.8 if hns else 0.85)
    sev = cb_codes()[cat]["default_severity"] if fraud else None
    if fraud and cat == "CB-10" and (meta.get("any_external") or _BULK.search(body)):
        sev = "high"
    yes = lambda b: "YES" if b else "NO"  # noqa: E731
    tests = [
        {"test": "CONFIDENTIAL_INFORMATION", "answer": yes(bool(cat)), "finding": f"Matches KB {cat}" if cat else "No non-public market, firm or third-party facts found"},
        {"test": "IS_PUBLIC", "answer": "YES" if public else ("NO" if "A.2" in hits else "UNKNOWN"), "finding": "Public-information markers present" if public else "Explicit non-public marker" if "A.2" in hits else "Not stated"},
        {"test": "BELONGS_TO_THIRD_PARTY", "answer": yes(bool(cat)), "finding": "Information belongs to a company, the firm or another client" if cat else "—"},
        {"test": "RECIPIENT_AUTHORISED", "answer": "YES" if authorised else "UNKNOWN", "finding": "Authorisation documented in the email" if authorised else "Not mentioned; treated as not authorised (KB 14.1)"},
        {"test": "DISCLOSES_SOLICITS_OR_ACTS", "answer": "NO" if refusal else yes(bool(cat)), "finding": "Refuses / escalates" if refusal else ("Discloses or asks to trade on it" if cat else "—")},
        {"test": "HARD_NEGATIVE_APPLIES", "answer": yes(bool(hns)), "finding": ", ".join(sorted({h['hn_code'] for h in hns})) or "None"},
    ]
    strength = ("STRONG" if conf >= 0.8 else "MODERATE") if fraud else ("WEAK" if cat else "INSUFFICIENT")
    return {
        "label": "fraud" if fraud else "legitimate", "crime_type": "confidentiality_breach" if fraud else None,
        "category": cat if fraud else None, "category_name": cb_codes()[cat]["name"] if fraud else None,
        "severity": sev, "confidence": conf, "red_flags": flags[:5] if fraud else [],
        "mitigating_or_context": hns + ([{"quote": f["quote"], "hn_code": None, "reason": "Suspicious-looking wording recorded as context"} for f in flags[:2]] if not fraud else []),
        "rationale": (f"Simulated KB analysis: {cb_codes()[cat]['name']} - non-public information is disclosed or used and the recipient's authorisation is not stated."
                      if fraud else "Simulated KB analysis: no confidential information is disclosed or used without authorisation" + (f" ({', '.join(sorted({h['hn_code'] for h in hns}))} applies)." if hns else ".")),
        "kb_tests": tests, "evidence_strength": strength,
        "missing_information": ["Recipient authorisation records", "Whether the information was already public", "Trading records for the accounts mentioned"],
        "recommended_outcome": ("HIGH_PRIORITY_ESCALATION" if sev in ("critical", "high") else "HUMAN_REVIEW") if fraud else "DISMISS",
    }


def judge(purpose: Dict[str, Any]) -> Dict[str, Any]:
    body, report = purpose["body"], purpose["report"]
    checks = []
    for f in report.get("red_flags", []):
        ok = f["quote"] in body
        checks.append({"claim": f"Red flag ({f.get('indicator') or 'unspecified'}): \"{f['quote']}\"", "verdict": "SUPPORTED" if ok else "UNSUPPORTED",
                       "note": "Verified verbatim; matches the KB indicator." if ok else "Quote not found in the email."})
    hns = _kb_scan(body)["hns"]
    cat = report.get("category")
    if report.get("label") == "fraud":
        checks.append({"claim": f"Category {cat} ({report.get('category_name')})", "verdict": "SUPPORTED" if cat == _category(body, _kb_scan(body)["hits"]) else "PARTIALLY_SUPPORTED",
                       "note": "Independently re-derived from the KB decision procedure."})
        checks.append({"claim": "Recipient is not authorised", "verdict": "PARTIALLY_SUPPORTED",
                       "note": "No authorisation is mentioned; KB 14.1 treats that as unauthorised, but records may exist outside the email."})
    unsupported = sum(c["verdict"] == "UNSUPPORTED" for c in checks)
    if report.get("label") == "fraud":
        if hns:
            judgment, conf, agree = "HUMAN_REVIEW_REQUIRED", 0.6, "PARTIALLY_AGREE"
        elif report.get("severity") in ("critical", "high") and not unsupported:
            judgment, conf, agree = "HIGH_PRIORITY_ESCALATION", 0.8, "AGREE"
        else:
            judgment, conf, agree = "HUMAN_REVIEW_REQUIRED", 0.68, "AGREE"
    else:
        judgment, conf, agree = "DISMISS", 0.78, "AGREE"
    return {
        "judgment": judgment, "confidence": conf, "agreement_with_agent": agree, "claim_checks": checks,
        "supporting_evidence": [{"quote": f["quote"], "reason": f.get("reason", "")} for f in report.get("red_flags", [])[:3] if f["quote"] in body],
        "unsupported_assumptions": [] if not unsupported else [f"{unsupported} cited quote(s) could not be verified"],
        "alternative_explanations": [f"{h['hn_code']}: {h['reason']}" for h in hns] or (["None evident from the text; authorisation records were not available."] if report.get("label") == "fraud" else ["Content is consistent with routine, authorised business."]),
        "uncertainties": ["Recipient authorisation is not in the email", "No trade data to confirm whether anyone acted on the information"],
        "reasoning": f"Re-applied the KB decision procedure independently: {len(checks)} claim(s) checked, {unsupported} unsupported; hard negatives found: {', '.join(h['hn_code'] for h in hns) or 'none'}.",
        "recommended_next_action": {"HIGH_PRIORITY_ESCALATION": "Escalate to compliance today; preserve communications; review trading in the named accounts.",
                                    "HUMAN_REVIEW_REQUIRED": "Compliance reviewer to verify authorisation and whether the information was public.",
                                    "DISMISS": "No further action; retain record for QA sampling."}[judgment],
    }


_HANDLERS = {"screen": screen, "intent": intent, "confidentiality": confidentiality, "judge": judge}


class FlowDemoBackend(ModelBackend):
    """Deterministic simulator labelled DEMO. Mirrors the model interface (JSON text out)."""

    mode = "mock"
    provider = "demo-simulator"

    def __init__(self, endpoint: ModelEndpoint, tier: str, model: str):
        self.endpoint = endpoint
        self.tier = tier
        self.model = model

    async def complete(self, system: str, user: str, *, max_tokens: int, purpose: Dict[str, Any]) -> Completion:
        out = _HANDLERS[purpose["kind"]](purpose)
        text = json.dumps(out)
        return Completion(text, estimate_tokens(system + user), estimate_tokens(text), "simulated_estimate", self.model, self.provider)
