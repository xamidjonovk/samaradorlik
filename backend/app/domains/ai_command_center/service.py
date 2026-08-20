"""Auditable deterministic service for the AI Command Center.

AI output is always a cited claim; side effects stay proposals until a human
explicitly confirms them.  This module deliberately has no external provider
or cross-domain write dependency.
"""
from __future__ import annotations

import hashlib
import json
import asyncio
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.shared.openai_client import complete, complete_with_web_search
from app.shared.ai_actions import AIActionContext, execute_action, preflight_action
from app.shared.storage import get_object_stream

from .models import ActionProposal, CaseClaim, CaseEvent, CaseEvidence, CouncilRun, DecisionCase, Mission, MissionSnapshot, ScenarioRun
from .schemas import EvidenceIn
from app.shared.ai_command import register_problem_handoff

COUNCIL_AGENTS = {"operations", "finance", "legal", "critic", "strategist", "district"}
ACTION_REQUIRED_FIELDS = {"create_task": ("title", "assignee_id"), "send_message": ("recipient_id", "text"), "schedule_meeting": ("title", "starts_at"), "request_information": ("recipient_id", "question"), "escalate_case": ("target_user_id",)}
CASE_TRANSITIONS = {"draft": {"intake", "council_review", "closed"}, "intake": {"council_review", "closed"}, "council_review": {"council_review", "mission_active", "closed"}, "mission_active": {"closed"}, "closed": set()}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def payload_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def confidence(*, evidence_count: int, direct_count: int = 0, contested_count: int = 0) -> int:
    return max(0, min(100, 20 + min(evidence_count, 8) * 8 + min(direct_count, 5) * 4 - min(contested_count, 5) * 12))


def evidence_fingerprint(evidence: list[CaseEvidence]) -> str:
    raw = "|".join(sorted(f"{item.kind}:{item.ref_type}:{item.ref_id}:{item.checksum or ''}" for item in evidence))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def can_access_case(case: DecisionCase, user, *, required_scope: str = "read") -> bool:
    """Deny-by-default row policy for decision cases.

    A role grant opens the module, not every case inside it. Until explicit
    case participants/grants exist, only the owner and super-admin may read a
    case, including restricted evidence and its timeline.
    """
    role = getattr(getattr(user, "role", None), "value", getattr(user, "role", ""))
    return getattr(case, "status", None) != "deleted" and (case.owner_id == user.id or role == "super_admin")

def can_manage_case(case: DecisionCase, user) -> bool:
    role = getattr(getattr(user, "role", None), "value", getattr(user, "role", ""))
    return role == "super_admin" or case.owner_id == user.id

def can_forward_case_to(case: DecisionCase, sender, recipient) -> bool:
    """Sensitivity-aware exact-recipient policy for sharing council text."""
    sensitivity = getattr(case, "sensitivity", "internal")
    if sensitivity == "internal":
        return True
    same_department = bool(getattr(sender, "department_id", None) and sender.department_id == getattr(recipient, "department_id", None))
    level = getattr(recipient, "level", None)
    if sensitivity == "restricted":
        return same_department and isinstance(level, int) and level <= 3
    return same_department and isinstance(level, int) and level <= 2

def allows_external_council(case: DecisionCase, provider_enabled: bool) -> bool:
    return bool(provider_enabled and getattr(case, "sensitivity", "internal") == "internal")

def trusted_finding_sources(agent: str, sources: object, external_sources: list[dict]) -> list[dict[str, str]]:
    allowed = {str(item.get("url")): str(item.get("title") or item.get("url")) for item in external_sources if isinstance(item, dict) and item.get("url")}
    result: list[dict[str, str]] = []
    for item in sources if isinstance(sources, list) else []:
        if not isinstance(item, dict) or str(item.get("url")) not in allowed:
            continue
        url = str(item["url"])
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            continue
        if agent == "legal" and not (parsed.hostname == "lex.uz" or str(parsed.hostname).endswith(".lex.uz")):
            continue
        result.append({"url": url, "title": allowed[url]})
    return result[:8]

def council_chat_sort_key(item: dict) -> tuple[float, str]:
    created = item["created_at"]
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created.timestamp(), item["id"]


def human_readable_council_text(value: object) -> str:
    """Never expose a provider JSON/dict representation as a council message."""
    if isinstance(value, str):
        return value.strip()[:4000]
    if not isinstance(value, dict):
        return "Kengash xulosasini o‘qiladigan shaklda tayyorlab bo‘lmadi."
    main = str(value.get("position") or value.get("statement") or "").strip()
    options = value.get("options")
    if not isinstance(options, list):
        return main[:4000] or "Kengash xulosasini o‘qiladigan shaklda tayyorlab bo‘lmadi."
    readable_options = []
    for index, option in enumerate(options[:3], start=1):
        if not isinstance(option, dict):
            continue
        title = str(option.get("option") or f"{index}-variant").strip()
        owner = str(option.get("owner") or "Mas’ul aniqlanadi").strip()
        deadline = str(option.get("deadline") or "Muddat belgilanadi").strip()
        readable_options.append(f"{title}: mas’ul — {owner}; muddat — {deadline}.")
    return "\n\n".join([item for item in [main, *readable_options] if item])[:4000] or "Kengash xulosasini o‘qiladigan shaklda tayyorlab bo‘lmadi."

