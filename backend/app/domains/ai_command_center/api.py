from __future__ import annotations
import asyncio
import logging
import hashlib
from urllib.parse import quote
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.auth.deps import get_current_user, require_ai_level_access, require_permission
from app.domains.users.models import User
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db
from app.shared.db.session import AsyncSessionLocal
from app.shared.storage import MAX_UPLOAD_BYTES, delete_object, get_object_stream, put_object
from . import service
from .models import ActionProposal, CaseClaim, CaseEvent, CaseEvidence, CouncilRun, CouncilRunEvent, DecisionCase, Mission
from .schemas import ActionEditIn, ActionOut, ActionProposalIn, ActionRejectIn, CaseCreate, CaseOut, CaseUpdate, ClaimChallengeIn, ConfirmActionIn, CouncilEmployeeReplyIn, CouncilForwardIn, CouncilGraphRunIn, CouncilGraphRunOut, CouncilMessageIn, CouncilRunIn, EvidenceIn, IdOut, MissionCreate, ScenarioCompareIn, SnapshotIn
from app.shared.kafka.producer import Topics, get_producer

router=APIRouter(
    prefix='/ai-command-center',
    tags=['ai-command-center'],
    dependencies=[Depends(require_ai_level_access())],
)
reply_router=APIRouter(prefix='/ai-command-replies',tags=['ai-command-replies'])
logger = logging.getLogger(__name__)

async def _case(db, case_id, user):
    row=await db.get(DecisionCase,case_id)
    if not row or not service.can_access_case(row,user): raise HTTPException(404,'Case not found')
    return row


async def _enqueue_council_run(db: AsyncSession, *, case: DecisionCase, actor_id: UUID, body: CouncilGraphRunIn) -> CouncilRun:
    """Persist before publishing so a worker never observes a non-existent run."""
    active = (await db.execute(select(CouncilRun).where(CouncilRun.case_id == case.id, CouncilRun.status.in_(["queued", "preparing", "analyzing", "critiquing", "synthesizing"])).order_by(CouncilRun.created_at.desc()))).scalar_one_or_none()
    if active:
        return active
    run = CouncilRun(case_id=case.id, requested_by_id=actor_id, status="queued", provider="pending", evidence_version=case.evidence_version, prompt_metadata={"agent_keys": body.agent_keys, "question": body.question, "graph_version": "langgraph-council-v1"}, visible_rationale="Agentlar alohida dalilli pozitsiya beradi; critic ularni tekshiradi.", result={"requires_human_confirmation": True})
    db.add(run)
    await db.flush()
    db.add(CouncilRunEvent(council_run_id=run.id, event_type="run.queued", payload={"case_id": str(case.id)}))
    await db.flush()
    return run


async def _publish_council_run(run_id: UUID) -> None:
    producer = await get_producer()
    await producer.send_and_wait(Topics.AI_COUNCIL_COMMANDS, value={"run_id": str(run_id)}, key=str(run_id))


async def _run_council_in_background(
    *,
    case_id: UUID,
    actor_id: UUID,
    agent_keys: list[str],
    provider_enabled: bool,
    question: str,
    conversation: list[dict],
    reply_to_id: str,
) -> None:
    """Chatni bloklamasdan Kengash tahlilini alohida sessiyada yakunlaydi."""
    async with AsyncSessionLocal() as background_db:
        row = await background_db.get(DecisionCase, case_id)
        if not row or row.status == "deleted":
            return
        try:
            await service.run_council(
                background_db,
                row,
                actor_id,
                agent_keys,
                provider_enabled,
                question_override=question,
                conversation=conversation,
                reply_to_id=reply_to_id,
            )
            await background_db.commit()
        except Exception as exc:
            await background_db.rollback()
            logger.exception("AI Kengash fon tahlili muvaffaqiyatsiz tugadi: case=%s", case_id)
            await service.append_event(
                background_db,
                case_id=case_id,
                actor_id=actor_id,
                event_type="council.run_failed",
                payload={"error": type(exc).__name__, "reply_to_id": reply_to_id},
                rationale="Kengash tahlilini qayta ishga tushirish mumkin.",
            )
            await background_db.commit()

