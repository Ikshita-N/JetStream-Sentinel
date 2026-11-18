"""Synthetic surveillance criteria and linguistic signals.

IMPORTANT: The policy criteria below are SYNTHETIC, ILLUSTRATIVE review criteria
written for this prototype (prefix "SYN-"). They are not NatWest policies, regulatory
text, or legal advice. Agents may only cite IDs from this catalogue; any other policy
reference returned by a model is rejected by the evidence validator.

Signals are used in two places:
* MOCK mode simulation of the SLM and the investigators (deterministic, labelled MOCK).
* Live mode never uses them for decisions; they only populate the policy catalogue
  that is shown to the live LLM agents.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Signal:
    pattern: str
    weight: float
    reason: str
    kind: str  # DIRECT | CIRCUMSTANTIAL
    policy: str

    @property
    def rx(self) -> "re.Pattern[str]":
        return _compile(self.pattern)


@dataclass(frozen=True)
class Mitigator:
    pattern: str
    explanation: str
    categories: tuple  # categories this mitigates ("*" = all)

    @property
    def rx(self) -> "re.Pattern[str]":
        return _compile(self.pattern)


_CACHE: Dict[str, "re.Pattern[str]"] = {}


def _compile(p: str) -> "re.Pattern[str]":
    if p not in _CACHE:
        _CACHE[p] = re.compile(p, re.IGNORECASE)
    return _CACHE[p]


POLICY_CATALOGUE: Dict[str, str] = {
    "SYN-IT-01": "Material non-public information (MNPI) must not be disclosed outside need-to-know.",
    "SYN-IT-02": "Trading or recommending trades while aware of MNPI is a reportable concern.",
    "SYN-IT-03": "Tipping connected persons (family, friends) about unreleased results is a reportable concern.",
    "SYN-MA-01": "Orders or quotes intended to move a price or benchmark are a reportable concern.",
    "SYN-MA-02": "Coordinating trading or submissions with other market participants is a reportable concern.",
    "SYN-FR-01": "Changes to payment beneficiary details require independent verification.",
    "SYN-FR-02": "Falsifying, backdating, or fabricating records or approvals is a reportable concern.",
    "SYN-FR-03": "Splitting payments to stay under approval limits is a reportable concern.",
    "SYN-CF-01": "Client and transaction data must not be sent to personal or external accounts.",
    "SYN-CF-02": "Confidential material must only be shared with authorised recipients.",
    "SYN-CE-01": "Approvals, four-eyes checks, and compliance reviews must not be bypassed.",
    "SYN-CE-02": "Credentials must not be shared, and approvals must not be performed on behalf of others.",
    "SYN-CE-03": "Business communications must stay on monitored, approved channels.",
    "SYN-CE-04": "Requests to delete, avoid recording, or conceal communications are a reportable concern.",
    "SYN-BC-01": "Gifts and hospitality must be declared and must not be linked to business decisions.",
    "SYN-BC-02": "Personal or family interests in counterparties must be disclosed.",
}

SIGNALS: Dict[str, List[Signal]] = {
    "INSIDER_TRADING": [
        Signal(r"\bbefore (the )?(earnings|results|announcement|it goes public|it'?s announced|the news (breaks|is out)|the release|the trading update|the call)\b", 0.45,
               "Timing reference that precedes a public disclosure", "DIRECT", "SYN-IT-02"),
        Signal(r"\b(buy|sell|load up on|dump|short|pick up|get into|get out of)\b[^.\n]{0,40}\b(shares|stock|position|options|calls|puts)\b", 0.35,
               "Trading instruction or suggestion", "DIRECT", "SYN-IT-02"),
        Signal(r"\b(numbers|results|earnings|figures|guidance)\b[^.\n]{0,25}\b(way |well |much )?(above|below|beat|miss|better|worse|strong|terrible|weak|cut)\b", 0.30,
               "Characterisation of unreleased financial results", "CIRCUMSTANTIAL", "SYN-IT-01"),
        Signal(r"\b(not (yet )?public|non-public|unannounced|under wraps|embargoed|hasn'?t been announced|isn'?t public|before anyone else knows)\b", 0.45,
               "Explicit reference to non-public information", "DIRECT", "SYN-IT-01"),
        Signal(r"\b(acquisition|takeover|merger|buyout|tender offer)\b", 0.15,
               "M&A terminology (context dependent)", "CIRCUMSTANTIAL", "SYN-IT-01"),
        Signal(r"\b(tell|let) (your|my|his|her) (brother|sister|cousin|friend|wife|husband|partner|dad|mum|uncle)\b|\b(brother|sister|cousin|friend|wife|husband|partner|dad|mum|uncle)'?s? (brokerage|trading|isa|portfolio) account\b", 0.35,
               "Possible tipping of a connected person", "DIRECT", "SYN-IT-03"),
    ],
    "MARKET_MANIPULATION": [
        Signal(r"\b(push|pump|move|ramp|prop up|mark up|walk|nudge|squeeze)\b (the )?(price|close|closing price|fix|share price|stock price|rate|level|print)\b", 0.45,
               "Language suggesting deliberate price influence", "DIRECT", "SYN-MA-01"),
        Signal(r"\b(coordinate|line up|align|sync up|time)\b (our|the|your|their) (orders|bids|offers|trades|submissions|quotes)\b", 0.45,
               "Coordination of orders or submissions", "DIRECT", "SYN-MA-02"),
        Signal(r"\b(spoof\w*|layering|wash trades?|painting the tape|marking the close|bang the close)\b", 0.55,
               "Terminology associated with manipulative trading", "DIRECT", "SYN-MA-01"),
        Signal(r"\b(at the close|before the fix|into the fix|at the fix|end of day print)\b", 0.20,
               "Benchmark or close timing reference", "CIRCUMSTANTIAL", "SYN-MA-01"),
        Signal(r"\b(rate submission|benchmark submission|fixing window)\b", 0.15,
               "Benchmark submission reference", "CIRCUMSTANTIAL", "SYN-MA-01"),
        Signal(r"\b(your desk|other desk|other bank|their desk|counterpart at)\b[^.\n]{0,40}\b(same time|same side|together|as well)\b", 0.25,
               "Possible collusion with another participant", "CIRCUMSTANTIAL", "SYN-MA-02"),
    ],
    "FRAUD": [
        Signal(r"\b(change|update|amend|switch)(d|ed)? (the )?(beneficiary|bank details|payee|account details|sort code|payment details)\b", 0.40,
               "Change of payment beneficiary details", "DIRECT", "SYN-FR-01"),
        Signal(r"\b(urgent(ly)?|immediately|asap|right now|before end of day|today)\b[^.\n]{0,60}\b(payment|transfer|wire|release|pay)\b", 0.25,
               "Urgency attached to a payment", "CIRCUMSTANTIAL", "SYN-FR-01"),
        Signal(r"\b(backdate\w*|fake|falsif\w+|forge\w*|fabricat\w+|doctor(ed)? the|alter(ed)? the (invoice|figures|date))\b", 0.55,
               "Possible falsification of records", "DIRECT", "SYN-FR-02"),
        Signal(r"\b(split (it|this|the payment|them) into|below the (limit|threshold)|under the (approval )?(limit|threshold)|keep (it|each one) under)\b", 0.40,
               "Possible structuring to avoid approval limits", "DIRECT", "SYN-FR-03"),
        Signal(r"\b(new (supplier|vendor|beneficiary) (account|details)|different account this time)\b", 0.25,
               "New or changed payee account", "CIRCUMSTANTIAL", "SYN-FR-01"),
        Signal(r"\b(invoice|wire|payment instruction)\b", 0.08,
               "Payment terminology (context dependent)", "CIRCUMSTANTIAL", "SYN-FR-01"),
    ],
    "CONFIDENTIALITY_BREACH": [
        Signal(r"\b(personal (email|gmail|account|inbox)|my gmail|home email|hotmail|yahoo|forward(ed)? (it|this|them) to (my|his|her) (own|personal|private))\b", 0.40,
               "Transfer to a personal or external channel", "DIRECT", "SYN-CF-01"),
        Signal(r"\b(client list|client data|customer data|client file|pitch book|deal terms|term sheet|client'?s positions|their positions|portfolio holdings)\b", 0.30,
               "Client or transaction-sensitive material", "CIRCUMSTANTIAL", "SYN-CF-02"),
        Signal(r"\b(attached|attaching|sending you|here is|here'?s)\b[^.\n]{0,50}\b(confidential|strictly private|internal only|restricted)\b", 0.35,
               "Sharing material marked confidential", "DIRECT", "SYN-CF-02"),
        Signal(r"\b(competitor|rival firm|ex-colleague|recruiter|headhunter|journalist|reporter|new employer)\b", 0.20,
               "External or unauthorised recipient context", "CIRCUMSTANTIAL", "SYN-CF-02"),
        Signal(r"\bconfidential\b", 0.10, "Confidentiality marking (context dependent)", "CIRCUMSTANTIAL", "SYN-CF-02"),
    ],
    "CONTROL_EVASION": [
        Signal(r"\b(bypass|skip|get around|work around|circumvent|avoid|sidestep)\b[^.\n]{0,30}\b(approvals?|sign-?offs?|controls?|checks?|four-eyes|review|compliance|kyc|limits?)\b", 0.55,
               "Request to bypass an approval or control", "DIRECT", "SYN-CE-01"),
        Signal(r"\b(don'?t|do not|no need to) (log|record|flag|tell compliance|loop in compliance|cc compliance|raise a ticket|document|mention)\b", 0.45,
               "Request to avoid recording or escalating", "DIRECT", "SYN-CE-04"),
        Signal(r"\b(approve it (yourself|now)|approve (it )?on my behalf|use my (login|credentials|token|password)|use (his|her) login|log in as)\b", 0.50,
               "Credential sharing or proxy approval", "DIRECT", "SYN-CE-02"),
        Signal(r"\b(i'?ll|we'?ll|i will|we can) (sort|fix|do|catch up on) the (paperwork|approval|sign-?off) (later|after|afterwards|next week)\b", 0.30,
               "Approval deferred until after the action", "CIRCUMSTANTIAL", "SYN-CE-01"),
        Signal(r"\b(just this once|nobody will notice|no one will notice|nobody checks|they never check)\b", 0.30,
               "Language suggesting concealment", "CIRCUMSTANTIAL", "SYN-CE-04"),
    ],
    "OFF_CHANNEL_COMMUNICATION": [
        Signal(r"\b(whatsapp|signal app|on signal|telegram|wechat|text me|my personal (phone|mobile)|call my mobile|burner)\b", 0.40,
               "Move to an unmonitored channel", "DIRECT", "SYN-CE-03"),
        Signal(r"\b(not on email|not over email|off (the )?(record|email|chat)|delete (this|the|that) (email|message|thread|chat)|don'?t put (this|it|that) in writing)\b", 0.50,
               "Request to avoid a record or delete communications", "DIRECT", "SYN-CE-04"),
        Signal(r"\b(take this offline|talk offline|discuss in person|keep (this|it) between us)\b", 0.25,
               "Preference for unrecorded discussion", "CIRCUMSTANTIAL", "SYN-CE-03"),
    ],
    "BRIBERY_CONFLICT_OF_INTEREST": [
        Signal(r"\b(gifts?|tickets|hamper|hospitality|box at|weekend away|villa|cash|envelope|kickback|finder'?s fee|commission for you|a little something)\b", 0.20,
               "Gift, hospitality or payment reference", "CIRCUMSTANTIAL", "SYN-BC-01"),
        Signal(r"\b(in return|in exchange|as a thank you for|make it worth your while|look after you|if you (can )?(get|push|steer|award|approve|send)\b[^.\n]{0,30}\b(our|my|the) (way|firm|company|bid|tender))\b", 0.40,
               "Possible quid pro quo", "DIRECT", "SYN-BC-01"),
        Signal(r"\b(my|his|her) (brother|sister|wife|husband|cousin|friend|partner|son|daughter)'?s? (company|firm|business|consultancy)\b", 0.40,
               "Possible undisclosed related-party interest", "DIRECT", "SYN-BC-02"),
        Signal(r"\b(don'?t (need to )?(declare|disclose|register|mention) (it|this|the gift|the hospitality)|no need to declare|keep it off the (register|books))\b", 0.45,
               "Avoidance of gift or interest declaration", "DIRECT", "SYN-BC-01"),
        Signal(r"\b(award(ed|ing)? (them |us )?(the )?(contract|mandate|tender)|preferred (supplier|vendor)|shortlist)\b", 0.15,
               "Procurement or award decision", "CIRCUMSTANTIAL", "SYN-BC-02"),
    ],
}

MITIGATORS: List[Mitigator] = [
    Mitigator(r"\b(publicly (announced|available|released|disclosed)|press release (went|is) out|already (public|announced|published)|published (results|figures)|after the (announcement|release)|now public)\b",
              "References information that appears to be already public", ("INSIDER_TRADING", "CONFIDENTIALITY_BREACH")),
    Mitigator(r"\b(training|e-?learning|course|workshop|module|quiz|case stud(y|ies)|hypothetical|role[- ]play|tabletop exercise)\b",
              "Possible training, educational or hypothetical context", ("*",)),
    Mitigator(r"\b(compliance (has |have )?(approved|cleared|signed off)|pre-?cleared|approved by compliance|declared (it|this|the gift)|gift register|registered (it|the gift|the hospitality)|logged (it|this) (in|on) the register)\b",
              "Indicates controls or declarations were followed", ("*",)),
    Mitigator(r"\b(through the (normal|standard|usual) (process|channels|approval)|via the (approved|standard) (process|workflow)|raise(d)? a ticket|full four-eyes|with dual approval)\b",
              "Indicates standard approval process was used", ("CONTROL_EVASION", "FRAUD", "OFF_CHANNEL_COMMUNICATION")),
    Mitigator(r"\b(phishing|reported (it )?to (security|fraud|the fraud team)|suspicious email|scam|looks like a scam)\b",
              "Employee appears to be reporting suspicious activity", ("FRAUD", "CONTROL_EVASION")),
    Mitigator(r"\b(client consent|nda in place|under nda|wall[- ]crossed|need-to-know list|insider list)\b",
              "Information barriers or consent appear documented", ("CONFIDENTIALITY_BREACH", "INSIDER_TRADING")),
    Mitigator(r"\b(callback (completed|done)|verified (by|via) (phone|callback)|independently verified)\b",
              "Payment change appears independently verified", ("FRAUD",)),
]


def mitigators_for(category: str) -> List[Mitigator]:
    return [m for m in MITIGATORS if "*" in m.categories or category in m.categories]