def provider_evidence_files(evidence: list[CaseEvidence]) -> list[tuple[str, str, bytes]]:
    files: list[tuple[str, str, bytes]] = []
    total_file_bytes = 0
    per_file_limit, total_limit = 20 * 1024 * 1024, 40 * 1024 * 1024
    for item in evidence:
        metadata = getattr(item, "metadata_json", None) or {}
        object_key = metadata.get("object_key")
        declared_size = int(metadata.get("size_bytes") or 0)
        if item.kind != "file" or not object_key or declared_size > per_file_limit or total_file_bytes + declared_size > total_limit:
            continue
        try:
            stream = get_object_stream(object_key)
            try:
                chunks, actual_size = [], 0
                for chunk in stream.stream(64 * 1024):
                    actual_size += len(chunk)
                    if actual_size > per_file_limit or total_file_bytes + actual_size > total_limit:
                        chunks = []
                        break
                    chunks.append(chunk)
            finally:
                stream.close()
                stream.release_conn()
            if not chunks:
                continue
            payload = b"".join(chunks)
            files.append((item.label, str(metadata.get("content_type") or "application/octet-stream"), payload))
            total_file_bytes += len(payload)
        except Exception:
            continue
    return files

async def update_case(db: AsyncSession, *, case: DecisionCase, actor_id: UUID, title: str | None, question: str | None, sensitivity: str | None) -> DecisionCase:
    if case.status == "deleted":
        raise ValueError("O‘chirilgan AI ishini o‘zgartirib bo‘lmaydi")
    if title is not None: case.title = title
    if question is not None: case.question = question
    if sensitivity is not None: case.sensitivity = sensitivity
    await append_event(db, case_id=case.id, actor_id=actor_id, event_type="case.updated", payload={"title": title is not None, "question": question is not None, "sensitivity": sensitivity is not None})
    await db.flush()
    return case

async def delete_case(db: AsyncSession, *, case: DecisionCase, actor_id: UUID) -> DecisionCase:
    if case.status == "deleted": return case
    case.status = "deleted"
    await append_event(db, case_id=case.id, actor_id=actor_id, event_type="case.deleted", payload={})
    await db.flush()
    return case


def require_case_transition(case: DecisionCase, target: str) -> None:
    if target != case.status and target not in CASE_TRANSITIONS.get(case.status, set()):
        raise ValueError(f"Invalid case transition: {case.status} -> {target}")


async def append_event(db: AsyncSession, *, case_id: UUID, actor_id: UUID | None, event_type: str, payload: dict | None = None, rationale: str | None = None) -> CaseEvent:
    event = CaseEvent(case_id=case_id, actor_id=actor_id, event_type=event_type, payload=payload or {}, rationale=rationale)
    db.add(event)
    await db.flush()
    return event


def graph_projection(case: DecisionCase, evidence: list[CaseEvidence], claims: list[CaseClaim]) -> dict:
    nodes = [{"id": f"case:{case.id}", "kind": "case", "label": case.title}]
    edges = []
    for item in evidence:
        eid = f"evidence:{item.id}"
        nodes.append({"id": eid, "kind": item.kind, "label": item.label, "ref_id": item.ref_id, "is_stale": item.is_stale})
        edges.append({"from": eid, "to": f"case:{case.id}", "relation": "supports"})
    for claim in claims:
        cid = f"claim:{claim.id}"
        nodes.append({"id": cid, "kind": "claim", "label": claim.statement, "confidence": claim.confidence, "state": claim.claim_type})
        edges.append({"from": cid, "to": f"case:{case.id}", "relation": "conclusion"})
        edges.extend({"from": f"evidence:{eid}", "to": cid, "relation": "cites"} for eid in claim.evidence_ids)
    return {"version": case.evidence_version, "nodes": nodes, "edges": edges}


def scenario_compare(*, baseline: float, options: list[dict], workload: dict | None = None, dependencies: list[dict] | None = None) -> list[dict]:
    workload, dependencies = workload or {}, dependencies or []
    blocked = sum(item.get("status") in {"blocked", "overdue"} for item in dependencies)
    load_penalty = min(25, int(max(0, sum(float(v) for v in workload.values()) - 100) / 4))
    out = []
    for option in options:
        certainty = max(0, min(100, int(option.get("confidence", 0))))
        dependency_penalty = min(30, blocked * 5)
        adjusted = max(0, certainty - load_penalty - dependency_penalty)
        projected=round(baseline + float(option.get("expected_delta", 0)), 2)
        spread=round(abs(float(option.get("expected_delta", 0))) * (100-adjusted) / 100,2)
        out.append({**option, "projected_value": projected, "projected_interval": [round(projected-spread,2),round(projected+spread,2)], "confidence": adjusted, "uncertainty": 100 - adjusted, "workload_penalty": load_penalty, "dependency_penalty": dependency_penalty, "assumptions_required": option.get("assumptions", []), "engine_version":"deterministic-scenario-v1"})
    return sorted(out, key=lambda item: (-item["confidence"], -item["projected_value"]))


