"""LangGraph runner for auditable council executions.

The graph never executes actions. It produces validated positions and a synthesis;
the existing proposal/confirmation flow remains the only write authority.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select

from app.shared.db.session import AsyncSessionLocal
from app.shared.openai_client import complete, complete_with_web_search
from ..models import AgentRun, CaseClaim, CaseEvidence, CouncilRun, CouncilRunEvent, DecisionCase
from .contracts import AgentPosition
from .policy import policy_for, select_agents
from .prompts import MANDATES, SYSTEM


class CouncilState(TypedDict, total=False):
    question: str
    evidence: list[dict[str, str]]
    agents: list[str]
    positions: list[dict[str, Any]]
    critic: dict[str, Any]
    synthesis: dict[str, Any]
    status: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


async def _event(db, run_id: UUID, event_type: str, **payload: Any) -> None:
    db.add(CouncilRunEvent(council_run_id=run_id, event_type=event_type, payload=payload))
    await db.flush()


async def _position(agent: str, question: str, evidence: list[dict[str, str]], web_allowed: bool) -> AgentPosition:
    prompt = json.dumps({
        "agent": agent,
        "mandate": MANDATES[agent],
        "question": question,
        "evidence": evidence,
        "schema": AgentPosition.model_json_schema(),
        "rules": ["Only use supplied evidence IDs.", "Prefer a safe, reversible recommendation over asking a question.", "Ask at most one open question, only when its answer would materially change the decision.", "Return JSON only."],
    }, ensure_ascii=False)
    if web_allowed and agent == "legal":
        raw, _ = await asyncio.to_thread(complete_with_web_search, system=SYSTEM, user=prompt, max_output_tokens=1400, timeout_seconds=30)
    else:
        raw = await asyncio.to_thread(complete, system=SYSTEM, user=prompt, max_output_tokens=1400, json_mode=True, timeout_seconds=30)
    # Providers occasionally label an uncited recommendation as a `fact`.
    # Normalize it before strict validation so one bad label does not abort all
    # expert branches. It remains visibly low-confidence/assumption data.
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("agent response must be an object")
    allowed_ids = {item["id"] for item in evidence}
    for claim in payload.get("claims", []) if isinstance(payload.get("claims"), list) else []:
        if not isinstance(claim, dict):
            continue
        cited = [str(item) for item in claim.get("evidence_ids", []) if str(item) in allowed_ids]
        claim["evidence_ids"] = cited
        if claim.get("kind") == "fact" and not cited:
            claim["kind"] = "assumption"
            claim["confidence"] = "low"
    parsed = AgentPosition.model_validate(payload)
    if parsed.agent_key != agent:
        parsed.agent_key = agent
    for claim in parsed.claims:
        claim.evidence_ids = [item for item in claim.evidence_ids if item in allowed_ids]
        if claim.kind == "fact" and not claim.evidence_ids:
            claim.kind = "assumption"
            claim.confidence = "low"
    return parsed


def _critic(positions: list[dict[str, Any]], evidence_ids: set[str]) -> dict[str, Any]:
    rejected, accepted, conflicts = [], [], []
    seen: dict[str, str] = {}
    for position in positions:
        for claim in position.get("claims", []):
            statement = str(claim.get("statement", ""))
            cited = [item for item in claim.get("evidence_ids", []) if item in evidence_ids]
            key = statement.casefold()[:180]
            if claim.get("kind") == "fact" and not cited:
                rejected.append({"agent": position["agent_key"], "statement": statement, "reason": "fact_without_citation"})
                continue
            if key in seen and seen[key] != position["agent_key"]:
                conflicts.append({"statement": statement, "agents": [seen[key], position["agent_key"]], "reason": "duplicated_conclusion"})
            seen[key] = position["agent_key"]
            accepted.append({"agent": position["agent_key"], "statement": statement, "evidence_ids": cited, "kind": claim.get("kind")})
    return {"accepted_claims": accepted, "rejected_claims": rejected, "conflicts": conflicts, "material_conflict": bool(conflicts), "decision_blocking_gap": not accepted}


async def _critic_with_model(positions: list[dict[str, Any]], evidence: list[dict[str, str]]) -> dict[str, Any]:
    """A separate critic run evaluates public positions; deterministic checks remain a guardrail."""
    baseline = _critic(positions, {item["id"] for item in evidence})
    prompt = json.dumps({"positions": positions, "deterministic_checks": baseline, "evidence": evidence, "task": "Act as an independent critic. Return JSON with accepted_claims (only claims supported by evidence), rejected_claims, conflicts, material_conflict and decision_blocking_gap. Do not create new facts."}, ensure_ascii=False)
    try:
        raw = await asyncio.to_thread(complete, system=SYSTEM, user=prompt, max_output_tokens=1200, json_mode=True, timeout_seconds=30)
        proposed = json.loads(raw)
        if not isinstance(proposed, dict):
            return baseline
        # The deterministic layer is authoritative on citation validity.
        proposed["accepted_claims"] = baseline["accepted_claims"]
        proposed["rejected_claims"] = [*baseline["rejected_claims"], *proposed.get("rejected_claims", [])][:20]
        proposed["conflicts"] = [*baseline["conflicts"], *proposed.get("conflicts", [])][:10]
        proposed["material_conflict"] = bool(proposed["conflicts"])
        proposed["decision_blocking_gap"] = not proposed["accepted_claims"]
        return proposed
    except Exception:
        return baseline


async def _strategize_with_model(critic: dict[str, Any], question: str) -> dict[str, Any]:
    if critic["decision_blocking_gap"]:
        return {"statement": "Qaror uchun tekshirilgan dalil yetarli emas.", "open_questions": ["Birlamchi hujjat, mas’ul javobi yoki tizimdagi tegishli ijro holatini biriktiring."], "sources": []}
    prompt = json.dumps({"question": question, "accepted_claims": critic["accepted_claims"], "conflicts": critic["conflicts"], "task": "Act as strategist. Use only accepted_claims. Return JSON {statement, open_questions, sources}. Give 2-3 bounded options with owner, deadline and success metric. Do not invent facts."}, ensure_ascii=False)
    try:
        raw = await asyncio.to_thread(complete, system=SYSTEM, user=prompt, max_output_tokens=1400, json_mode=True, timeout_seconds=30)
        output = json.loads(raw)
        if isinstance(output, dict) and output.get("statement"):
            questions = [str(item)[:500] for item in output.get("open_questions", []) if isinstance(item, str) and len(item.strip()) >= 8][:2]
            return {"statement": str(output["statement"])[:4000], "open_questions": questions, "sources": []}
    except Exception:
        pass
    return {"statement": "Tasdiqlangan dalillarga asoslangan tavsiya: " + " ".join(claim["statement"] for claim in critic["accepted_claims"][:3]), "open_questions": [], "sources": []}


async def execute_run(run_id: UUID) -> None:
    """Execute exactly one queued run. Safe to retry: terminal runs are ignored."""
    async with AsyncSessionLocal() as db:
        run = (await db.execute(select(CouncilRun).where(CouncilRun.id == run_id).with_for_update())).scalar_one_or_none()
        if not run or run.status not in {"queued", "preparing"}:
            return
        case = await db.get(DecisionCase, run.case_id)
        if not case or case.status == "deleted":
            run.status = "failed"
            await _event(db, run.id, "run.failed", code="case_not_found")
            await db.commit()
            return
        evidence_rows = (await db.execute(select(CaseEvidence).where(CaseEvidence.case_id == case.id))).scalars().all()
        policy = policy_for(case.sensitivity)
        requested = list((run.prompt_metadata or {}).get("agent_keys", []))
        agents = select_agents(requested, len(evidence_rows))
        question = str((run.prompt_metadata or {}).get("question") or case.question).strip()
        evidence = [{"id": str(item.id), "label": item.label, "kind": item.kind, "excerpt": (item.excerpt or "")[:1200]} for item in evidence_rows]
        # Claim the run under a row lock before any model call. Kafka may redeliver
        # the same command, but only one worker can transition queued -> preparing.
        run.status = "preparing"
        await _event(db, run.id, "run.preparing", agents=agents, evidence_count=len(evidence))
        if not policy.external_provider_allowed:
            run.status = "needs_evidence"
            run.result = {"provider": "policy_blocked", "findings": [], "synthesis": {"statement": "Ushbu maxfiylik darajasida tasdiqlangan private model mavjud emas; tashqi providerga ma’lumot yuborilmadi.", "open_questions": ["Private inference providerini ulang yoki ruxsatli ichki dalil bilan ishlang."]}, "requires_human_confirmation": True}
            await _event(db, run.id, "evidence.required", code="private_provider_required")
            await db.commit()
            return
        run.status = "analyzing"
        await _event(db, run.id, "node.started", node="experts")
        await db.commit()

    async def experts_node(state: CouncilState) -> dict[str, Any]:
        started = time.monotonic()
        tasks = [_position(agent, state["question"], state["evidence"], policy.web_allowed) for agent in state["agents"] if agent in MANDATES]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        positions = [position.model_dump() for position in responses if isinstance(position, AgentPosition)]
        if not positions:
            raise RuntimeError("all_expert_agents_failed")
        return {"positions": positions, "latency_ms": int((time.monotonic() - started) * 1000)}

    async def critic_node(state: CouncilState) -> dict[str, Any]:
        return {"critic": await _critic_with_model(state["positions"], state["evidence"])}

    async def strategist_node(state: CouncilState) -> dict[str, Any]:
        critic = state["critic"]
        if critic["decision_blocking_gap"]:
            return {"status": "needs_evidence", "synthesis": {"statement": "Qaror uchun tekshirilgan dalil yetarli emas.", "open_questions": ["Birlamchi hujjat, mas’ul javobi yoki tizimdagi tegishli ijro holatini biriktiring."], "sources": []}}
        return {"status": "completed", "synthesis": await _strategize_with_model(critic, state["question"])}

    graph = StateGraph(CouncilState)
    graph.add_node("experts", experts_node)
    graph.add_node("critic", critic_node)
    graph.add_node("strategist", strategist_node)
    graph.add_edge(START, "experts")
    graph.add_edge("experts", "critic")
    graph.add_edge("critic", "strategist")
    graph.add_edge("strategist", END)
    try:
        state = await graph.compile().ainvoke({"question": question, "evidence": evidence, "agents": agents})
    except Exception as exc:
        async with AsyncSessionLocal() as db:
            run = await db.get(CouncilRun, run_id)
            if run:
                run.status = "failed"
                run.result = {"provider": "openai", "error": type(exc).__name__, "requires_human_confirmation": True}
                await _event(db, run.id, "run.failed", code=type(exc).__name__)
                await db.commit()
        return

    async with AsyncSessionLocal() as db:
        run = await db.get(CouncilRun, run_id)
        case = await db.get(DecisionCase, run.case_id) if run else None
        if not run or not case:
            return
        positions = state.get("positions", [])
        for position in positions:
            agent_run = AgentRun(council_run_id=run.id, agent_key=position["agent_key"], status="completed", model="openai", input_hash=_hash({"question": question, "evidence": evidence}), output=position, completed_at=_now())
            db.add(agent_run)
            for claim in position.get("claims", []):
                db.add(CaseClaim(case_id=case.id, agent_key=position["agent_key"], statement=claim["statement"], claim_type="supported" if claim.get("evidence_ids") else "hypothesis", confidence={"high": 80, "medium": 60, "low": 35}.get(claim.get("confidence"), 35), evidence_ids=claim.get("evidence_ids", [])))
        critic = state.get("critic", {})
        db.add(AgentRun(council_run_id=run.id, agent_key="critic", status="completed", model=None, input_hash=_hash(positions), output=critic, completed_at=_now()))
        synthesis = state.get("synthesis", {})
        db.add(AgentRun(council_run_id=run.id, agent_key="strategist", status="completed", model="openai", input_hash=_hash(critic), output=synthesis, completed_at=_now()))
        run.status = state.get("status", "completed")
        run.provider = "openai"
        run.result = {"provider": "openai", "findings": positions, "critic": critic, "synthesis": synthesis, "requires_human_confirmation": True}
        case.status = "council_review"
        case.summary = synthesis.get("statement")
        await _event(db, run.id, "run.completed" if run.status == "completed" else "evidence.required", status=run.status)
        await db.commit()