@router.post('/cases',response_model=CaseOut,status_code=201)
async def create_case(body:CaseCreate, db:AsyncSession=Depends(get_db), current_user:User=Depends(require_permission(Permission.AI_COMMAND_CREATE_CASE))):
    row=await service.create_case(db,owner_id=current_user.id,title=body.title,question=body.question,sensitivity=body.sensitivity,source_problem_id=None,evidence_inputs=body.evidence); await db.commit(); await db.refresh(row); return row
@router.patch('/cases/{case_id}',response_model=CaseOut)
async def update_case(case_id:UUID,body:CaseUpdate,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    row=await _case(db,case_id,current_user)
    if not service.can_manage_case(row,current_user): raise HTTPException(403,'Bu AI ishini faqat muallif yoki administrator o‘zgartira oladi')
    try: out=await service.update_case(db,case=row,actor_id=current_user.id,title=body.title,question=body.question,sensitivity=body.sensitivity)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); await db.refresh(out); return out
@router.delete('/cases/{case_id}',status_code=204)
async def delete_case(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    row=await _case(db,case_id,current_user)
    if not service.can_manage_case(row,current_user): raise HTTPException(403,'Bu AI ishini faqat muallif yoki administrator o‘chira oladi')
    await service.delete_case(db,case=row,actor_id=current_user.id); await db.commit()

@router.get('/cases', response_model=list[CaseOut])
async def list_cases(db:AsyncSession=Depends(get_db), current_user:User=Depends(get_current_user)):
    role=getattr(getattr(current_user,'role',None),'value',getattr(current_user,'role',''))
    query=select(DecisionCase).where(DecisionCase.status != "deleted").order_by(DecisionCase.updated_at.desc())
    if role!='super_admin': query=query.where(DecisionCase.owner_id==current_user.id)
    return (await db.execute(query)).scalars().all()

@router.get('/cases/{case_id}',response_model=CaseOut)
async def case_detail(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)): return await _case(db,case_id,current_user)

@router.post('/cases/{case_id}/council')
async def council(case_id:UUID,body:CouncilRunIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_RUN_COUNCIL))):
    row=await _case(db,case_id,current_user); result=await service.run_council(db,row,current_user.id,body.agent_keys,body.provider_enabled); await db.commit(); return result


@router.post('/cases/{case_id}/council-runs', response_model=CouncilGraphRunOut, status_code=202)
async def create_council_graph_run(case_id: UUID, body: CouncilGraphRunIn, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(Permission.AI_COMMAND_RUN_COUNCIL))):
    row = await _case(db, case_id, current_user)
    run = await _enqueue_council_run(db, case=row, actor_id=current_user.id, body=body)
    await db.commit()
    try:
        await _publish_council_run(run.id)
    except Exception as exc:
        logger.exception("AI Kengash run queue publish failed: run=%s", run.id)
        raise HTTPException(503, "AI Kengash navbati vaqtincha mavjud emas") from exc
    return CouncilGraphRunOut(run_id=run.id, status=run.status)