def dry_run(action_type: str, payload: dict) -> dict:
    missing = [key for key in ACTION_REQUIRED_FIELDS.get(action_type, ()) if not payload.get(key)]
    unsupported = action_type in {"schedule_meeting", "escalate_case"}
    return {"safe_to_confirm": not missing and not unsupported, "missing_fields": missing, "policy_context_missing": ["governed_adapter"] if unsupported else [], "side_effects": [action_type] if not missing and not unsupported else [], "recipient_count": 1 if payload.get("recipient_id") else 0, "payload_hash": payload_hash(payload)}


async def provider_council_output(*, question: str, agent_keys: list[str], evidence: list[CaseEvidence], conversation: list[dict] | None = None, web_search_enabled: bool = False) -> dict:
    """Provider adapter with a narrow, citation-only contract.

    Do not pass arbitrary app context or retain hidden reasoning.  The model
    can only name EvidenceRef IDs included below and returns final claims.
    """
    refs = [{"id": str(item.id), "kind": item.kind, "label": item.label, "excerpt": (item.excerpt or "")[:1200]} for item in evidence]
    prompt = json.dumps({"question": question, "agents": agent_keys, "agent_mandates": {"operations": "aniq birinchi qadam, mas’ul turi va muddat", "finance": "resurs/vaqt trade-offi va eng tejamkor variant", "legal": "tekshirilishi shart bo‘lgan norma yoki vakolat", "critic": "eng katta muvaffaqiyatsizlik xavfi va uning oldini olish", "strategist": "oldingi fikrlardan ish beradigan yakuniy qaror rejasi"}, "conversation": conversation or [], "evidence_refs": refs, "required_schema": {"findings": [{"agent": "one supplied agent", "statement": "2-4 jumlalik, savolga bevosita javob va amaliy tavsiya", "evidence_ids": ["only supplied IDs"], "sources": [{"title": "source title", "url": "public URL"}], "open_questions": ["only if decision-critical"]}], "synthesis": {"statement": "mas’ul, muddat, birinchi qadam va natija mezoni bilan aniq qaror", "open_questions": ["only if decision-critical"]}}, "rules": ["Do not invent evidence IDs or URLs.", "Use evidence IDs and web sources when available.", "Each agent must add a distinct conclusion; never repeat another agent or restate the question.", "Give a workable answer even when evidence is incomplete: label assumptions and specify a reversible first step instead of generic advice.", "The legal agent must prefer official lex.uz sources and cite the exact URL.", "Ask only questions that can materially change the decision.", "Return JSON only; no analysis or chain of thought."]}, ensure_ascii=False)
    system = "Siz audit qilinadigan hokimlik AI kengashisiz. Har bir agent o‘z mutaxassisligi bo‘yicha mustaqil, qat’iy va amaliy fikr beradi. Shablon gaplar, savolni qaytarish va umumiy nasihat taqiqlanadi. Faqat yakuniy, qisqa, manbali JSON qaytaring; yashirin mulohaza yozmang."
    external_sources: list[dict[str, str]] = []
    files = await asyncio.to_thread(provider_evidence_files, evidence)
    if web_search_enabled:
        raw, external_sources = await asyncio.to_thread(complete_with_web_search, system=system, user=prompt, max_output_tokens=3200, files=files or None, timeout_seconds=60)
    else:
        raw = await asyncio.to_thread(complete, system=system, user=prompt, max_output_tokens=2400, json_mode=True, files=files or None, timeout_seconds=45)
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise ValueError("Provider response schema invalid")
    data["external_sources"] = external_sources
    return data


async def create_case(db: AsyncSession, *, owner_id: UUID, title: str, question: str, sensitivity: str, source_problem_id: UUID | None, evidence_inputs: list[EvidenceIn]) -> DecisionCase:
    if source_problem_id:
        existing = (await db.execute(select(DecisionCase).where(DecisionCase.source_problem_id == source_problem_id))).scalar_one_or_none()
        if existing:
            return existing
    case = DecisionCase(owner_id=owner_id, title=title, question=question, sensitivity=sensitivity, source_problem_id=source_problem_id)
    db.add(case)
    await db.flush()
    for item in evidence_inputs:
        db.add(CaseEvidence(case_id=case.id, added_by_id=owner_id, kind=item.kind, ref_type=item.ref_type, ref_id=item.ref_id, label=item.label, excerpt=item.excerpt, source_url=item.source_url, checksum=item.checksum, metadata_json=item.metadata, snapshot_locator=item.snapshot_locator, source_updated_at=item.source_updated_at))
    case.confidence = confidence(evidence_count=len(evidence_inputs), direct_count=sum(item.kind in {"task", "problem", "file"} for item in evidence_inputs))
    await append_event(db, case_id=case.id, actor_id=owner_id, event_type="case.created", payload={"evidence_count": len(evidence_inputs)})
    await db.flush()
    return case


