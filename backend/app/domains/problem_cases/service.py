"""Deterministic Problem Case state machine.

LLM adapters may propose questions/summaries, but every transition in this file
is rule-checked so an AI response cannot publish, route or resolve a case.
"""
from __future__ import annotations
import hashlib
import json
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.shared.notifications import NotificationEvent, publisher as notifier
from app.shared.openai_client import complete
from app.shared.ai_command import handoff_problem
from .models import (Confidentiality, ParticipantRole, ProblemAnswer, ProblemCase, ProblemEvent, ProblemFile, ProblemInformationRequest, ProblemMessage, ProblemParticipant, ProblemRoute, ProblemSeverity, ProblemSource, ProblemStatus, ProblemSummaryVersion, ProblemWhyStep, RequestStatus, RouteStatus, RouteType, WhyStatus)

class ProblemError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 422): self.code, self.message, self.status_code = code, message, status_code
def utcnow(): return datetime.now(timezone.utc)
def normalize_deadline(value: datetime) -> datetime:
    """Interpret timezone-less UI input as Asia/Tashkent, store UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("Asia/Tashkent"))
    return value.astimezone(timezone.utc)
def sla_due(severity: ProblemSeverity) -> datetime:
    return utcnow() + timedelta(hours={ProblemSeverity.CRITICAL:1, ProblemSeverity.HIGH:4, ProblemSeverity.MEDIUM:24, ProblemSeverity.LOW:72}[severity])
def summary_hash(case: ProblemCase, summary: str | None = None) -> str:
    value = summary or case.root_cause_summary or case.initial_description
    return hashlib.sha256(f"{case.id}:{case.version}:{value}".encode()).hexdigest()
def why_question(level: int, title: str) -> tuple[str, str]:
    goals = {1:"observed_event",2:"direct_cause",3:"system_condition",4:"control_gap",5:"corrective_action"}
    prompts = {1:f"{title} holati aniq qachon, qayerda va qanday yuz berdi?",2:"Bu holatga bevosita qaysi jarayon yoki shart olib keldi?",3:"Nega ushbu jarayon yoki shart yuzaga kelishiga imkon bo‘ldi?",4:"Qaysi nazorat, vakolat yoki resurs bo‘shlig‘i buni oldini olmadi?",5:"Takrorlanmasligi uchun tekshiriladigan qaysi o‘zgarish zarur?"}
    return prompts[level], goals[level]
def _analysis_prompt(case, prior_answers: list[str]) -> tuple[str,str,str]:
    prompt={"title":case.title,"description":case.initial_description[:6000],"impact":case.impact_description,"severity":case.severity.value,"answers":prior_answers}
    system=("You are a neutral public-service root-cause analyst. Return ONLY strict JSON with keys "
            "enough(boolean), next_question(string), question_goal(string), root_cause_summary(string), "
            "root_cause_kind(string), confidence(integer 0..100), missing_information(array strings). "
            "Never assign personal blame, never reveal chain-of-thought; summarize only supported facts.")
    user=json.dumps(prompt,ensure_ascii=False)
    return system,user,hashlib.sha256((system+user).encode()).hexdigest()
def _fallback_assessment(case, level: int, answer: str) -> dict:
    question,goal=why_question(min(level+1,5),case.title)
    return {"enough":False,"next_question":question,"question_goal":goal,"root_cause_summary":answer,"root_cause_kind":"unclassified","confidence":40,"missing_information":["Qo‘shimcha tasdiqlovchi dalil kerak"]}
def _valid_assessment(payload: object) -> bool:
    return isinstance(payload,dict) and isinstance(payload.get("enough"),bool) and isinstance(payload.get("next_question"),str) and isinstance(payload.get("question_goal"),str) and isinstance(payload.get("root_cause_summary"),str) and isinstance(payload.get("root_cause_kind"),str) and isinstance(payload.get("confidence"),int) and 0<=payload["confidence"]<=100 and isinstance(payload.get("missing_information"),list)
async def assess_why(case, level: int, answers: list[str]) -> tuple[dict,str,str]:
    """Provider is advisory and optional; bad JSON can never alter lifecycle semantics."""
    system,user,prompt_hash=_analysis_prompt(case,answers)
    try:
        raw=await asyncio.to_thread(complete,system=system,user=user,max_output_tokens=700,json_mode=True,timeout_seconds=15)
        payload=json.loads(raw)
        if not _valid_assessment(payload): raise ValueError("invalid analysis JSON")
        provider="openai"
    except Exception:  # provider/key/network/JSON failure all use same auditable fallback
        payload=_fallback_assessment(case,level,answers[-1]); provider="deterministic-fallback"
    final_data = any(
        marker in answer.casefold()
        for answer in answers
        for marker in ("bori shu", "boshqa ma’lumot yo‘q", "boshqa ma'lumot yo'q", "mavjud ma’lumot shu")
    )
    if final_data:
        payload["enough"] = True
        payload["missing_information"] = []
        if not payload.get("root_cause_summary", "").strip():
            payload["root_cause_summary"] = " ".join(answers)[-10000:]
    elif level < 3:
        payload["enough"]=False
    if level >= 5: payload["enough"]=True
    return payload,provider,prompt_hash

async def event(db, case_id, actor_id, event_type, **payload):
    db.add(ProblemEvent(problem_id=case_id, actor_id=actor_id, event_type=event_type, payload=payload))
async def notify_exact(db, *, recipient_id, sender_id, notif_type, event_type, title, body, case):
    """The only notification seam for this domain: one verified user id, never a department/broadcast fallback."""
    if not recipient_id or recipient_id == sender_id: return
    await notifier.publish(db, NotificationEvent(user_id=recipient_id, notif_type=notif_type, event_type=event_type, title=title, body=body, data={"problem_id":str(case.id),"problem_version":case.version,"url":f"/problems/{case.id}"}, sender_id=sender_id))
async def touch(db, case: ProblemCase, status: ProblemStatus | None = None):
    if status: case.status = status
    case.version += 1; case.last_activity_at = utcnow(); await db.flush()
async def get_case(db, case_id: uuid.UUID) -> ProblemCase:
    case=(await db.execute(select(ProblemCase).where(ProblemCase.id==case_id))).scalar_one_or_none()
    if not case: raise ProblemError("problem_not_found","Muammoli vaziyat topilmadi",404)
    return case
async def get_case_for_update(db, case_id: uuid.UUID) -> ProblemCase:
    case=(await db.execute(select(ProblemCase).where(ProblemCase.id==case_id).with_for_update())).scalar_one_or_none()
    if not case: raise ProblemError("problem_not_found","Muammoli vaziyat topilmadi",404)
    return case
def assert_version(case, expected):
    if case.version != expected: raise ProblemError("version_conflict","Muammo yangilandi, ma’lumotni qayta yuklang",409)
def assert_reporter(case, actor):
    if case.reporter_id != actor.id: raise ProblemError("reporter_only","Bu amal faqat murojaatchi uchun",403)
def assert_current_leader(case, actor):
    if case.current_leader_id != actor.id: raise ProblemError("current_leader_only","Bu amal faqat joriy rahbar uchun",403)
def can_manage_case(case, actor) -> bool:
    role = getattr(getattr(actor, "role", None), "value", getattr(actor, "role", ""))
    return role == "super_admin" or actor.id in {case.reporter_id, case.current_leader_id, case.selected_leader_id}
def assert_can_manage_case(case, actor):
    if not can_manage_case(case, actor):
        raise ProblemError("problem_manage_forbidden", "Bu muammoni faqat murojaatchi, tegishli rahbar yoki administrator o‘zgartira oladi", 403)
async def can_view(db, case, actor):
    """Restricted cases remain private; respondents get only question scope.
    Previous/current leaders and explicit participants retain full/watch access.
    """
    if str(actor.role) in {"Role.SUPER_ADMIN", "super_admin"}: return True
    if actor.id == case.reporter_id: return True
    participant = (await db.execute(select(ProblemParticipant).where(ProblemParticipant.problem_id == case.id, ProblemParticipant.user_id == actor.id, ProblemParticipant.left_at.is_(None)))).scalars().first()
    if participant: return participant.access_level in {"full", "watch", "restricted"}
    return actor.id in {case.current_leader_id, case.selected_leader_id}

async def resolve_default_leader(db: AsyncSession, reporter: User) -> tuple[User|None,str|None]:
    """Exactly one hierarchy hop; callers can present higher eligible choices."""
    if reporter.manager_id:
        u=(await db.execute(select(User).where(User.id==reporter.manager_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
        if u and u.id != reporter.id and not u.assignment_locked: return u,"manager_id"
    if reporter.department_id:
        dept=(await db.execute(select(Department).where(Department.id==reporter.department_id))).scalar_one_or_none()
        if dept and dept.head_id and dept.head_id != reporter.id:
            u=(await db.execute(select(User).where(User.id==dept.head_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
            if u and not u.assignment_locked: return u,"department_head"
        seen={reporter.department_id}; parent=dept.parent_id if dept else None
        while parent and parent not in seen:
            seen.add(parent); ancestor=(await db.execute(select(Department).where(Department.id==parent))).scalar_one_or_none()
            if not ancestor: break
            if ancestor.head_id:
                u=(await db.execute(select(User).where(User.id==ancestor.head_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
                if u and u.id!=reporter.id and not u.assignment_locked:return u,"parent_department_head"
            parent=ancestor.parent_id
    return None,None
async def eligible_leaders(db, reporter: User) -> tuple[User|None,list[User],str|None]:
    default,reason=await resolve_default_leader(db,reporter); result=[]; seen=set(); current=default
    # Follow manager chain only; protects against arbitrary ID routing.
    while current and current.id not in seen:
        seen.add(current.id); result.append(current)
        current=(await db.execute(select(User).where(User.id==current.manager_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none() if current.manager_id else None
    return default,result,reason
async def is_eligible_leader(db, reporter, leader_id): return any(x.id==leader_id for x in (await eligible_leaders(db,reporter))[1])

async def create_case(db, actor: User, data) -> ProblemCase:
    if data.linked_response_id:
        existing=(await db.execute(select(ProblemCase).where(ProblemCase.linked_response_id==data.linked_response_id))).scalar_one_or_none()
        if existing:
            if existing.reporter_id != actor.id: raise ProblemError("linked_response_forbidden","Bu ijro javobi boshqa xodimga tegishli",403)
            return existing
        response=(await db.execute(text("SELECT task_id, author_id FROM task_responses WHERE id=:response_id"),{"response_id":data.linked_response_id})).mappings().one_or_none()
        if not response or response["author_id"] != actor.id or response["task_id"] != data.linked_task_id:
            raise ProblemError("linked_response_forbidden","Faqat o‘zingizning shu topshiriqqa tegishli ijro javobingizdan muammo yarata olasiz",403)
    case=ProblemCase(reporter_id=actor.id, title=data.title, initial_description=data.initial_description, impact_description=data.impact_description, source_type=data.source_type, linked_task_id=data.linked_task_id, linked_response_id=data.linked_response_id, occurred_at=data.occurred_at, territory_id=data.territory_id, department_id=data.department_id or actor.department_id, severity=data.severity, confidentiality=data.confidentiality)
    default, reason=await resolve_default_leader(db,actor); case.selected_leader_id=data.selected_leader_id or (default.id if default else None); case.routing_reason=reason
    if data.selected_leader_id and not await is_eligible_leader(db,actor,data.selected_leader_id): raise ProblemError("ineligible_leader","Tanlangan rahbar ruxsat etilgan zanjirda emas",403)
    db.add(case); await db.flush(); db.add(ProblemParticipant(problem_id=case.id,user_id=actor.id,role=ParticipantRole.REPORTER,access_level="full",added_by=actor.id)); await event(db,case.id,actor.id,"problem.created",source=case.source_type.value)
    # Fast lane is intentionally deterministic: no broadcast and no AI-triggered action.
    if case.severity == ProblemSeverity.CRITICAL and default:
        await route(db,case,actor,default.id,RouteType.CRITICAL_AUTO,"policy","critical early-alert",uuid.uuid4())
        case.status=ProblemStatus.CRITICAL_EARLY_ALERT
        await event(db,case.id,actor.id,"problem.critical.alerted",recipient_id=str(default.id),delivery={"recipient_id":str(default.id),"channel":"in_app","fallback":"none"})
    return case
async def update_case(db, case: ProblemCase, actor: User, data) -> ProblemCase:
    assert_can_manage_case(case, actor); assert_version(case, data.expected_version)
    if case.status in {ProblemStatus.CLOSED, ProblemStatus.CANCELLED}:
        raise ProblemError("problem_locked", "Yopilgan muammoni o‘zgartirib bo‘lmaydi")
    for key, value in data.model_dump(exclude_unset=True, exclude={"expected_version"}).items():
        if value is not None:
            setattr(case, key, value)
    await touch(db, case)
    await event(db, case.id, actor.id, "problem.updated", fields=list(data.model_dump(exclude_unset=True, exclude={"expected_version"}).keys()))
    return case
async def delete_case(db, case: ProblemCase, actor: User) -> None:
    assert_can_manage_case(case, actor)
    if case.status == ProblemStatus.CANCELLED:
        return
    await touch(db, case, ProblemStatus.CANCELLED)
    await event(db, case.id, actor.id, "problem.deleted")
async def start_analysis(db,case,actor,expected):
    assert_reporter(case,actor); assert_version(case,expected)
    if case.status not in {ProblemStatus.DRAFT,ProblemStatus.PAUSED_BY_REPORTER,ProblemStatus.INTAKE,ProblemStatus.CRITICAL_EARLY_ALERT}: raise ProblemError("invalid_state","Tahlil bu holatda boshlanmaydi")
    question,goal=why_question(1,case.title); db.add(ProblemWhyStep(problem_id=case.id,level=1,question_text=question,question_goal=goal,asked_to=actor.id,status=WhyStatus.ASKED)); await touch(db,case,ProblemStatus.INTERVIEWING_REPORTER); await event(db,case.id,actor.id,"problem.analysis.started",consent=True); return case
async def answer_why(db,case,actor,step_id,text,expected):
    assert_reporter(case,actor); assert_version(case,expected)
    step=(await db.execute(select(ProblemWhyStep).where(ProblemWhyStep.id==step_id,ProblemWhyStep.problem_id==case.id))).scalar_one_or_none()
    if not step or step.asked_to!=actor.id or step.status!=WhyStatus.ASKED: raise ProblemError("why_not_answerable","Bu savolga javob berib bo‘lmaydi")
    step.answer_summary=text; step.status=WhyStatus.ANSWERED; step.answered_at=utcnow(); next_level=step.level+1
    prior=(await db.execute(select(ProblemWhyStep).where(ProblemWhyStep.problem_id==case.id,ProblemWhyStep.is_canonical.is_(True),ProblemWhyStep.status==WhyStatus.ANSWERED).order_by(ProblemWhyStep.level))).scalars().all()
    assessment, provider, prompt_hash=await assess_why(case,step.level,[x.answer_summary or "" for x in prior])
    should_stop=bool(assessment["enough"]) and step.level>=3
    if next_level<=5 and not should_stop:
        question=assessment["next_question"].strip()[:4000] or why_question(next_level,case.title)[0]; goal=assessment["question_goal"].strip()[:255] or why_question(next_level,case.title)[1]; db.add(ProblemWhyStep(problem_id=case.id,level=next_level,question_text=question,question_goal=goal,asked_to=actor.id,status=WhyStatus.ASKED,based_on_evidence_ids=[str(step.id)],model_version=provider,prompt_hash=prompt_hash)); status=ProblemStatus.INTERVIEWING_REPORTER
    else:
        summary=assessment["root_cause_summary"].strip()[:10000] or text; case.root_cause_summary=summary; case.root_cause_status="hypothesis"; case.root_cause_kind=assessment["root_cause_kind"].strip()[:64] or "unclassified"; case.confidence=assessment["confidence"]; status=ProblemStatus.ROOT_CAUSE_READY
        db.add(ProblemSummaryVersion(problem_id=case.id,summary_text=summary,supported_claim_ids=[str(x.id) for x in prior],pending_items=assessment["missing_information"],created_by_type="ai",summary_hash=summary_hash(case,summary),model_version=provider,prompt_hash=prompt_hash))
    await touch(db,case,status); await event(db,case.id,actor.id,"problem.why.answered",level=step.level); return case
async def create_information_request(db,case,actor,data):
    assert_reporter(case,actor); assert_version(case,data.expected_version)
    recipient=(await db.execute(select(User).where(User.id==data.recipient_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
    if not recipient: raise ProblemError("recipient_not_found","Aniq faol mas’ul topilmadi",404)
    due_at = normalize_deadline(data.due_at) if data.due_at else sla_due(case.severity)
    req=ProblemInformationRequest(problem_id=case.id,why_step_id=data.why_step_id,recipient_id=recipient.id,selection_basis=data.selection_basis,question_text=data.question_text,due_at=due_at,delivery_channels=["in_app"],status=RequestStatus.DELIVERED)
    db.add(req); db.add(ProblemParticipant(problem_id=case.id,user_id=recipient.id,role=ParticipantRole.RESPONDENT,access_level="question_only",added_by=actor.id)); await touch(db,case,ProblemStatus.COLLECTING_RESPONSES); await event(db,case.id,actor.id,"problem.request.received",recipient_id=str(recipient.id),delivery={"recipient_id":str(recipient.id),"channel":"in_app+telegram","fallback":"none"}); await notify_exact(db,recipient_id=recipient.id,sender_id=actor.id,notif_type="problem_information_requested",event_type="problem.information_requested",title="Sizdan ma’lumot kutilmoqda",body="Savol maxfiyligi sababli matn faqat tizim ichida ko‘rsatiladi.",case=case); return req
async def answer_request(db, request_id, actor, text, suggested, expected, decline=None):
    req=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.id==request_id))).scalar_one_or_none()
    if not req: raise ProblemError("request_not_found","So‘rov topilmadi",404)
    case=await get_case(db,req.problem_id); assert_version(case,expected)
    if req.recipient_id != actor.id: raise ProblemError("request_recipient_only","Bu savol sizga yo‘naltirilmagan",403)
    if req.status not in {RequestStatus.PENDING,RequestStatus.DELIVERED,RequestStatus.OVERDUE}: raise ProblemError("request_closed","So‘rov yopilgan")
    db.add(ProblemAnswer(request_id=req.id,author_id=actor.id,text=text,decline_reason=decline,suggested_recipient_id=suggested)); req.status=RequestStatus.DECLINED if decline else RequestStatus.ANSWERED; req.answered_at=utcnow()
    summary_changed=False; old_summary=case.root_cause_summary
    if text and old_summary:
        whys=(await db.execute(select(ProblemWhyStep).where(ProblemWhyStep.problem_id==case.id,ProblemWhyStep.status==WhyStatus.ANSWERED).order_by(ProblemWhyStep.level))).scalars().all()
        answers=[step.answer_summary or "" for step in whys]+[text]
        assessment,provider,prompt_hash=await assess_why(case,max(3,min(5,len(answers))),answers)
        new_summary=assessment["root_cause_summary"].strip()[:10000]
        summary_changed=bool(new_summary and " ".join(new_summary.split()).casefold() != " ".join(old_summary.split()).casefold())
        if summary_changed:
            case.root_cause_summary=new_summary; case.root_cause_kind=assessment["root_cause_kind"].strip()[:64] or case.root_cause_kind; case.confidence=assessment["confidence"]
            db.add(ProblemSummaryVersion(problem_id=case.id,summary_text=new_summary,supported_claim_ids=[str(step.id) for step in whys]+[str(req.id)],pending_items=assessment["missing_information"],created_by_type="ai",summary_hash=summary_hash(case,new_summary),model_version=provider,prompt_hash=prompt_hash))
    await touch(db,case,ProblemStatus.ANALYZING); await event(db,case.id,actor.id,"problem.request.answered" if not decline else "problem.request.declined",request_id=str(req.id))
    if summary_changed:
        await event(db,case.id,None,"problem.summary.updated",request_id=str(req.id),previous_hash=hashlib.sha256((old_summary or "").encode()).hexdigest(),new_hash=hashlib.sha256((case.root_cause_summary or "").encode()).hexdigest())
        await notify_exact(db,recipient_id=case.current_leader_id,sender_id=actor.id,notif_type="problem_message",event_type="problem.message",title="Muammo xulosasi yangilandi",body="Yangi javob asosida AI xulosasi yangilandi. Tafsilotni tizim ichida ko‘ring.",case=case)
    return case
async def reporter_review(db,case,actor,data):
    assert_reporter(case,actor); assert_version(case,data.expected_version)
    if case.status not in {ProblemStatus.ROOT_CAUSE_READY,ProblemStatus.NEEDS_MORE_INFO,ProblemStatus.ANALYZING}: raise ProblemError("not_ready_for_review","Xulosa hali review uchun tayyor emas")
    if data.decision=="confirm":
        pending=(await db.execute(select(ProblemInformationRequest.id).where(ProblemInformationRequest.problem_id==case.id,ProblemInformationRequest.status.in_([RequestStatus.PENDING,RequestStatus.DELIVERED,RequestStatus.OVERDUE])))).all(); status=ProblemStatus.READY_TO_SEND_WITH_PENDING if pending else ProblemStatus.READY_TO_SEND
    else: status=ProblemStatus.INTERVIEWING_REPORTER
    await touch(db,case,status); await event(db,case.id,actor.id,"problem.reporter.review",decision=data.decision,note=data.note); return case
async def route(db,case,actor,leader_id,route_type,selection_mode,reason,key,summary=None):
    existing=(await db.execute(select(ProblemRoute).where(ProblemRoute.idempotency_key==key))).scalar_one_or_none()
    if existing: return existing
    if case.current_leader_id and route_type==RouteType.LEADER_ESCALATION:
        await db.execute(update(ProblemRoute).where(ProblemRoute.problem_id==case.id,ProblemRoute.status.in_([RouteStatus.SENT,RouteStatus.SEEN,RouteStatus.REVIEWING])).values(status=RouteStatus.SUPERSEDED,closed_at=utcnow()))
    r=ProblemRoute(problem_id=case.id,sequence_no=case.current_route_level+1,from_user_id=actor.id,to_leader_id=leader_id,route_type=route_type,selection_mode=selection_mode,selection_reason=reason,summary_snapshot_hash=summary_hash(case,summary),problem_version=case.version,idempotency_key=key)
    db.add(r); await db.flush()
    if route_type == RouteType.LEADER_ESCALATION and actor.id != leader_id:
        db.add(ProblemParticipant(problem_id=case.id,user_id=actor.id,role=ParticipantRole.PREVIOUS_LEADER,access_level="watch",added_by=actor.id,route_id=r.id))
    db.add(ProblemParticipant(problem_id=case.id,user_id=leader_id,role=ParticipantRole.CURRENT_LEADER,access_level="full",added_by=actor.id,route_id=r.id))
    case.current_leader_id=leader_id; case.selected_leader_id=leader_id; case.current_route_level+=1; case.published_at=utcnow(); await touch(db,case,ProblemStatus.SENT_TO_LEADER); event_type="problem.sent_to_leader" if route_type==RouteType.REPORTER_SUBMIT else "problem.escalated_to_next_leader"; await event(db,case.id,actor.id,event_type,recipient_id=str(leader_id),delivery={"recipient_id":str(leader_id),"channel":"in_app","fallback":"none"}); await notify_exact(db,recipient_id=leader_id,sender_id=actor.id,notif_type="problem_sent_to_leader" if route_type!=RouteType.LEADER_ESCALATION else "problem_escalated",event_type=event_type,title="Yangi muammoli vaziyat" if route_type!=RouteType.LEADER_ESCALATION else "Muammoli vaziyat yuqoriga yuborildi",body=case.title,case=case); return r
async def submit_to_leader(db,case,actor,data):
    assert_reporter(case,actor); assert_version(case,data.expected_version)
    if case.status not in {ProblemStatus.READY_TO_SEND,ProblemStatus.READY_TO_SEND_WITH_PENDING,ProblemStatus.INCOMPLETE_ESCALATED}: raise ProblemError("case_not_sendable","Avval xulosani reporter tasdiqlashi kerak")
    leader=data.leader_id or case.selected_leader_id
    if not leader: raise ProblemError("leader_required","Rahbar tanlanmagan")
    if not await is_eligible_leader(db,actor,leader): raise ProblemError("ineligible_leader","Rahbar ruxsat etilgan zanjirda emas",403)
    return await route(db,case,actor,leader,RouteType.REPORTER_SUBMIT,"explicit" if data.leader_id else "default_manager",case.routing_reason or "reporter selection",data.idempotency_key)
async def add_message(db,case,actor,data):
    if not await can_view(db,case,actor): raise ProblemError("case_forbidden","Bu muammoni ko‘rish huquqi yo‘q",403)
    existing=(await db.execute(select(ProblemMessage).where(ProblemMessage.idempotency_key==data.idempotency_key))).scalar_one_or_none()
    if existing:return existing
    msg=ProblemMessage(problem_id=case.id,author_id=actor.id,body=data.body,reply_to_id=data.reply_to_id,idempotency_key=data.idempotency_key); db.add(msg); await touch(db,case,ProblemStatus.LEADER_REVIEWING if case.current_leader_id else None); recipient=case.reporter_id if actor.id==case.current_leader_id else case.current_leader_id; await event(db,case.id,actor.id,"problem.message.created",message_id=str(msg.id),recipient_id=str(recipient) if recipient else None,delivery={"recipient_id":str(recipient) if recipient else None,"channel":"in_app","fallback":"none"}); await notify_exact(db,recipient_id=recipient,sender_id=actor.id,notif_type="problem_message",event_type="problem.message",title="Muammo bo‘yicha yangi xabar",body=data.body[:500],case=case); return msg
async def resolve_case(db,case,actor,data):
    assert_current_leader(case,actor); assert_version(case,data.expected_version)
    case.resolved_at=utcnow(); await touch(db,case,ProblemStatus.RESOLVED); await event(db,case.id,actor.id,"problem.resolved",resolution_note=data.resolution_note,recipient_id=str(case.reporter_id),delivery={"recipient_id":str(case.reporter_id),"channel":"in_app","fallback":"none"}); await notify_exact(db,recipient_id=case.reporter_id,sender_id=actor.id,notif_type="problem_resolved",event_type="problem.resolved",title="Muammoli vaziyat hal qilindi",body=data.resolution_note[:500],case=case); return case
async def escalate_case(db,case,actor,data):
    assert_current_leader(case,actor); assert_version(case,data.expected_version)
    nxt=data.leader_id
    if not nxt:
        nxt_user,_=await resolve_default_leader(db,actor); nxt=nxt_user.id if nxt_user else None
    if not nxt: raise ProblemError("no_next_leader","Yuqori rahbar topilmadi")
    if not await is_eligible_leader(db,actor,nxt): raise ProblemError("ineligible_leader","Faqat yuqori zanjirdagi rahbarga yuborish mumkin",403)
    return await route(db,case,actor,nxt,RouteType.LEADER_ESCALATION,"default_manager" if not data.leader_id else "explicit","leader escalation",data.idempotency_key,data.summary)
async def request_reopen(db,case,actor,data):
    assert_reporter(case,actor); assert_version(case,data.expected_version)
    if case.status!=ProblemStatus.RESOLVED: raise ProblemError("not_resolved","Faqat yakunlangan holat qayta ochilishi mumkin")
    await touch(db,case,ProblemStatus.LEADER_REVIEWING); await event(db,case.id,actor.id,"problem.reopen_requested",reason=data.reason); return case
async def request_extension(db, request_id, actor, requested_due_at, reason, expected):
    req=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.id==request_id))).scalar_one_or_none()
    if not req: raise ProblemError("request_not_found","So‘rov topilmadi",404)
    case=await get_case(db,req.problem_id); assert_version(case,expected)
    if req.recipient_id != actor.id: raise ProblemError("request_recipient_only","Bu savol sizga yo‘naltirilmagan",403)
    requested_due_at = normalize_deadline(requested_due_at)
    if requested_due_at <= utcnow(): raise ProblemError("invalid_due_at","Qo‘shimcha muddat kelajakda bo‘lishi kerak")
    req.due_at=requested_due_at; await touch(db,case); await event(db,case.id,actor.id,"problem.request.extension_requested",request_id=str(req.id),reason=reason); return case
async def remind_request(db, case, actor, request_id):
    assert_current_leader(case,actor)
    req=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.id==request_id,ProblemInformationRequest.problem_id==case.id))).scalar_one_or_none()
    if not req: raise ProblemError("request_not_found","So‘rov topilmadi",404)
    if req.status not in {RequestStatus.PENDING,RequestStatus.DELIVERED,RequestStatus.OVERDUE}: raise ProblemError("request_closed","Yopilgan so‘rov uchun eslatma yuborilmaydi")
    if req.reminder_count >= 2: raise ProblemError("reminder_limit","Avtomatik eslatma limiti tugagan")
    req.reminder_count += 1; await touch(db,case); await event(db,case.id,actor.id,"problem.request.reminded",request_id=str(req.id),reminder_count=req.reminder_count,recipient_id=str(req.recipient_id)); await notify_exact(db,recipient_id=req.recipient_id,sender_id=actor.id,notif_type="problem_request_reminder",event_type="problem.request_reminder",title="Muammo bo‘yicha javob eslatmasi",body="Savol va javob oynasini himoyalangan havola orqali oching.",case=case); return req
async def reroute_request(db,case,actor,request_id,recipient_id,basis,expected):
    assert_current_leader(case,actor); assert_version(case,expected)
    old=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.id==request_id,ProblemInformationRequest.problem_id==case.id))).scalar_one_or_none()
    if not old: raise ProblemError("request_not_found","So‘rov topilmadi",404)
    recipient=(await db.execute(select(User).where(User.id==recipient_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
    if not recipient: raise ProblemError("recipient_not_found","Aniq faol mas’ul topilmadi",404)
    old.status=RequestStatus.CANCELLED
    new=ProblemInformationRequest(problem_id=case.id,why_step_id=old.why_step_id,recipient_id=recipient_id,selection_basis=basis,question_text=old.question_text,due_at=old.due_at,delivery_channels=["in_app"],status=RequestStatus.DELIVERED)
    db.add(new); await touch(db,case); await event(db,case.id,actor.id,"problem.request.rerouted",old_request_id=str(old.id),recipient_id=str(recipient_id)); await notify_exact(db,recipient_id=recipient_id,sender_id=actor.id,notif_type="problem_information_requested",event_type="problem.information_requested",title="Sizdan ma’lumot kutilmoqda",body="Savol maxfiyligi sababli matn faqat tizim ichida ko‘rsatiladi.",case=case); return new
async def mark_read(db,case,actor):
    if not await can_view(db,case,actor): raise ProblemError("case_forbidden","Bu muammoni ko‘rish huquqi yo‘q",403)
    await db.execute(update(ProblemRoute).where(ProblemRoute.problem_id==case.id,ProblemRoute.to_leader_id==actor.id,ProblemRoute.seen_at.is_(None)).values(seen_at=utcnow(),status=RouteStatus.SEEN))
    await db.execute(update(ProblemMessage).where(ProblemMessage.problem_id==case.id,ProblemMessage.author_id!=actor.id,ProblemMessage.read_at.is_(None)).values(read_at=utcnow()))
    await event(db,case.id,actor.id,"problem.message.read")
async def route_to_council(db,case,actor,question,expected):
    assert_current_leader(case,actor); assert_version(case,expected)
    files=(await db.execute(select(ProblemFile).where(ProblemFile.problem_id==case.id))).scalars().all()
    evidence=[{
        "kind":"problem",
        "ref_type":"problem_case",
        "ref_id":str(case.id),
        "label":case.title,
        "excerpt":case.root_cause_summary or case.initial_description,
        "checksum":summary_hash(case),
        "snapshot_locator":{"problem_version":case.version},
    }]
    evidence.extend({
        "kind":"file",
        "ref_type":"problem_file",
        "ref_id":str(item.id),
        "label":item.filename,
        "checksum":item.checksum,
        "source_url":f"/api/v1/problems/{case.id}/files/{item.id}",
        "snapshot_locator":{"problem_version":case.version},
    } for item in files)
    try:
        council_case_id=await handoff_problem(db,{
            "problem_id":case.id,
            "owner_id":actor.id,
            "title":case.title,
            "question":question,
            "sensitivity":"restricted" if case.confidentiality==Confidentiality.RESTRICTED else "internal",
            "evidence":evidence,
        })
    except RuntimeError as exc:
        raise ProblemError("council_unavailable","AI Kengash vaqtincha mavjud emas",503) from exc
    case.council_case_id=council_case_id
    await touch(db,case,ProblemStatus.COUNCIL_CASE_CREATED)
    await event(db,case.id,actor.id,"problem.routed_to_council",question=question,council_case_id=str(council_case_id))
    return case

async def attach_file_metadata(db, case, actor, data):
    if not await can_view(db, case, actor): raise ProblemError("case_forbidden","Bu muammoni ko‘rish huquqi yo‘q",403)
    assert_version(case, data.expected_version)
    expected_prefix=f"problem-cases/{case.id}/"
    if not data.object_key.startswith(expected_prefix) or ".." in data.object_key:
        raise ProblemError("invalid_file_key","Fayl ushbu muammo uchun xavfsiz yuklanmagan",403)
    if data.request_id:
        req=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.id==data.request_id,ProblemInformationRequest.problem_id==case.id))).scalar_one_or_none()
        if not req or req.recipient_id != actor.id: raise ProblemError("request_file_forbidden","Fayl faqat o‘zingizning so‘rovingizga biriktiriladi",403)
    if data.message_id:
        msg=(await db.execute(select(ProblemMessage).where(ProblemMessage.id==data.message_id,ProblemMessage.problem_id==case.id))).scalar_one_or_none()
        if not msg: raise ProblemError("message_file_forbidden","Xabar ushbu muammoga tegishli emas",403)
    f=ProblemFile(problem_id=case.id,message_id=data.message_id,request_id=data.request_id,object_key=data.object_key,filename=data.filename,content_type=data.content_type,size_bytes=data.size_bytes,checksum=data.checksum,uploader_id=actor.id)
    db.add(f); await touch(db,case); await event(db,case.id,actor.id,"problem.file.attached",file_name=data.filename); return f

async def detail_bundle(db, case, actor):
    if not await can_view(db,case,actor): raise ProblemError("problem_not_found","Muammoli vaziyat topilmadi",404)
    reporter=(await db.execute(select(User).where(User.id==case.reporter_id))).scalar_one_or_none()
    leader=(await db.execute(select(User).where(User.id==case.current_leader_id))).scalar_one_or_none() if case.current_leader_id else None
    whys=(await db.execute(select(ProblemWhyStep).where(ProblemWhyStep.problem_id==case.id).order_by(ProblemWhyStep.level,ProblemWhyStep.created_at))).scalars().all()
    files=(await db.execute(select(ProblemFile).where(ProblemFile.problem_id==case.id).order_by(ProblemFile.created_at))).scalars().all()
    pending=(await db.execute(select(ProblemInformationRequest).where(ProblemInformationRequest.problem_id==case.id,ProblemInformationRequest.status.in_([RequestStatus.PENDING,RequestStatus.DELIVERED,RequestStatus.OVERDUE])).order_by(ProblemInformationRequest.due_at))).scalars().all()
    routes=(await db.execute(select(ProblemRoute).where(ProblemRoute.problem_id==case.id).order_by(ProblemRoute.sequence_no))).scalars().all()
    messages=(await db.execute(select(ProblemMessage).where(ProblemMessage.problem_id==case.id,ProblemMessage.is_current.is_(True)).order_by(ProblemMessage.created_at))).scalars().all()
    timeline=(await db.execute(select(ProblemEvent).where(ProblemEvent.problem_id==case.id).order_by(ProblemEvent.occurred_at))).scalars().all()
    return reporter,leader,whys,files,pending,routes,messages,timeline
async def get_file_for_view(db, case, actor, file_id):
    if not await can_view(db,case,actor): raise ProblemError("problem_not_found","Muammoli vaziyat topilmadi",404)
    f=(await db.execute(select(ProblemFile).where(ProblemFile.id==file_id,ProblemFile.problem_id==case.id))).scalar_one_or_none()
    if not f: raise ProblemError("file_not_found","Fayl topilmadi",404)
    return f
async def information_request_suggestions(db, case, actor):
    assert_reporter(case,actor)
    links: dict[uuid.UUID,str] = {}
    if getattr(case,"linked_task_id",None):
        rows=(await db.execute(text("""
            SELECT user_id, relation FROM (
                SELECT ts.user_id, 'topshiriq nazoratchisi' AS relation, 1 AS priority
                  FROM task_supervisors ts WHERE ts.task_id=:task_id
                UNION ALL
                SELECT ta.user_id, 'topshiriq ijrochisi', 2
                  FROM task_assignees ta WHERE ta.task_id=:task_id
                UNION ALL
                SELECT t.creator_id, 'topshiriq yaratuvchisi', 3
                  FROM tasks t WHERE t.id=:task_id
            ) linked ORDER BY priority
        """),{"task_id":case.linked_task_id})).mappings().all()
        for row in rows:
            if row["user_id"] != actor.id and row["user_id"] not in links: links[row["user_id"]]=row["relation"]
    if links:
        found=(await db.execute(select(User).where(User.id.in_(list(links)),User.is_active.is_(True),User.deleted_at.is_(None)))).scalars().all()
        by_id={user.id:user for user in found}; candidates=[by_id[user_id] for user_id in links if user_id in by_id][:5]
    else:
        scope_department=case.department_id or getattr(actor,"department_id",None)
        if not scope_department: return []
        query=select(User).where(User.is_active.is_(True),User.deleted_at.is_(None),User.id != actor.id)
        query=query.where(User.department_id==scope_department)
        pool=(await db.execute(query.order_by(User.level,User.full_name).limit(50))).scalars().all()
        terms={word.strip(".,:;!?()[]").lower() for word in f"{case.title} {getattr(case,'initial_description','')}".split() if len(word.strip(".,:;!?()[]"))>=4}
        def relevance(user):
            mandate=f"{user.role_description or ''} {user.job_title or ''}".lower()
            return sum(term in mandate for term in terms)
        candidates=sorted(pool,key=lambda user:(-relevance(user),user.level or 999,user.full_name))[:5]
    result=[]
    for rank,user in enumerate(candidates,1):
        context=(user.role_description or user.job_title or "lavozim vakolati")[:180]
        relation=links.get(user.id)
        basis=f"{relation}; tizimdagi vazifasi: {context}" if relation else f"Bir xil bo‘lim doirasida lavozim/vakolat mosligi: {context}"
        result.append({"user":user,"selection_basis":basis,"proposed_question":f"{case.title} bo‘yicha sizning vakolatingizdagi fakt, sana va mavjud dalilni taqdim eta olasizmi?","rank":rank})
    return result