@router.get('/council-runs/{run_id}')
async def council_graph_run(run_id: UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    run = await db.get(CouncilRun, run_id)
    if not run:
        raise HTTPException(404, 'Kengash run topilmadi')
    await _case(db, run.case_id, current_user)
    return {"run_id": str(run.id), "case_id": str(run.case_id), "status": run.status, "result": run.result, "created_at": run.created_at}


@router.get('/council-runs/{run_id}/events')
async def council_graph_events(run_id: UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    run = await db.get(CouncilRun, run_id)
    if not run:
        raise HTTPException(404, 'Kengash run topilmadi')
    await _case(db, run.case_id, current_user)
    events = (await db.execute(select(CouncilRunEvent).where(CouncilRunEvent.council_run_id == run_id).order_by(CouncilRunEvent.created_at.asc()))).scalars().all()
    return [{"id": str(item.id), "type": item.event_type, "payload": item.payload, "created_at": item.created_at} for item in events]

@router.get('/cases/{case_id}/messages')
async def council_messages(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    await _case(db,case_id,current_user)
    return await service.council_chat_messages(db,case_id)

@router.post('/cases/{case_id}/messages')
async def council_message(case_id:UUID,body:CouncilMessageIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_RUN_COUNCIL))):
    row=await _case(db,case_id,current_user)
    event=await service.append_event(db,case_id=case_id,actor_id=current_user.id,event_type='chat.user',payload={'text':body.text,'reply_to_id':body.reply_to_id,'reply_to_agent':body.reply_to_agent,'evidence_ids':[str(item) for item in body.evidence_ids],'use_current_data':body.use_current_data})
    history=await service.council_chat_messages(db,case_id)
    conversation=[{'sender':item.get('sender_key'),'text':item.get('text'),'reply_to_id':item.get('reply_to_id')} for item in history[-30:]]
    run = await _enqueue_council_run(db, case=row, actor_id=current_user.id, body=CouncilGraphRunIn(question=body.text, agent_keys=body.agent_keys))
    run.prompt_metadata = {**run.prompt_metadata, "reply_to_id": str(event.id), "conversation": conversation[-30:]}
    await db.commit()
    try:
        await _publish_council_run(run.id)
    except Exception:
        logger.exception("AI Kengash chat run queue publish failed: run=%s", run.id)
    return {"status": "queued", "message_id": str(event.id), "run_id": str(run.id)}

@router.post('/cases/{case_id}/forward')
async def council_forward(case_id:UUID,body:CouncilForwardIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_APPROVE_ACTION))):
    row=await _case(db,case_id,current_user)
    recipient=(await db.execute(select(User).where(User.id==body.recipient_id,User.is_active.is_(True),User.deleted_at.is_(None)))).scalar_one_or_none()
    if not recipient: raise HTTPException(404,'Faol xodim topilmadi')
    if not service.can_forward_case_to(row,current_user,recipient): raise HTTPException(403,'Bu maxfiylik darajasidagi xabarni tanlangan xodimga yuborish mumkin emas')
    proposal=await service.propose_action(db,case=row,actor_id=current_user.id,action_type='send_message',payload={'recipient_id':str(recipient.id),'text':body.text,'reply_to_id':body.reply_to_id},idempotency_key=body.idempotency_key,actor=current_user)
    if not proposal.dry_run.get('safe_to_confirm'): raise HTTPException(422,'Xabarni ushbu xodimga yuborib bo‘lmadi')
    proposal=await service.confirm_action(db,proposal=proposal,actor_id=current_user.id,expected_payload_hash=proposal.payload_hash,expected_version=proposal.version)
    proposal=await service.execute_confirmed_action(db,proposal=proposal,actor=current_user)
    if proposal.status != 'succeeded': raise HTTPException(502,'Xabar yetkazilmadi')
    await service.append_event(db,case_id=case_id,actor_id=current_user.id,event_type='chat.forwarded',payload={'text':body.text,'reply_to_id':body.reply_to_id,'recipient_id':str(recipient.id),'recipient_name':recipient.full_name,'action_id':str(proposal.id)})
    await db.commit()
    return {'status':'succeeded','recipient_id':str(recipient.id),'recipient_name':recipient.full_name}