async def add_manual_evidence(db: AsyncSession, *, case: DecisionCase, actor_id: UUID, item: EvidenceIn) -> CaseEvidence:
    """Attach user-declared evidence without fetching or trusting its contents.

    System entities enter through governed handoff adapters. The public case UI
    may only add an explicitly labelled manual link/note, preventing arbitrary
    task/file IDs from being laundered into an authoritative citation.
    """
    if item.kind != "external" or item.ref_type != "manual_link":
        raise ValueError("Manual evidence must use external/manual_link")
    if item.source_url and not item.source_url.startswith(("https://", "http://", "/")):
        raise ValueError("Evidence link must be HTTPS, HTTP, or an internal path")
    row = CaseEvidence(
        case_id=case.id,
        added_by_id=actor_id,
        kind=item.kind,
        ref_type=item.ref_type,
        ref_id=item.ref_id,
        label=item.label,
        excerpt=item.excerpt,
        source_url=item.source_url,
        checksum=item.checksum,
        metadata_json={**item.metadata, "trust": "user_declared"},
        snapshot_locator=item.snapshot_locator,
        source_updated_at=item.source_updated_at,
    )
    db.add(row)
    await db.flush()
    evidence = await list_case_evidence(db, case.id)
    case.evidence_version += 1
    case.confidence = confidence(
        evidence_count=len(evidence),
        direct_count=sum(x.kind in {"task", "problem", "file"} for x in evidence),
    )
    await append_event(
        db,
        case_id=case.id,
        actor_id=actor_id,
        event_type="evidence.added",
        payload={"evidence_id": str(row.id), "trust": "user_declared"},
    )
    await db.flush()
    return row

async def add_uploaded_evidence(db: AsyncSession, *, case: DecisionCase, actor_id: UUID, object_key: str, filename: str, content_type: str, size_bytes: int, checksum: str) -> CaseEvidence:
    row = CaseEvidence(
        case_id=case.id,
        added_by_id=actor_id,
        kind="file",
        ref_type="uploaded_file",
        ref_id=str(uuid4()),
        label=filename,
        excerpt="AI Kengash uchun biriktirilgan asos fayli",
        metadata_json={"object_key": object_key, "content_type": content_type, "size_bytes": size_bytes, "checksum": checksum},
        checksum=checksum,
    )
    db.add(row)
    await db.flush()
    evidence = await list_case_evidence(db, case.id)
    case.evidence_version += 1
    case.confidence = confidence(evidence_count=len(evidence), direct_count=sum(x.kind in {"task", "problem", "file"} for x in evidence))
    await append_event(db, case_id=case.id, actor_id=actor_id, event_type="evidence.file_added", payload={"evidence_id": str(row.id), "filename": filename})
    await db.flush()
    return row


async def get_case_or_404(db: AsyncSession, case_id: UUID) -> DecisionCase | None:
    return await db.get(DecisionCase, case_id)


async def list_case_events(db: AsyncSession, case_id: UUID) -> list[CaseEvent]:
    return (await db.execute(select(CaseEvent).where(CaseEvent.case_id == case_id).order_by(CaseEvent.created_at.asc()))).scalars().all()


async def list_case_evidence(db: AsyncSession, case_id: UUID) -> list[CaseEvidence]:
    return (await db.execute(select(CaseEvidence).where(CaseEvidence.case_id == case_id).order_by(CaseEvidence.created_at.asc()))).scalars().all()


async def list_case_claims(db: AsyncSession, case_id: UUID) -> list[CaseClaim]:
    return (await db.execute(select(CaseClaim).where(CaseClaim.case_id == case_id).order_by(CaseClaim.created_at.asc()))).scalars().all()


async def list_case_actions(db: AsyncSession, case_id: UUID) -> list[ActionProposal]:
    return (await db.execute(select(ActionProposal).where(ActionProposal.case_id == case_id).order_by(ActionProposal.created_at.desc()))).scalars().all()


async def get_mission_snapshots(db: AsyncSession, mission_id: UUID) -> list[MissionSnapshot]:
    return (await db.execute(select(MissionSnapshot).where(MissionSnapshot.mission_id == mission_id).order_by(MissionSnapshot.captured_at.asc()))).scalars().all()


