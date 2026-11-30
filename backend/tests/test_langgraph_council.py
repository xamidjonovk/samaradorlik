from pydantic import ValidationError

from app.domains.ai_command_center.council.contracts import AgentPosition, CouncilClaim
from app.domains.ai_command_center.council.policy import policy_for, select_agents


def test_confidential_policy_never_allows_external_provider_or_web():
    policy = policy_for("confidential")
    assert not policy.external_provider_allowed
    assert not policy.web_allowed


def test_internal_policy_allows_approved_external_retrieval():
    policy = policy_for("internal")
    assert policy.external_provider_allowed
    assert policy.web_allowed


def test_agent_selection_always_has_critic_and_strategist():
    assert select_agents(["operations", "legal"], 3) == ["operations", "legal", "critic", "strategist"]


def test_fact_claim_requires_citation():
    try:
        AgentPosition(
            agent_key="operations",
            position="Dalilsiz fakt",
            claims=[CouncilClaim(statement="Fakt", kind="fact")],
            recommended_next_step="Tekshirish",
        )
    except ValidationError:
        return
    raise AssertionError("Citation-free fact must be rejected")