@reply_router.get('/{action_id}')
async def forwarded_message(action_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    proposal=await db.get(ActionProposal,action_id)
    if not proposal or proposal.action_type!='send_message' or str((proposal.payload or {}).get('recipient_id'))!=str(current_user.id): raise HTTPException(404,'Xabar topilmadi')
    case=await db.get(DecisionCase,proposal.case_id)
    if not case: raise HTTPException(404,'AI Kengash ishi topilmadi')
    sender=await db.get(User,proposal.created_by_id)
    if not sender or not service.can_forward_case_to(case,sender,current_user): raise HTTPException(404,'Xabar topilmadi')
    reply_events=(await db.execute(select(CaseEvent).where(CaseEvent.case_id==case.id,CaseEvent.event_type=='chat.employee'))).scalars().all()
    answered=any(str((event.payload or {}).get('action_id'))==str(proposal.id) for event in reply_events)
    return {'action_id':str(proposal.id),'case_id':str(case.id),'case_title':case.title,'text':str((proposal.payload or {}).get('text') or ''),'answered':answered,'reply_count':sum(str((event.payload or {}).get('action_id'))==str(proposal.id) for event in reply_events)}

@reply_router.post('/{action_id}')
async def reply_forwarded_message(action_id:UUID,body:CouncilEmployeeReplyIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    proposal=(await db.execute(select(ActionProposal).where(ActionProposal.id==action_id).with_for_update())).scalar_one_or_none()
    if not proposal or proposal.action_type!='send_message' or str((proposal.payload or {}).get('recipient_id'))!=str(current_user.id): raise HTTPException(404,'Xabar topilmadi')
    case=await db.get(DecisionCase,proposal.case_id)
    if not case: raise HTTPException(404,'AI Kengash ishi topilmadi')
    sender=await db.get(User,proposal.created_by_id)
    if not sender or not service.can_forward_case_to(case,sender,current_user): raise HTTPException(404,'Xabar topilmadi')
    event=await service.append_event(db,case_id=case.id,actor_id=current_user.id,event_type='chat.employee',payload={'text':body.text,'reply_to_id':(proposal.payload or {}).get('reply_to_id'),'employee_name':current_user.full_name,'action_id':str(proposal.id)})
    history=await service.council_chat_messages(db,case.id)
    conversation=[{'sender':item.get('sender_key'),'text':item.get('text'),'reply_to_id':item.get('reply_to_id')} for item in history[-30:]]
    run = await _enqueue_council_run(db, case=case, actor_id=current_user.id, body=CouncilGraphRunIn(question=body.text, agent_keys=['operations','finance','legal','critic','strategist']))
    run.prompt_metadata = {**run.prompt_metadata, "reply_to_id": str(event.id), "conversation": conversation[-30:]}
    await db.commit()
    try:
        await _publish_council_run(run.id)
    except Exception:
        logger.exception("AI Kengash employee reply queue publish failed: run=%s", run.id)
    return {'status':'answered','case_id':str(case.id), 'run_id':str(run.id)}

@router.get('/cases/{case_id}/graph')
async def graph(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_VIEW_EVIDENCE))):
    row=await _case(db,case_id,current_user); return service.graph_projection(row,await service.list_case_evidence(db,case_id),await service.list_case_claims(db,case_id))

@router.get('/cases/{case_id}/timeline')
async def timeline(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    await _case(db,case_id,current_user); return [{'id':str(x.id),'type':x.event_type,'payload':x.payload,'rationale':x.rationale,'created_at':x.created_at} for x in await service.list_case_events(db,case_id)]

@router.get('/cases/{case_id}/evidence')
async def evidence_list(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_VIEW_EVIDENCE))):
    await _case(db,case_id,current_user); return [{'id':str(x.id),'kind':x.kind,'label':x.label,'ref_type':x.ref_type,'ref_id':x.ref_id,'excerpt':x.excerpt,'source_url':(f'/api/v1/ai-command-center/cases/{case_id}/evidence/files/{x.id}' if x.kind == 'file' else x.source_url),'snapshot_locator':x.snapshot_locator,'is_stale':x.is_stale,'stale_at':x.stale_at} for x in await service.list_case_evidence(db,case_id)]

@router.post('/cases/{case_id}/evidence',status_code=201)
async def evidence_add(case_id:UUID,body:EvidenceIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_CREATE_CASE))):
    row=await _case(db,case_id,current_user)
    try: item=await service.add_manual_evidence(db,case=row,actor_id=current_user.id,item=body)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); await db.refresh(item)
    return {'id':str(item.id),'kind':item.kind,'label':item.label,'ref_type':item.ref_type,'ref_id':item.ref_id,'excerpt':item.excerpt,'source_url':item.source_url,'snapshot_locator':item.snapshot_locator,'is_stale':item.is_stale,'stale_at':item.stale_at}

@router.post('/cases/{case_id}/evidence/file', status_code=201)
async def evidence_file_add(case_id: UUID, file: UploadFile = File(...), db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(Permission.AI_COMMAND_CREATE_CASE))):
    row = await _case(db, case_id, current_user)
    payload = await file.read()
    if not payload:
        raise HTTPException(422, 'Bo‘sh fayl biriktirib bo‘lmaydi')
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, 'Fayl ruxsat etilgan hajmdan katta')
    safe_name = (file.filename or 'asos-fayli.bin').replace('/', '_').replace('\\', '_')
    object_key = f'ai-command-cases/{case_id}/{uuid4().hex}-{safe_name}'
    content_type = file.content_type or 'application/octet-stream'
    put_object(object_key, payload, content_type)
    try:
        item = await service.add_uploaded_evidence(db, case=row, actor_id=current_user.id, object_key=object_key, filename=safe_name, content_type=content_type, size_bytes=len(payload), checksum=hashlib.sha256(payload).hexdigest())
        await db.commit()
        await db.refresh(item)
        return {'id':str(item.id),'kind':item.kind,'label':item.label,'ref_type':item.ref_type,'ref_id':item.ref_id,'excerpt':item.excerpt,'source_url':f'/api/v1/ai-command-center/cases/{case_id}/evidence/files/{item.id}','snapshot_locator':item.snapshot_locator,'is_stale':item.is_stale,'stale_at':item.stale_at}
    except Exception:
        delete_object(object_key)
        raise