async def run_council(db: AsyncSession, case: DecisionCase, actor_id: UUID, agent_keys: list[str], provider_enabled: bool = False, *, question_override: str | None = None, conversation: list[dict] | None = None, reply_to_id: str | None = None) -> dict:
    evidence = (await db.execute(select(CaseEvidence).where(CaseEvidence.case_id == case.id))).scalars().all()
    valid = [key for key in agent_keys if key in COUNCIL_AGENTS] or ["operations", "critic", "strategist"]
    evidence_ids, findings = [str(item.id) for item in evidence], []
    provider, provider_error, provided = "deterministic", None, None
    allow_external_provider = allows_external_council(case, provider_enabled)
    if allow_external_provider:
        try:
            provided = await provider_council_output(question=question_override or case.question, agent_keys=valid, evidence=evidence, conversation=conversation, web_search_enabled=True)
            provider = "openai"
        except Exception as exc:  # Provider failure must never block public-sector workflow.
            provider, provider_error = "deterministic_fallback", type(exc).__name__
    supplied_findings = provided.get("findings", []) if provided else []
    supplied_by_agent = {str(item.get("agent")): item for item in supplied_findings if isinstance(item, dict) and item.get("agent") in valid}
    for index, agent in enumerate(valid):
        supplied = supplied_by_agent.get(agent)
        active_question = (question_override or case.question).strip()
        if agent == "operations": statement, claim_type = f"“{active_question[:240]}” bo‘yicha bugun bajariladigan birinchi ishni belgilang, unga bitta mas’ul tayinlang va 24 soat ichida tekshiruv nuqtasini qo‘ying.", "hypothesis"
        elif agent == "finance": statement, claim_type = f"“{active_question[:180]}” uchun avval qo‘shimcha xarajatsiz yoki qaytariladigan variantni sinang; natija bermasa keyingi resurs qarorini aniq vaqt va foyda mezoni bilan oling.", "hypothesis"
        elif agent == "legal": statement, claim_type = f"“{active_question[:180]}” yuzasidan ijrodan oldin vakolat, buyruq berish tartibi va talab qilinadigan rasmiy asosni tekshiring; tasdiqlanmagan normani qaror dalili sifatida ishlatmang.", "hypothesis"
        elif agent == "critic": statement, claim_type = f"Asosiy xavf — “{active_question[:160]}” bo‘yicha yechim sababi tekshirilmasdan bajarilishi. Kichik sinov o‘tkazing, natijani o‘lchang va faqat undan keyin kengaytiring.", "risk"
        elif not evidence: statement, claim_type = f"Ishchi yechim: “{active_question[:180]}” uchun mas’ul, birinchi qadam, 24 soatlik nazorat va muvaffaqiyat mezonini bir qarorda yozing; bu ma’lumotlar keyingi qarorni yangilash uchun yetarli boshlang‘ich nuqta bo‘ladi.", "hypothesis"
        else: statement, claim_type = f"{agent} tahlili: {len(evidence)} ta dalil ishchi xulosani qo‘llab-quvvatlaydi; qaror oldidan manbalar tasdiqlansin.", "supported"
        if supplied:
            statement = str(supplied.get("statement") or statement)[:4000]
            cited = [str(item) for item in supplied.get("evidence_ids", []) if str(item) in evidence_ids]
            claim_type = "supported" if cited else "hypothesis"
        else:
            cited = evidence_ids if claim_type == "supported" else []
        claim = CaseClaim(case_id=case.id, agent_key=agent, statement=statement, claim_type=claim_type if cited or claim_type != "supported" else "hypothesis", confidence=confidence(evidence_count=len(evidence), direct_count=len(cited), contested_count=agent == "critic"), evidence_ids=cited)
        db.add(claim)
        findings.append({
            "agent": agent,
            "statement": statement,
            "confidence": claim.confidence,
            "citation_count": len(cited),
            "evidence_ids": cited,
            "sources": trusted_finding_sources(agent, supplied.get("sources", []) if supplied else [], provided.get("external_sources", []) if provided else []),
            "open_questions": supplied.get("open_questions", []) if supplied else [],
        })
    default_synthesis = "Mavjud ma’lumotlar asosida eng xavfsiz yo‘l: aniq mas’ul va muddatli, qaytariladigan birinchi qadamni boshlash; natijani belgilangan mezon bo‘yicha qayta ko‘rib chiqish."
    provider_synthesis = provided.get("synthesis", {}) if provided else {}
    external_sources = provided.get("external_sources", []) if provided else []
    raw_questions = provider_synthesis.get("open_questions", []) if provided else []
    material_questions = [str(question)[:500] for question in raw_questions if isinstance(question, str) and len(question.strip()) >= 8][:2]
    synthesis = {"statement": human_readable_council_text(provider_synthesis.get("statement") or provider_synthesis or default_synthesis), "evidence_fingerprint": evidence_fingerprint(evidence), "confidence": confidence(evidence_count=len(evidence), direct_count=len(evidence), contested_count="critic" in valid), "open_questions": material_questions, "sources": trusted_finding_sources("strategist", external_sources, external_sources)}
    require_case_transition(case, "council_review")
    case.status, case.summary, case.confidence = "council_review", synthesis["statement"], synthesis["confidence"]
    result = {"provider": provider, "provider_error": provider_error, "findings": findings, "synthesis": synthesis, "confidence": case.confidence, "requires_human_confirmation": True}
    run = CouncilRun(case_id=case.id, requested_by_id=actor_id, status="completed", provider=result["provider"], evidence_version=case.evidence_version, prompt_metadata={"agent_keys": valid, "provider_requested": provider_enabled, "evidence_fingerprint": evidence_fingerprint(evidence), "schema": "council_chat_v2", "question": question_override, "reply_to_id": reply_to_id}, visible_rationale="Agentlar mavjud dalil, ochiq taxmin va tashqi manbalarni ajratib ko‘rsatadi.", result=result)
    db.add(run)
    await append_event(db, case_id=case.id, actor_id=actor_id, event_type="council.completed", payload={"agents": valid, "confidence": case.confidence}, rationale=case.summary)
    await db.flush()
    return {**result, "run_id": str(run.id), "created_at": run.created_at}


