"""The six specialised investigators. Each is independently instantiable and testable."""
from __future__ import annotations

from typing import Dict, List

from .base import BaseInvestigator


class InsiderTradingInvestigator(BaseInvestigator):
    name = "InsiderTradingInvestigator"
    mission = "Assess possible misuse or disclosure of material non-public information (MNPI)."
    categories = ["INSIDER_TRADING"]
    policy_ids = ["SYN-IT-01", "SYN-IT-02", "SYN-IT-03"]
    missing_context_defaults = [
        "Whether the information was already public at the time of sending",
        "Whether the sender and recipients were on the relevant insider list",
        "Whether any related trading activity occurred",
    ]
    extra_instructions = "Distinguish discussion of already-published results from unreleased information."


class MarketAbuseInvestigator(BaseInvestigator):
    name = "MarketAbuseInvestigator"
    mission = "Assess suspicious coordination, price or benchmark influence, and collusion."
    categories = ["MARKET_MANIPULATION"]
    policy_ids = ["SYN-MA-01", "SYN-MA-02"]
    missing_context_defaults = [
        "Order and execution data for the referenced instrument and time window",
        "Whether the counterparties are legitimate clients being serviced",
        "Whether the language refers to legitimate hedging or client facilitation",
    ]
    extra_instructions = "Legitimate market-making and client facilitation also use price language; weigh intent."


class FraudInvestigator(BaseInvestigator):
    name = "FraudInvestigator"
    mission = "Assess suspicious payment instructions, falsified approvals or records, and potential fraud."
    categories = ["FRAUD"]
    policy_ids = ["SYN-FR-01", "SYN-FR-02", "SYN-FR-03"]
    missing_context_defaults = [
        "Whether the beneficiary change was independently verified",
        "Payment system records for the referenced transaction",
        "Whether the requester is authorised to initiate the payment",
    ]
    extra_instructions = "An employee REPORTING a suspicious request is not committing fraud."


class ConfidentialityInvestigator(BaseInvestigator):
    name = "ConfidentialityInvestigator"
    mission = "Assess unauthorised disclosure of client, transaction or business-sensitive information."
    categories = ["CONFIDENTIALITY_BREACH"]
    policy_ids = ["SYN-CF-01", "SYN-CF-02"]
    missing_context_defaults = [
        "Whether recipients are authorised to receive the material",
        "Data classification of any attachment",
        "Whether client consent or an NDA covers the disclosure",
    ]


class ControlEvasionInvestigator(BaseInvestigator):
    name = "ControlEvasionInvestigator"
    mission = "Assess attempts to bypass approvals, monitoring, recording or other internal controls, including moving to unmonitored channels."
    categories = ["CONTROL_EVASION", "OFF_CHANNEL_COMMUNICATION"]
    policy_ids = ["SYN-CE-01", "SYN-CE-02", "SYN-CE-03", "SYN-CE-04"]
    missing_context_defaults = [
        "Whether an approved exception or emergency procedure applied",
        "Whether the referenced approval was later obtained",
        "Whether the alternative channel is an approved, recorded channel",
    ]


class BriberyConflictInvestigator(BaseInvestigator):
    name = "BriberyConflictInvestigator"
    mission = "Assess possible improper inducements, undeclared gifts or hospitality, and conflicts of interest."
    categories = ["BRIBERY_CONFLICT_OF_INTEREST"]
    policy_ids = ["SYN-BC-01", "SYN-BC-02"]
    missing_context_defaults = [
        "Gift and hospitality register entries",
        "Whether any personal interest was disclosed",
        "Who made the related business decision and when",
    ]


ALL_AGENTS: List[BaseInvestigator] = [
    InsiderTradingInvestigator(),
    MarketAbuseInvestigator(),
    FraudInvestigator(),
    ConfidentialityInvestigator(),
    ControlEvasionInvestigator(),
    BriberyConflictInvestigator(),
]
AGENT_REGISTRY: Dict[str, BaseInvestigator] = {a.name: a for a in ALL_AGENTS}