@router.get('/cases/{case_id}/evidence/files/{evidence_id}')
async def evidence_file_download(case_id: UUID, evidence_id: UUID, db: AsyncSession = Depends(get_db), current_user: User = Depends(require_permission(Permission.AI_COMMAND_VIEW_EVIDENCE))):
    await _case(db, case_id, current_user)
    evidence = (await db.execute(select(CaseEvidence).where(CaseEvidence.id == evidence_id, CaseEvidence.case_id == case_id))).scalar_one_or_none()
    if evidence is None or evidence.kind != 'file':
        raise HTTPException(404, 'Fayl topilmadi')
    object_key = (evidence.metadata_json or {}).get('object_key')
    if not object_key:
        raise HTTPException(404, 'Fayl saqlash joyida topilmadi')
    try:
        stream = get_object_stream(object_key)
    except Exception as exc:
        raise HTTPException(404, 'Fayl saqlash joyida topilmadi') from exc
    def iterate():
        try:
            yield from stream.stream(64 * 1024)
        finally:
            stream.close()
            stream.release_conn()
    return StreamingResponse(iterate(), media_type=(evidence.metadata_json or {}).get('content_type', 'application/octet-stream'), headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(evidence.label or 'fayl', safe='')}"})

@router.get('/cases/{case_id}/claims')
async def claim_list(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_VIEW_EVIDENCE))):
    await _case(db,case_id,current_user); return [{'id':str(x.id),'statement':x.statement,'type':x.claim_type,'confidence':x.confidence,'evidence_ids':x.evidence_ids,'contested_by':x.contested_by} for x in await service.list_case_claims(db,case_id)]

@router.post('/claims/{claim_id}/challenge')
async def challenge_claim(claim_id:UUID,body:ClaimChallengeIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_RUN_COUNCIL))):
    row=await db.get(CaseClaim,claim_id)
    if not row: raise HTTPException(404,'Claim not found')
    await _case(db,row.case_id,current_user); out=await service.challenge_claim(db,claim=row,actor_id=current_user.id,reason=body.reason,evidence_ids=body.evidence_ids); await db.commit(); return {'id':str(out.id),'type':out.claim_type,'confidence':out.confidence}

@router.post('/cases/{case_id}/scenarios/compare')
async def compare_scenarios(case_id:UUID,body:ScenarioCompareIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_SIMULATE))):
    """Decision laboratory: compares declared assumptions, never invents facts."""
    await _case(db,case_id,current_user)
    out=await service.compare_and_persist_scenarios(db,case_id=case_id,actor_id=current_user.id,baseline=body.baseline,options=[x.model_dump() for x in body.options],workload=body.workload,dependencies=body.dependencies); await db.commit(); return {'id':str(out.id), **out.result}

@router.post('/cases/{case_id}/actions',response_model=ActionOut,status_code=201)
async def action(case_id:UUID,body:ActionProposalIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_PROPOSE_ACTION))):
    row=await _case(db,case_id,current_user); out=await service.propose_action(db,case=row,actor_id=current_user.id,action_type=body.action_type,payload=body.payload,idempotency_key=body.idempotency_key,actor=current_user); await db.commit(); await db.refresh(out); return out

@router.get('/actions/{action_id}',response_model=ActionOut)
async def get_action(action_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    row=await db.get(ActionProposal,action_id)
    if not row: raise HTTPException(404,'Action not found')
    await _case(db,row.case_id,current_user); return row

@router.put('/actions/{action_id}',response_model=ActionOut)
async def edit_action(action_id:UUID,body:ActionEditIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_PROPOSE_ACTION))):
    row=await db.get(ActionProposal,action_id)
    if not row: raise HTTPException(404,'Action not found')
    await _case(db,row.case_id,current_user)
    try: out=await service.edit_action(db,proposal=row,actor_id=current_user.id,payload=body.payload,reason=body.reason,actor=current_user)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); await db.refresh(out); return out