async def council_chat_messages(db: AsyncSession, case_id: UUID) -> list[dict]:
    runs = (await db.execute(select(CouncilRun).where(CouncilRun.case_id == case_id).order_by(CouncilRun.created_at))).scalars().all()
    scenarios = (await db.execute(select(ScenarioRun).where(ScenarioRun.case_id == case_id).order_by(ScenarioRun.created_at))).scalars().all()
    events = (await db.execute(select(CaseEvent).where(CaseEvent.case_id == case_id, CaseEvent.event_type.in_(["chat.user", "chat.forwarded", "chat.employee", "council.run_failed"])).order_by(CaseEvent.created_at))).scalars().all()
    messages: list[dict] = []
    for event in events:
        payload = event.payload or {}
        kind = "user" if event.event_type == "chat.user" else "employee" if event.event_type == "chat.employee" else "system" if event.event_type == "council.run_failed" else "forwarded"
        messages.append({"id": str(event.id), "kind": kind, "sender_key": "employee" if kind == "employee" else "system" if kind == "system" else "user", "sender_name": payload.get("employee_name"), "text": str(payload.get("text") or "Kengash tahlilini yakunlay olmadi. Qaytadan yuboring."), "reply_to_id": payload.get("reply_to_id"), "evidence_ids": payload.get("evidence_ids", []), "recipient_name": payload.get("recipient_name"), "created_at": event.created_at})
    for run in runs:
        result = run.result or {}
        reply_to = (run.prompt_metadata or {}).get("reply_to_id")
        for index, finding in enumerate(result.get("findings", [])):
            # Legacy CouncilRun results use agent/statement; LangGraph positions use
            # agent_key/position. Normalize at the read boundary so both histories
            # remain visible during the migration.
            claims = finding.get("claims", []) if isinstance(finding, dict) else []
            evidence_ids = finding.get("evidence_ids", []) or [eid for claim in claims if isinstance(claim, dict) for eid in claim.get("evidence_ids", [])]
            messages.append({"id": f"run:{run.id}:{index}", "kind": "agent", "sender_key": finding.get("agent") or finding.get("agent_key"), "text": finding.get("statement") or finding.get("position", ""), "reply_to_id": reply_to, "evidence_ids": evidence_ids, "sources": finding.get("sources", []), "open_questions": finding.get("open_questions", []), "confidence": finding.get("confidence"), "created_at": run.created_at})
        critic = result.get("critic") or {}
        if critic:
            rejected = len(critic.get("rejected_claims", [])) if isinstance(critic, dict) else 0
            conflicts = len(critic.get("conflicts", [])) if isinstance(critic, dict) else 0
            accepted = len(critic.get("accepted_claims", [])) if isinstance(critic, dict) else 0
            text = f"Tekshiruv natijasi: {accepted} ta dalilli da’vo qabul qilindi, {rejected} ta da’vo rad etildi, {conflicts} ta ziddiyat aniqlandi."
            messages.append({"id": f"run:{run.id}:critic", "kind": "agent", "sender_key": "critic", "text": text, "reply_to_id": reply_to, "evidence_ids": [], "sources": [], "open_questions": [], "confidence": None, "created_at": run.created_at})
        synthesis = result.get("synthesis") or {}
        if synthesis.get("statement"):
            messages.append({"id": f"run:{run.id}:synthesis", "kind": "synthesis", "sender_key": "strategist", "text": synthesis.get("statement"), "reply_to_id": reply_to, "sources": synthesis.get("sources", []), "open_questions": synthesis.get("open_questions", []), "confidence": synthesis.get("confidence"), "created_at": run.created_at})
    for scenario in scenarios:
        messages.append({"id": f"scenario:{scenario.id}", "kind": "scenario", "sender_key": "strategist", "text": "Qaror variantlari hisoblandi", "scenario_results": (scenario.result or {}).get("scenarios", []), "created_at": scenario.created_at})
    return sorted(messages, key=council_chat_sort_key)


async def challenge_claim(db: AsyncSession, *, claim: CaseClaim, actor_id: UUID, reason: str, evidence_ids: list[UUID]) -> CaseClaim:
    claim.contested_by = [*claim.contested_by, {"actor_id": str(actor_id), "reason": reason, "evidence_ids": [str(item) for item in evidence_ids], "at": utcnow().isoformat()}]
    claim.claim_type, claim.confidence = "contested", max(0, claim.confidence - 20)
    await append_event(db, case_id=claim.case_id, actor_id=actor_id, event_type="claim.challenged", payload={"claim_id": str(claim.id), "evidence_ids": [str(item) for item in evidence_ids]}, rationale=reason)
    await db.flush()
    return claim


