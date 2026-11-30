from __future__ import annotations

from dataclasses import dataclass

EXPERT_AGENTS = {"operations", "finance", "legal", "district"}
ALWAYS_REQUIRED = {"critic", "strategist"}


@dataclass(frozen=True)
class CouncilPolicy:
    sensitivity: str
    external_provider_allowed: bool
    web_allowed: bool


def policy_for(sensitivity: str) -> CouncilPolicy:
    # Never let a request-body flag weaken this server-side rule.
    if sensitivity == "internal":
        return CouncilPolicy(sensitivity, True, True)
    return CouncilPolicy(sensitivity, False, False)


def select_agents(requested: list[str], evidence_count: int) -> list[str]:
    experts = [key for key in requested if key in EXPERT_AGENTS]
    if not experts:
        experts = ["operations"]
    return [*dict.fromkeys(experts), "critic", "strategist"]