@router.post('/actions/{action_id}/reject',response_model=ActionOut)
async def reject_action(action_id:UUID,body:ActionRejectIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_APPROVE_ACTION))):
    row=await db.get(ActionProposal,action_id)
    if not row: raise HTTPException(404,'Action not found')
    await _case(db,row.case_id,current_user)
    try: out=await service.reject_action(db,proposal=row,actor_id=current_user.id,reason=body.reason)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); await db.refresh(out); return out

@router.post('/actions/{action_id}/retry',response_model=ActionOut)
async def retry_action(action_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_PROPOSE_ACTION))):
    row=await db.get(ActionProposal,action_id)
    if not row: raise HTTPException(404,'Action not found')
    case=await _case(db,row.case_id,current_user)
    if row.status not in {'expired','rejected','failed'}: raise HTTPException(422,'Only expired, rejected or failed actions can be retried')
    out=await service.propose_action(db,case=case,actor_id=current_user.id,action_type=row.action_type,payload=row.payload,idempotency_key=f'{row.idempotency_key}:retry:{row.version}',actor=current_user)
    await db.commit(); await db.refresh(out); return out

@router.post('/actions/{action_id}/confirm',response_model=ActionOut)
async def confirm(action_id:UUID,body:ConfirmActionIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_APPROVE_ACTION))):
    row=(await db.execute(select(ActionProposal).where(ActionProposal.id==action_id).with_for_update())).scalar_one_or_none()
    if not row: raise HTTPException(404,'Action not found')
    case=await _case(db,row.case_id,current_user)
    try:
        out=await service.confirm_action(db,proposal=row,actor_id=current_user.id,expected_payload_hash=body.expected_payload_hash,expected_version=body.expected_version)
        out=await service.execute_confirmed_action(db,proposal=out,actor=current_user)
    except ValueError as e: raise HTTPException(422,str(e))
    await db.commit(); await db.refresh(out); return out

@router.post('/cases/{case_id}/missions',response_model=IdOut,status_code=201)
async def mission(case_id:UUID,body:MissionCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_MANAGE_MISSION))):
    await _case(db,case_id,current_user); row=await service.create_mission(db,case_id=case_id,owner_id=current_user.id,**body.model_dump()); await db.commit(); return {'id':row.id}

@router.post('/missions/{mission_id}/snapshots',response_model=IdOut,status_code=201)
async def snapshot(mission_id:UUID,body:SnapshotIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_MANAGE_MISSION))):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    out=await service.snapshot_mission(db,row,body.value,body.note); await db.commit(); return {'id':out.id}

@router.get('/missions/{mission_id}')
async def mission_detail(mission_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    return {'id':str(row.id),'case_id':str(row.case_id),'objective':row.objective,'metric_key':row.metric_key,'baseline':row.baseline,'target':row.target,'status':row.status,'replan_state':row.replan_state}

@router.get('/missions/{mission_id}/snapshots')
async def mission_snapshots(mission_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    return [{'id':str(x.id),'value':x.value,'note':x.note,'captured_at':x.captured_at} for x in await service.get_mission_snapshots(db,mission_id)]

@router.post('/missions/{mission_id}/activate')
async def activate_mission(mission_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_MANAGE_MISSION))):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    if row.status=='closed': raise HTTPException(422,'Closed mission cannot be activated')
    row.status='active'; await db.commit(); return {'id':str(row.id),'status':row.status}

@router.post('/missions/{mission_id}/replan')
async def replan_mission(mission_id:UUID,body:ActionRejectIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_MANAGE_MISSION))):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    try: out=await service.replan_mission(db,mission=row,actor_id=current_user.id,reason=body.reason)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); return {'id':str(out.id),'replan_state':out.replan_state}

@router.post('/missions/{mission_id}/close')
async def close_mission(mission_id:UUID,body:ActionRejectIn,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.AI_COMMAND_MANAGE_MISSION))):
    row=await db.get(Mission,mission_id)
    if not row: raise HTTPException(404,'Mission not found')
    await _case(db,row.case_id,current_user)
    try: out=await service.close_mission(db,mission=row,actor_id=current_user.id,reason=body.reason)
    except ValueError as exc: raise HTTPException(422,str(exc))
    await db.commit(); return {'id':str(out.id),'status':out.status}
