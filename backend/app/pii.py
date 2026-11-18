"""PII detection and masking (Module B).

Runs locally before any model invocation. Detection layers:
  1. Microsoft Presidio (PERSON entities) when installed and USE_PRESIDIO=true.
  2. Regex + checksum detectors (always on) for emails, phones, account numbers, IBANs,
     sort codes, payment cards (Luhn), government identifiers, postal addresses.
  3. Heuristic name detection (titles, greetings/sign-offs, first-name lexicon,
     names derived from sender/recipient address local-parts) as a fallback for PERSON.

Placeholders are consistent within a case ("[PERSON_001]" always refers to the same
original value inside one email/case) and aliases (first name / surname alone) resolve
to the same placeholder as the full name. Original values are only returned in the
MaskResult so the caller can write them to the restricted vault; they are never logged.

Limitation: heuristic name detection cannot catch every name (e.g. lower-case names,
unusual names outside the lexicon with no title/greeting). Presidio improves this.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("sentinel.pii")

# ----------------------------------------------------------------------------- lexicons
FIRST_NAMES = {
    # Common given names. Deliberately excludes names that are also ordinary English
    # words (Will, May, Mark, Bill, Grace, Hope, April, June, Rose, Frank, Sue, Pat).
    "james", "john", "robert", "michael", "david", "richard", "joseph", "thomas", "charles",
    "christopher", "daniel", "matthew", "anthony", "steven", "paul", "andrew", "joshua",
    "kevin", "brian", "george", "edward", "ronald", "timothy", "jason", "jeffrey", "ryan",
    "jacob", "gary", "nicholas", "eric", "jonathan", "stephen", "larry", "justin", "scott",
    "brandon", "benjamin", "samuel", "gregory", "alexander", "patrick", "jack", "dennis",
    "jerry", "tyler", "aaron", "henry", "adam", "nathan", "peter", "oliver", "harry",
    "charlie", "oscar", "leo", "arthur", "freddie", "alfie", "theo", "archie", "simon",
    "graham", "nigel", "ian", "neil", "callum", "connor", "liam", "noah", "ethan", "lucas",
    "mary", "patricia", "jennifer", "linda", "elizabeth", "barbara", "susan", "jessica",
    "sarah", "karen", "nancy", "lisa", "betty", "margaret", "sandra", "ashley", "kimberly",
    "emily", "donna", "michelle", "carol", "amanda", "melissa", "deborah", "stephanie",
    "rebecca", "laura", "sharon", "cynthia", "kathleen", "amy", "angela", "anna", "emma",
    "olivia", "sophia", "isabella", "charlotte", "amelia", "harriet", "chloe", "lucy",
    "hannah", "zoe", "megan", "rachel", "victoria", "helen", "claire", "fiona", "priya",
    "aisha", "fatima", "mei", "yuki", "sofia", "elena", "maria", "ana", "nadia", "leila",
    "raj", "arjun", "vikram", "rohan", "omar", "ahmed", "hassan", "kenji", "hiroshi",
    "wei", "chen", "luca", "marco", "pierre", "hans", "lars", "sven", "dmitri", "ivan",
    "tomasz", "kwame", "chidi", "amara", "zara", "imogen", "eleanor", "beatrice", "ruth",
    "naomi", "esther", "tara", "nina", "ingrid", "astrid", "freya", "isla", "ava", "mia",
    "ella", "ruby", "poppy", "daisy", "alice", "florence", "evie", "jasmine", "layla",
    "marcus", "felix", "jasper", "rupert", "hugo", "sebastian", "dominic", "gavin",
    "declan", "rory", "fergus", "angus", "hamish", "duncan", "alastair", "malcolm",
    "deepak", "sanjay", "anil", "sunita", "anjali", "kavya", "neha", "pooja",
    # common short forms and additional given names
    "dan", "danny", "sam", "sammy", "steve", "stevie", "pam", "alan", "allan", "dana", "elise", "eliza",
    "sophie", "harold", "arne", "ingrid", "karl", "carl", "nick", "mike", "chris", "matt", "tom",
    "tim", "jim", "jimmy", "joe", "joey", "ben", "alex", "andy", "tony", "rob", "bob", "bobby", "greg",
    "jeff", "jen", "jenny", "kate", "katie", "liz", "beth", "meg", "sue", "deb", "debbie", "cathy",
    "kathy", "julie", "julia", "diana", "diane", "denise", "janet", "joan", "joyce", "judith", "judy",
    "gloria", "teresa", "doris", "irene", "evelyn", "marie", "louise", "martha", "carolyn", "christine",
    "rachel", "heather", "nicole", "natalie", "brenda", "pamela", "kelly", "erin", "alison", "allison",
    "roger", "walter", "wayne", "ralph", "louis", "russell", "philip", "phillip", "bruce", "eugene",
    "howard", "fred", "frederick", "albert", "ernest", "leonard", "stanley", "douglas", "gordon", "keith",
    "trevor", "derek", "colin", "clive", "barry", "terry", "glen", "glenn", "craig", "shane", "dean",
    "victor", "vincent", "raymond", "harvey", "elliot", "elliott", "miles", "owen", "evan", "ian",
    "noel", "quentin", "reginald", "seth", "travis", "warren", "wesley", "brett", "lance", "luke",
    "mason", "logan", "caleb", "dylan", "aidan", "gabriel", "isaac", "julian", "levi", "nolan",
    "abigail", "madison", "lily", "nora", "stella", "hazel", "violet", "aurora", "penelope",
    "claudia", "monica", "veronica", "vanessa", "sabrina", "lauren", "megan", "brooke", "paige",
}
NOT_NAMES = {
    "team", "all", "everyone", "both", "there", "folks", "guys", "again", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march",
    "july", "august", "september", "october", "november", "december", "compliance", "legal",
    "treasury", "finance", "risk", "operations", "desk", "board", "audit", "group", "bank",
    "the", "and", "for", "regards", "thanks", "best", "kind", "many", "cheers", "hi",
    "hello", "dear", "hey", "please", "note", "re", "fw", "fwd", "ok", "sure", "yes", "no",
    "following", "as", "just", "quick", "hope", "further", "per", "attached", "apologies", "sorry", "good",
    "morning", "afternoon", "evening", "welcome", "congratulations", "update", "reminder", "fyi", "urgent",
    "if", "when", "we", "i", "you", "our", "your", "this", "that", "there", "here", "regarding", "re:", "subject",
}

# ----------------------------------------------------------------------------- patterns
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
RE_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
RE_SORT_CODE = re.compile(r"\b\d{2}-\d{2}-\d{2}\b")
RE_UK_NINO = re.compile(r"\b[A-CEGHJ-PR-TW-Z]{2} ?\d{2} ?\d{2} ?\d{2} ?[A-D]\b")
RE_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
RE_PASSPORT = re.compile(r"(?i)\bpassport(?:\s+(?:no\.?|number))?[:\s#]*([A-Z0-9]{8,9})\b")
RE_ACCOUNT_CTX = re.compile(
    r"(?i)\b(?:account|acct|a/c|beneficiary account)(?:\s+(?:no\.?|number|num|#))?[:\s#]*(\d[\d ]{5,16}\d)\b"
)
RE_LONG_DIGITS = re.compile(r"(?<![\d.,])\d{8,12}(?![\d.,])")
RE_PHONE = re.compile(
    r"(?<![\w+])(?:\+\d{1,3}[\s.-]?)?(?:\(?0?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}(?!\w)"
)
RE_ADDRESS = re.compile(
    r"\b\d{1,4}[A-Za-z]?\s+(?:[A-Z][a-z]+\s){1,3}"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Close|Drive|Dr|Way|Place|Square|Gardens|Crescent|Terrace|Court|Mews|Row|Hill)\b\.?"
    r"(?:,\s*[A-Z][a-z]+(?:\s[A-Z][a-z]+)?)?"
    r"(?:,?\s*[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2})?"
)
RE_POSTCODE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s\d[A-Z]{2}\b")
RE_TITLE_NAME = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?\s+([A-Z][a-z]+(?:[\s-][A-Z][a-z]+)?)")
RE_GREETING = re.compile(
    # salutations: name must be on the same line ("Hi,\n\nFollowing..." is not a name);
    # sign-offs: the name may be on the next line ("Thanks,\nJohn")
    r"(?m)(?:^|\b)(?:(?:Hi|Hello|Dear|Hey)[,]?[ \t]+|(?:Thanks|Thank you|Cheers|Regards|Best|Best regards|Kind regards|Many thanks)[,]?\s+)"
    r"([A-Z][a-z]{1,20})(?:[ ]+([A-Z][a-z]{1,20}))?\b"
)
RE_SIGNOFF = re.compile(r"(?m)^[ \t]*[-–—]?[ \t]*([A-Z][a-z]{1,20})(?:[ ]+([A-Z][a-z]{1,20}))?[ \t]*$")
RE_CAP_SEQ = re.compile(r"\b([A-Z][a-z]{1,20})\b(?=(?:[ ]+([A-Z][a-z]{1,20}(?:-[A-Z][a-z]{1,20})?)\b)?)")
RE_CAP_WORD = re.compile(r"\b[A-Z][a-z]{1,20}\b")
RE_PLACEHOLDER = re.compile(r"\[[A-Z_]+_\d{3}\]")

PRIORITY = {
    "EMAIL": 100, "IBAN": 95, "CARD": 90, "GOV_ID": 85, "SORT_CODE": 80, "ACCOUNT_CTX": 78,
    "PHONE": 70, "ADDRESS": 65, "ACCOUNT_GENERIC": 60, "PERSON": 50,
}
PLACEHOLDER_TYPE = {
    "EMAIL": "EMAIL", "IBAN": "ACCOUNT", "CARD": "CARD", "GOV_ID": "GOV_ID",
    "SORT_CODE": "SORT_CODE", "ACCOUNT_CTX": "ACCOUNT", "ACCOUNT_GENERIC": "ACCOUNT",
    "PHONE": "PHONE", "ADDRESS": "ADDRESS", "PERSON": "PERSON",
}


def luhn_ok(digits: str) -> bool:
    d = [int(c) for c in digits if c.isdigit()]
    if not 13 <= len(d) <= 19:
        return False
    total = 0
    for i, n in enumerate(reversed(d)):
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


@dataclass
class Span:
    start: int
    end: int
    kind: str
    value: str
    detector: str

    @property
    def priority(self) -> int:
        return PRIORITY.get(self.kind, 10)


@dataclass
class MaskedField:
    original_len: int
    masked: str


@dataclass
class MaskResult:
    fields: Dict[str, object]  # masked versions: sender, recipients, subject, body
    mappings: List[Dict[str, str]]  # placeholder, entity_type, original_value, detector
    entity_counts: Dict[str, int]
    privacy_gate_passed: bool
    residual_findings: List[str]
    detectors_used: List[str]
    spans: Dict[str, List[Dict[str, object]]] = field(default_factory=dict)


class _CaseMapper:
    """Keeps placeholder assignments consistent within one case."""

    def __init__(self) -> None:
        self.by_key: Dict[Tuple[str, str], str] = {}
        self.counters: Dict[str, int] = {}
        self.person_alias: Dict[str, str] = {}
        self.records: List[Dict[str, str]] = []

    @staticmethod
    def _norm(ptype: str, value: str) -> str:
        v = value.strip().lower()
        if ptype in {"ACCOUNT", "CARD", "PHONE", "SORT_CODE", "GOV_ID"}:
            v = re.sub(r"[^0-9a-z]", "", v)
        else:
            v = re.sub(r"\s+", " ", v)
        return v

    def placeholder(self, kind: str, value: str, detector: str) -> str:
        ptype = PLACEHOLDER_TYPE.get(kind, kind)
        key_v = self._norm(ptype, value)
        if ptype == "PERSON":
            if key_v in self.person_alias:
                return self.person_alias[key_v]
        key = (ptype, key_v)
        if key in self.by_key:
            return self.by_key[key]
        self.counters[ptype] = self.counters.get(ptype, 0) + 1
        ph = f"[{ptype}_{self.counters[ptype]:03d}]"
        self.by_key[key] = ph
        if ptype == "PERSON":
            self.person_alias[key_v] = ph
            parts = key_v.split(" ")
            if len(parts) > 1:
                for p in parts:  # alias first name / surname to the same person
                    if p not in NOT_NAMES and len(p) > 2:
                        self.person_alias.setdefault(p, ph)
        self.records.append(
            {"placeholder": ph, "entity_type": ptype, "original_value": value, "detector": detector}
        )
        return ph


class PIIMasker:
    def __init__(self, use_presidio: bool = True) -> None:
        self._presidio = None
        self.presidio_status = "disabled"
        if use_presidio:
            try:  # optional dependency
                import os

                from presidio_analyzer import AnalyzerEngine  # type: ignore
                from presidio_analyzer.nlp_engine import NlpEngineProvider  # type: ignore

                model = os.getenv("PRESIDIO_SPACY_MODEL", "en_core_web_sm")
                nlp = NlpEngineProvider(nlp_configuration={
                    "nlp_engine_name": "spacy", "models": [{"lang_code": "en", "model_name": model}],
                }).create_engine()
                self._presidio = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
                self.presidio_status = f"active (spaCy {model}) + regex/heuristics"
            except Exception as exc:  # pragma: no cover - environment dependent
                self.presidio_status = f"unavailable ({type(exc).__name__}); regex fallback active"
                logger.info("Presidio unavailable, using regex/heuristic PII detection")

    # ------------------------------------------------------------------ detection
    def _regex_spans(self, text: str, known_names: Dict[str, None]) -> List[Span]:
        spans: List[Span] = []

        def add(m: "re.Match", kind: str, group: int = 0, det: str = "regex") -> None:
            spans.append(Span(m.start(group), m.end(group), kind, m.group(group), det))

        for m in RE_EMAIL.finditer(text):
            add(m, "EMAIL")
        for m in RE_IBAN.finditer(text):
            if sum(c.isdigit() for c in m.group(0)) >= 10:
                add(m, "IBAN")
        for m in RE_CARD.finditer(text):
            if luhn_ok(m.group(0)):
                add(m, "CARD", det="regex+luhn")
        for m in RE_SORT_CODE.finditer(text):
            add(m, "SORT_CODE")
        for m in RE_UK_NINO.finditer(text):
            add(m, "GOV_ID")
        for m in RE_SSN.finditer(text):
            add(m, "GOV_ID")
        for m in RE_PASSPORT.finditer(text):
            add(m, "GOV_ID", 1)
        for m in RE_ACCOUNT_CTX.finditer(text):
            add(m, "ACCOUNT_CTX", 1)
        for m in RE_LONG_DIGITS.finditer(text):
            add(m, "ACCOUNT_GENERIC")
        for m in RE_PHONE.finditer(text):
            digits = sum(c.isdigit() for c in m.group(0))
            if 10 <= digits <= 14 and not re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", m.group(0)):
                add(m, "PHONE")
        for m in RE_ADDRESS.finditer(text):
            add(m, "ADDRESS")
        for m in RE_POSTCODE.finditer(text):
            add(m, "ADDRESS")

        # ---- PERSON heuristics
        for m in RE_TITLE_NAME.finditer(text):
            spans.append(Span(m.start(), m.end(), "PERSON", m.group(0), "heuristic-title"))
        for rx, det in ((RE_GREETING, "heuristic-greeting"), (RE_SIGNOFF, "heuristic-signoff")):
            for m in rx.finditer(text):
                first = m.group(1)
                if first.lower() in NOT_NAMES:
                    continue
                if det == "heuristic-signoff" and first.lower() not in FIRST_NAMES and first.lower() not in known_names:
                    continue
                end = m.end(2) if m.group(2) and m.group(2).lower() not in NOT_NAMES else m.end(1)
                spans.append(Span(m.start(1), end, "PERSON", text[m.start(1):end], det))
        for m in RE_CAP_SEQ.finditer(text):
            first = m.group(1)
            fl = first.lower()
            second = m.group(2)
            if fl in FIRST_NAMES or fl in known_names:
                end = m.end(2) if second and second.lower() not in NOT_NAMES else m.end(1)
                spans.append(Span(m.start(1), end, "PERSON", text[m.start(1):end], "heuristic-lexicon"))
            elif second and second.lower() in known_names and fl not in NOT_NAMES:
                # e.g. "Arne Sorensen" when "Sorensen" is a known surname from the headers:
                # a different person in the same family gets their own placeholder.
                spans.append(Span(m.start(1), m.end(2), "PERSON", text[m.start(1):m.end(2)], "heuristic-known-surname"))
        return spans

    def _presidio_spans(self, text: str) -> List[Span]:
        if not self._presidio or not text:
            return []
        try:
            results = self._presidio.analyze(text=text, language="en", entities=["PERSON"])
        except Exception:  # pragma: no cover
            return []
        return [
            Span(r.start, r.end, "PERSON", text[r.start:r.end], "presidio")
            for r in results
            if r.score >= 0.6
        ]

    @staticmethod
    def _resolve(spans: List[Span]) -> List[Span]:
        chosen: List[Span] = []
        for s in sorted(spans, key=lambda s: (-s.priority, -(s.end - s.start), s.start)):
            if s.end <= s.start:
                continue
            if any(not (s.end <= c.start or s.start >= c.end) for c in chosen):
                continue
            chosen.append(s)
        return sorted(chosen, key=lambda s: s.start)

    def _mask_text(self, text: str, mapper: _CaseMapper, known: Dict[str, None],
                   collector: Optional[List[Dict[str, object]]] = None) -> str:
        """Mask one field. If `collector` is given, appends the masked spans as offsets into the
        ORIGINAL text ({start, end, entity_type, placeholder, detector}) - never the raw values."""
        if not text:
            return text
        spans = self._regex_spans(text, known) + self._presidio_spans(text)
        # do not re-mask existing placeholder tokens
        protected = [(m.start(), m.end()) for m in RE_PLACEHOLDER.finditer(text)]
        spans = [s for s in spans if not any(s.start < e and s.end > b for b, e in protected)]
        chosen = self._resolve(spans)
        assigned = [(s, mapper.placeholder(s.kind, s.value, s.detector)) for s in chosen]
        # alias pass (on the original text): lone first names / surnames of people already
        # identified in this case resolve to the same placeholder
        taken = [(s.start, s.end) for s, _ in assigned] + protected
        for m in RE_CAP_WORD.finditer(text):
            ph = mapper.person_alias.get(m.group(0).lower())
            if ph and not any(m.start() < e and m.end() > b for b, e in taken):
                assigned.append((Span(m.start(), m.end(), "PERSON", m.group(0), "alias"), ph))
        assigned.sort(key=lambda t: t[0].start)
        out, last = [], 0
        for s, ph in assigned:
            out.append(text[last:s.start])
            out.append(ph)
            last = s.end
            if collector is not None:
                collector.append({"start": s.start, "end": s.end, "entity_type": PLACEHOLDER_TYPE.get(s.kind, s.kind),
                                  "placeholder": ph, "detector": s.detector})
        out.append(text[last:])
        return "".join(out)

    @staticmethod
    def _names_from_address(addr: str) -> List[str]:
        local = addr.split("@")[0]
        parts = [p for p in re.split(r"[._\-]+", local) if p.isalpha() and len(p) > 1]
        return [p.capitalize() for p in parts]

    # ------------------------------------------------------------------ public API
    def mask_case(
        self, sender: str, recipients: List[str], subject: str, body: str
    ) -> MaskResult:
        mapper = _CaseMapper()
        known: Dict[str, None] = {}
        # Pre-register people from header display names ("Jane Doe <jd@x>") and address
        # local-parts (relationship preservation across header and body).
        import email.utils as _eu

        for raw in [sender] + list(recipients):
            disp, _a = _eu.parseaddr(raw or "")
            tokens = [t.strip(".,'\"") for t in re.split(r"\s+", disp.strip()) if t.strip(".,'\"")]
            tokens = [t for t in tokens if re.fullmatch(r"[A-Z][A-Za-z'\-]{1,30}", t)]
            if tokens and tokens[0].lower() not in NOT_NAMES:
                mapper.placeholder("PERSON", " ".join(tokens), "header-display-name")
                for t in tokens:
                    for piece in t.split("-"):
                        if len(piece) > 2 and piece.lower() not in NOT_NAMES:
                            known[piece.lower()] = None
                            mapper.person_alias.setdefault(piece.lower(), mapper.person_alias[" ".join(tokens).lower()])
        for addr in [sender] + list(recipients):
            names = self._names_from_address(addr or "")
            if len(names) >= 2 and names[0].lower() not in NOT_NAMES:
                full = " ".join(names[:2])
                mapper.placeholder("PERSON", full, "address-derived")
                for n in names[:2]:
                    known[n.lower()] = None

        span_map: Dict[str, List[Dict[str, object]]] = {"sender": [], "subject": [], "body": []}
        masked_sender = self._mask_text(sender or "", mapper, known, span_map["sender"])
        masked_recipients = []
        for i, r in enumerate(recipients):
            span_map[f"recipient_{i}"] = []
            masked_recipients.append(self._mask_text(r, mapper, known, span_map[f"recipient_{i}"]))
        masked_subject = self._mask_text(subject or "", mapper, known, span_map["subject"])
        masked_body = self._mask_text(body or "", mapper, known, span_map["body"])

        residual = self.residual_scan(" ".join([masked_sender, masked_subject, masked_body] + masked_recipients))
        counts: Dict[str, int] = {}
        for r in mapper.records:
            counts[r["entity_type"]] = counts.get(r["entity_type"], 0) + 1
        detectors = sorted({r["detector"] for r in mapper.records})
        return MaskResult(
            fields={
                "sender": masked_sender,
                "recipients": masked_recipients,
                "subject": masked_subject,
                "body": masked_body,
            },
            mappings=mapper.records,
            entity_counts=counts,
            privacy_gate_passed=not residual,
            residual_findings=residual,
            detectors_used=detectors,
            spans=span_map,
        )

    @staticmethod
    def residual_scan(masked_text: str) -> List[str]:
        """Strict second pass. Any hit blocks external model calls (privacy gate)."""
        text = RE_PLACEHOLDER.sub(" ", masked_text)
        found: List[str] = []
        if RE_EMAIL.search(text):
            found.append("EMAIL_PATTERN")
        if re.search(r"(?<![\d.,])\d{8,}(?![\d.,])", text):
            found.append("LONG_DIGIT_SEQUENCE")
        for m in RE_CARD.finditer(text):
            if luhn_ok(m.group(0)):
                found.append("CARD_NUMBER")
                break
        if RE_UK_NINO.search(text) or RE_SSN.search(text):
            found.append("GOVERNMENT_ID")
        return found


_masker: Optional[PIIMasker] = None


def get_masker() -> PIIMasker:
    global _masker
    if _masker is None:
        from .config import settings

        _masker = PIIMasker(use_presidio=settings.use_presidio)
    return _masker
