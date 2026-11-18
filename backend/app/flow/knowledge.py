"""Loads the Confidentiality Breach knowledge base (KB) and derives the controlled vocabularies.

The KB markdown (knowledge/confidentiality_breach_kb.md) is the single source of truth:
* the specialised agent's system prompt embeds the detection sections verbatim;
* breach codes (CB-xx), hard-negative codes (HN-xx), red-flag indicators and default severities
  are parsed from it so application-side validation always matches the document.
Sections that are not needed for detection (TOC, regulatory background, evaluation guidance,
dataset label mapping) are excluded from prompts to save context.
"""
from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

KB_PATH = Path(__file__).resolve().parent / "knowledge" / "confidentiality_breach_kb.md"

AGENT_EXCLUDE = ("Table of contents", "13. Regulatory background", "14. POC limitations", "Appendix B")
JUDGE_INCLUDE = ("1. Purpose", "4. Breach taxonomy", "6. What is not a breach", "7. Decision procedure",
                 "8. Email-level", "9. Severity", "12. Edge cases")


@lru_cache(maxsize=1)
def raw_kb() -> str:
    return KB_PATH.read_text(encoding="utf-8")


def kb_version() -> str:
    text = raw_kb()
    m = re.search(r"\*\*Status\*\*\s*\|\s*([^|]+)\|", text)
    status = m.group(1).strip() if m else "unversioned"
    return f"{status} sha:{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def _sections() -> List[tuple]:
    text = raw_kb()
    parts = re.split(r"(?m)^(## .+)$", text)
    head, out = parts[0], []
    for i in range(1, len(parts), 2):
        out.append((parts[i][3:].strip(), parts[i] + parts[i + 1]))
    return [("_header", head)] + out


@lru_cache(maxsize=1)
def agent_kb_text() -> str:
    keep = [body for title, body in _sections() if not any(title.startswith(x) for x in AGENT_EXCLUDE)]
    return "\n".join(keep).strip()


@lru_cache(maxsize=1)
def judge_kb_text() -> str:
    keep = [body for title, body in _sections() if any(title.startswith(x) for x in JUDGE_INCLUDE)]
    return "\n".join(keep).strip()


@lru_cache(maxsize=1)
def cb_codes() -> Dict[str, Dict[str, str]]:
    """{"CB-01": {"name": ..., "default_severity": "critical"}}"""
    text = raw_kb()
    out: Dict[str, Dict[str, str]] = {}
    for m in re.finditer(r"(?m)^### (CB-\d{2}): (.+)$", text):
        code, name = m.group(1), m.group(2).strip()
        block = text[m.end(): text.find("###", m.end()) if text.find("###", m.end()) > 0 else len(text)]
        sev = re.search(r"\*\*Default severity:\*\*\s*([A-Za-z]+)", block)
        out[code] = {"name": name, "default_severity": (sev.group(1).lower() if sev else "high")}
    return out


@lru_cache(maxsize=1)
def hn_codes() -> Dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"(?m)^\| (HN-\d{2}) \| \*\*(.+?)\*\*", raw_kb())}


@lru_cache(maxsize=1)
def indicators() -> List[str]:
    m = re.search(r"`red_flags\[\]\.indicator` \| One of: (.+?) \|", raw_kb())
    return re.findall(r"`([a-z_]+)`", m.group(1)) if m else []


SEVERITY_ORDER = ["low", "medium", "high", "critical"]


@lru_cache(maxsize=1)
def appendix_a() -> Dict[str, List[str]]:
    """Appendix A phrase lists, e.g. {"A.2": ["not public", "hasn't been announced", ...]}.
    Phrases with '/' alternatives are expanded ("my wife's/husband's account" -> both)."""
    text = raw_kb()
    sec = text[text.find("## Appendix A"): text.find("## Appendix B")]
    out: Dict[str, List[str]] = {}
    for m in re.finditer(r"\*\*(A\.\d) [^*]+\*\*\n(.+)", sec):
        phrases: List[str] = []
        for p in m.group(2).split("·"):
            p = re.sub(r"\(.*?\)", "", p).strip()
            if not p:
                continue
            if "/" in p:
                words = p.split()
                for i, w in enumerate(words):
                    if "/" in w:
                        for alt in w.split("/"):
                            phrases.append(" ".join(words[:i] + [alt] + words[i + 1:]))
                        break
            else:
                phrases.append(p)
        out[m.group(1)] = [x.lower() for x in phrases if len(x) > 2]
    return out