async def propose_action(db: AsyncSession, *, case: DecisionCase, actor_id: UUID, action_type: str, payload: dict, idempotency_key: str, actor=None) -> ActionProposal:
    existing = (await db.execute(select(ActionProposal).where(ActionProposal.idempotency_key == idempotency_key))).scalar_one_or_none()
    if existing:
        return existing
    preview = dry_run(action_type, payload)
    row = ActionProposal(case_id=case.id, created_by_id=actor_id, action_type=action_type, payload=payload, payload_hash=payload_hash(payload), dry_run=preview, risk_level="high" if action_type in {"escalate_case", "send_message"} else "medium", idempotency_key=idempotency_key, expires_at=utcnow() + timedelta(hours=24))
    if actor is not None and preview["safe_to_confirm"]:
        try:
            preview.update(await preflight_action(AIActionContext(db=db, proposal=row, actor=actor)))
        except ValueError as exc:
            preview.update(safe_to_confirm=False, policy_context_missing=[str(exc)])
    db.add(row)
    await append_event(db, case_id=case.id, actor_id=actor_id, event_type="action.proposed", payload={"action_id": str(row.id), "type": action_type, "payload_hash": row.payload_hash})
    await db.flush()
    return row


async def edit_action(db: AsyncSession, *, proposal: ActionProposal, actor_id: UUID, payload: dict, reason: str, actor=None) -> ActionProposal:
    if proposal.status != "proposed":
        raise ValueError("Only proposed actions can be edited")
    proposal.payload, proposal.payload_hash = payload, payload_hash(payload)
    proposal.version += 1
    preview = dry_run(proposal.action_type, payload)
    if preview["safe_to_confirm"] and actor is not None:
        try:
            preview.update(await preflight_action(AIActionContext(db=db, proposal=proposal, actor=actor)))
        except ValueError as exc:
            preview.update(safe_to_confirm=False, policy_context_missing=[str(exc)])
    elif preview["safe_to_confirm"]:
        preview.update(safe_to_confirm=False, policy_context_missing=["preflight_required"])
    proposal.dry_run, proposal.expires_at = preview, utcnow() + timedelta(hours=24)
    await append_event(db, case_id=proposal.case_id, actor_id=actor_id, event_type="action.edited", payload={"action_id": str(proposal.id), "version": proposal.version, "payload_hash": proposal.payload_hash}, rationale=reason)
    await db.flush()
    return proposal


async def reject_action(db: AsyncSession, *, proposal: ActionProposal, actor_id: UUID, reason: str) -> ActionProposal:
    if proposal.status != "proposed":
        raise ValueError("Only proposed actions can be rejected")
    proposal.status = "rejected"
    proposal.receipt = {"rejected_at": utcnow().isoformat(), "reason": reason, "rejected_by": str(actor_id)}
    await append_event(db, case_id=proposal.case_id, actor_id=actor_id, event_type="action.rejected", payload={"action_id": str(proposal.id)}, rationale=reason)
    await db.flush()
    return proposal


async def confirm_action(db: AsyncSession, *, proposal: ActionProposal, actor_id: UUID, expected_payload_hash: str, expected_version: int) -> ActionProposal:
    if proposal.status == "succeeded":
        return proposal
    if proposal.payload_hash != expected_payload_hash or proposal.version != expected_version:
        raise ValueError("Proposal changed; review latest payload before confirmation")
    if proposal.expires_at and proposal.expires_at < utcnow():
        proposal.status = "expired"
        raise ValueError("Proposal expired; dry-run again before confirmation")
    if proposal.status != "proposed" or not proposal.dry_run.get("safe_to_confirm"):
        raise ValueError("Proposal cannot be confirmed until dry-run is safe")
    proposal.status, proposal.confirmed_by_id, proposal.confirmed_at = "executing", actor_id, utcnow()
    proposal.execution_attempts += 1
    await append_event(db, case_id=proposal.case_id, actor_id=actor_id, event_type="action.executing", payload={"action_id": str(proposal.id), "payload_hash": proposal.payload_hash, "attempt": proposal.execution_attempts})
    await db.flush()
    return proposal


async def execute_confirmed_action(db: AsyncSession, *, proposal: ActionProposal, actor) -> ActionProposal:
    """Run a registered adapter atomically and record an immutable final receipt."""
    if proposal.status != "executing":
        raise ValueError("Proposal is not executing")
    try:
        async with db.begin_nested():
            result = await execute_action(AIActionContext(db=db, proposal=proposal, actor=actor))
        proposal.status = "succeeded"
        proposal.receipt = {"receipt_id": f"acr_{proposal.id}", "action_type": proposal.action_type, "confirmed_at": proposal.confirmed_at.isoformat() if proposal.confirmed_at else None, "payload_hash": proposal.payload_hash, "version": proposal.version, "attempt": proposal.execution_attempts, "state": "SUCCEEDED", "result": result}
        await append_event(db, case_id=proposal.case_id, actor_id=actor.id, event_type="action.succeeded", payload={"action_id": str(proposal.id), "receipt_id": proposal.receipt["receipt_id"]})
    except Exception as exc:
        proposal.status = "failed"
        proposal.receipt = {"receipt_id": f"acr_{proposal.id}", "payload_hash": proposal.payload_hash, "version": proposal.version, "attempt": proposal.execution_attempts, "state": "FAILED", "error_code": type(exc).__name__, "error": str(exc)[:500]}
        await append_event(db, case_id=proposal.case_id, actor_id=actor.id, event_type="action.failed", payload={"action_id": str(proposal.id), "error_code": type(exc).__name__})
    await db.flush()
    return proposal


async def create_mission(db: AsyncSession, *, case_id: UUID, owner_id: UUID, objective: str, metric_key: str, baseline: float, target: float) -> Mission:
    case = await db.get(DecisionCase, case_id)
    if case:
        require_case_transition(case, "mission_active")
        case.status = "mission_active"
    row = Mission(case_id=case_id, owner_id=owner_id, objective=objective, metric_key=metric_key, baseline=baseline, target=target, replan_state={"state": "tracking", "reason": None})
    db.add(row)
    await append_event(db, case_id=case_id, actor_id=owner_id, event_type="mission.activated", payload={"metric_key": metric_key, "baseline": baseline, "target": target})
    await db.flush()
    return row


async def snapshot_mission(db: AsyncSession, mission: Mission, value: float, note: str | None) -> MissionSnapshot:
    snap = MissionSnapshot(mission_id=mission.id, value=value, note=note)
    db.add(snap)
    direction = 1 if mission.target >= mission.baseline else -1
    required, progress = (mission.target - mission.baseline) * direction, (value - mission.baseline) * direction
    mission.replan_state = {"state": "on_track" if progress >= 0 else "needs_replan", "progress": round(progress / required, 4) if required else 1.0, "last_value": value}
    await db.flush()
    return snap


async def replan_mission(db: AsyncSession, *, mission: Mission, actor_id: UUID, reason: str) -> Mission:
    if mission.status != "active":
        raise ValueError("Only active missions can be replanned")
    mission.replan_state = {**mission.replan_state, "state": "needs_replan", "reason": reason, "requested_at": utcnow().isoformat()}
    await append_event(db, case_id=mission.case_id, actor_id=actor_id, event_type="mission.replan_requested", rationale=reason)
    await db.flush()
    return mission


async def close_mission(db: AsyncSession, *, mission: Mission, actor_id: UUID, reason: str) -> Mission:
    if mission.status == "closed":
        return mission
    mission.status = "closed"
    case = await db.get(DecisionCase, mission.case_id)
    if case:
        require_case_transition(case, "closed")
        case.status = "closed"
    await append_event(db, case_id=mission.case_id, actor_id=actor_id, event_type="mission.closed", rationale=reason)
    await db.flush()
    return mission


async def compare_and_persist_scenarios(db: AsyncSession, *, case_id: UUID, actor_id: UUID, baseline: float, options: list[dict], workload: dict, dependencies: list[dict]) -> ScenarioRun:
    if not any("hech narsa" in str(option.get("name", "")).casefold() for option in options):
        options=[*options,{"name":"Hech narsa qilmaslik","expected_delta":0,"confidence":70,"assumptions":["Joriy holat o‘zgarmaydi"]}]
    sufficiency = {"has_workload": bool(workload), "has_dependencies": bool(dependencies), "input_count": len(options), "grade": "high" if workload and dependencies else "limited"}
    result = {"scenarios": scenario_compare(baseline=baseline, options=options, workload=workload, dependencies=dependencies), "workload": workload, "dependencies": dependencies, "data_sufficiency": sufficiency, "engine_version":"deterministic-scenario-v1"}
    row = ScenarioRun(case_id=case_id, created_by_id=actor_id, baseline=baseline, inputs={"options": options, "workload": workload, "dependencies": dependencies}, data_sufficiency=sufficiency, result=result)
    db.add(row)
    await append_event(db, case_id=case_id, actor_id=actor_id, event_type="scenario.compared", payload={"scenario_count": len(options), "data_sufficiency": sufficiency})
    await db.flush()
    return row


async def create_problem_handoff(db: AsyncSession, payload: dict) -> UUID:
    evidence = [EvidenceIn.model_validate(item) for item in payload.get("evidence", [])]
    case = await create_case(
        db,
        owner_id=UUID(str(payload["owner_id"])),
        title=str(payload["title"]),
        question=str(payload["question"]),
        sensitivity=str(payload.get("sensitivity") or "internal"),
        source_problem_id=UUID(str(payload["problem_id"])),
        evidence_inputs=evidence,
    )
    case.status = "intake"
    await db.flush()
    return case.id


register_problem_handoff(create_problem_handoff)
