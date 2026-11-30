from __future__ import annotations
from uuid import UUID, uuid4
import hashlib
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.users.models import User
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db
from app.shared.storage import MAX_UPLOAD_BYTES, delete_object, get_object_stream, put_object
from . import service
from .models import ProblemCase, ProblemFile, ProblemInformationRequest, ProblemMessage, ProblemRoute, ProblemWhyStep, RequestStatus
from .schemas import *

router=APIRouter(
    prefix="/problems",
    tags=["problems"],
    dependencies=[Depends(require_permission(Permission.PROBLEM_VIEW_OWN))],
)
def fail(e): raise HTTPException(status_code=e.status_code,detail={"error_code":e.code,"message":e.message})
async def guarded(call):
    try:return await call
    except service.ProblemError as e: fail(e)
def out(case): return CaseOut.model_validate(case,from_attributes=True)
def user_ref(u): return UserRef(id=u.id,full_name=u.full_name,job_title=u.job_title,department_id=u.department_id,avatar_key=u.avatar_key,avatar_url=None)
def file_out(f, case_id): return FileOut(id=f.id,filename=f.filename,content_type=f.content_type,size_bytes=f.size_bytes,checksum=f.checksum,uploader_id=f.uploader_id,created_at=f.created_at,url=f"/api/v1/problems/{case_id}/files/{f.id}")
def detail_out(case, bundle):
    reporter, leader, whys, files, pending, routes, messages, timeline = bundle
    return CaseDetailOut(**out(case).model_dump(), reporter=user_ref(reporter) if reporter else None, current_leader=user_ref(leader) if leader else None, executive_summary=case.root_cause_summary, why_steps=[WhyStepOut.model_validate(x,from_attributes=True) for x in whys], files=[file_out(x,case.id) for x in files], pending_requests=[RequestOut.model_validate(x,from_attributes=True).model_copy(update={"problem_version": case.version}) for x in pending], routes=[RouteOut.model_validate(x,from_attributes=True) for x in routes], messages=[MessageOut.model_validate(x,from_attributes=True) for x in messages], timeline=[TimelineEventOut.model_validate(x,from_attributes=True) for x in timeline])

@router.post("/",response_model=CaseOut,status_code=status.HTTP_201_CREATED)
async def create(data:CaseCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_CREATE))):
    case=await guarded(service.create_case(db,current_user,data)); await db.commit(); return out(case)
@router.patch("/{case_id}",response_model=CaseOut)
async def update(case_id:UUID,data:CaseUpdate,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case_for_update(db,case_id)); await guarded(service.update_case(db,case,current_user,data)); await db.commit(); return out(case)
@router.delete("/{case_id}",status_code=status.HTTP_204_NO_CONTENT)
async def delete(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case_for_update(db,case_id)); await guarded(service.delete_case(db,case,current_user)); await db.commit()
@router.post("/{case_id}/start-analysis",response_model=CaseOut)
async def start(case_id:UUID,data:StartAnalysis,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    if not data.consent: raise HTTPException(422,detail={"error_code":"consent_required","message":"Tahlil uchun rozilik talab qilinadi"})
    case=await guarded(service.get_case(db,case_id)); await guarded(service.start_analysis(db,case,current_user,data.expected_version)); await db.commit(); return out(case)
@router.post("/{case_id}/why-steps/{step_id}/answer",response_model=CaseOut)
async def answer_why(case_id:UUID,step_id:UUID,data:WhyAnswerCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case_for_update(db,case_id)); await guarded(service.answer_why(db,case,current_user,step_id,data.text,data.expected_version)); await db.commit(); return out(case)
@router.post("/{case_id}/information-requests",response_model=RequestOut,status_code=201)
async def request_info(case_id:UUID,data:InformationRequestCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_CREATE))):
    case=await guarded(service.get_case_for_update(db,case_id)); req=await guarded(service.create_information_request(db,case,current_user,data)); await db.commit(); return RequestOut.model_validate(req,from_attributes=True).model_copy(update={"problem_version": case.version})
@router.get("/{case_id}/information-request-suggestions",response_model=list[InformationRequestSuggestionOut])
async def information_request_suggestions(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); rows=await guarded(service.information_request_suggestions(db,case,current_user))
    return [InformationRequestSuggestionOut(recipient=user_ref(row["user"]),selection_basis=row["selection_basis"],proposed_question=row["proposed_question"],rank=row["rank"]) for row in rows]
@router.get("/requests/mine",response_model=list[RequestOut])
async def requests_mine(db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ANSWER_REQUEST))):
    rows=(await db.execute(select(ProblemInformationRequest,ProblemCase.version).join(ProblemCase,ProblemCase.id==ProblemInformationRequest.problem_id).where(ProblemInformationRequest.recipient_id==current_user.id).order_by(ProblemInformationRequest.due_at))).all()
    return [RequestOut.model_validate(request,from_attributes=True).model_copy(update={"problem_version":version}) for request,version in rows]
@router.post("/requests/{request_id}/answer",response_model=CaseOut)
async def request_answer(request_id:UUID,data:RequestAnswerCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ANSWER_REQUEST))):
    case=await guarded(service.answer_request(db,request_id,current_user,data.text,data.suggested_recipient_id,data.expected_version)); await db.commit(); return out(case)
@router.post("/requests/{request_id}/decline",response_model=CaseOut)
async def decline(request_id:UUID,data:RequestDecline,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ANSWER_REQUEST))):
    case=await guarded(service.answer_request(db,request_id,current_user,None,data.suggested_recipient_id,data.expected_version,data.reason)); await db.commit(); return out(case)
@router.post("/requests/{request_id}/request-extension",response_model=CaseOut)
async def extension(request_id:UUID,data:RequestExtension,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ANSWER_REQUEST))):
    case=await guarded(service.request_extension(db,request_id,current_user,data.requested_due_at,data.reason,data.expected_version)); await db.commit(); return out(case)
@router.post("/{case_id}/reporter-review",response_model=CaseOut)
async def review(case_id:UUID,data:ReporterReview,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); await guarded(service.reporter_review(db,case,current_user,data)); await db.commit(); return out(case)
@router.get("/{case_id}/eligible-leaders",response_model=EligibleLeaderOut)
async def leaders(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id));
    if current_user.id not in {case.reporter_id,case.current_leader_id}: raise HTTPException(403,detail={"error_code":"leader_picker_forbidden"})
    default,eligible,reason=await service.eligible_leaders(db,current_user); return EligibleLeaderOut(default_leader=user_ref(default) if default else None,eligible=[user_ref(x) for x in eligible],reason=reason)
@router.post("/{case_id}/submit-to-leader",response_model=RouteOut)
async def submit(case_id:UUID,data:SubmitToLeader,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_SUBMIT_TO_LEADER))):
    case=await guarded(service.get_case_for_update(db,case_id)); r=await guarded(service.submit_to_leader(db,case,current_user,data)); await db.commit(); return RouteOut.model_validate(r,from_attributes=True)
@router.get("/leader/inbox",response_model=list[CaseOut])
async def inbox(db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_VIEW_LEADER_INBOX))):
    rows=(await db.execute(select(ProblemCase).where(ProblemCase.current_leader_id==current_user.id, ProblemCase.status != ProblemStatus.CANCELLED).order_by(ProblemCase.last_activity_at.desc()))).scalars().all(); return [out(x) for x in rows]
@router.get("/mine",response_model=list[CaseOut])
async def mine(db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    rows=(await db.execute(select(ProblemCase).where(ProblemCase.reporter_id==current_user.id, ProblemCase.status != ProblemStatus.CANCELLED).order_by(ProblemCase.last_activity_at.desc()))).scalars().all(); return [out(x) for x in rows]
@router.get("/{case_id}",response_model=CaseDetailOut)
async def detail(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id));
    return detail_out(case,await guarded(service.detail_bundle(db,case,current_user)))
@router.get("/{case_id}/why-steps",response_model=list[WhyStepOut])
async def why_steps(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id));
    if not await service.can_view(db,case,current_user): raise HTTPException(404,detail={"error_code":"problem_not_found"})
    rows=(await db.execute(select(ProblemWhyStep).where(ProblemWhyStep.problem_id==case_id).order_by(ProblemWhyStep.level))).scalars().all(); return [WhyStepOut.model_validate(x,from_attributes=True) for x in rows]
@router.get("/{case_id}/messages",response_model=list[MessageOut])
async def messages(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id));
    if not await service.can_view(db,case,current_user): raise HTTPException(404,detail={"error_code":"problem_not_found"})
    rows=(await db.execute(select(ProblemMessage).where(ProblemMessage.problem_id==case_id,ProblemMessage.is_current.is_(True)).order_by(ProblemMessage.created_at))).scalars().all(); return [MessageOut.model_validate(x,from_attributes=True) for x in rows]
@router.post("/{case_id}/messages",response_model=MessageOut,status_code=201)
async def message(case_id:UUID,data:MessageCreate,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_MESSAGE))):
    case=await guarded(service.get_case(db,case_id)); msg=await guarded(service.add_message(db,case,current_user,data)); await db.commit(); return MessageOut.model_validate(msg,from_attributes=True)
@router.post("/{case_id}/files",response_model=FileOut,status_code=201)
async def attach_file(case_id:UUID,file:UploadFile=File(...),expected_version:int=Form(...),request_id:UUID|None=Form(None),message_id:UUID|None=Form(None),db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    """Durably stores an evidence file, then atomically binds its immutable metadata.
    File is never sent to Telegram; only protected case views may retrieve its key.
    """
    payload=await file.read()
    if not payload: raise HTTPException(422,detail={"error_code":"empty_file","message":"Bo‘sh fayl biriktirilmaydi"})
    if len(payload)>MAX_UPLOAD_BYTES: raise HTTPException(413,detail={"error_code":"file_too_large","message":"Fayl ruxsat etilgan hajmdan katta"})
    safe_name=(file.filename or "evidence.bin").replace("/","_").replace("\\","_")
    key=f"problem-cases/{case_id}/{uuid4().hex}-{safe_name}"
    put_object(key,payload,file.content_type or "application/octet-stream")
    data=FileMetadataCreate(object_key=key,filename=safe_name,content_type=file.content_type or "application/octet-stream",size_bytes=len(payload),checksum=hashlib.sha256(payload).hexdigest(),request_id=request_id,message_id=message_id,expected_version=expected_version)
    try:
        case=await guarded(service.get_case(db,case_id)); f=await guarded(service.attach_file_metadata(db,case,current_user,data)); await db.commit(); return file_out(f,case.id)
    except Exception:
        delete_object(key)
        raise
@router.get("/{case_id}/files/{file_id}")
async def download_file(case_id:UUID,file_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); f=await guarded(service.get_file_for_view(db,case,current_user,file_id))
    try: upstream=get_object_stream(f.object_key)
    except Exception as exc: raise HTTPException(404,detail={"error_code":"file_missing","message":"Fayl saqlash joyida topilmadi"}) from exc
    def iterate():
        try:
            for chunk in upstream.stream(64*1024): yield chunk
        finally:
            upstream.close(); upstream.release_conn()
    return StreamingResponse(iterate(),media_type=f.content_type,headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(f.filename,safe='')}"})
@router.post("/{case_id}/mark-read",status_code=204)
async def mark_read(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); await guarded(service.mark_read(db,case,current_user)); await db.commit()
@router.post("/{case_id}/remind",response_model=RequestOut)
async def remind(case_id:UUID,request_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_REMIND))):
    case=await guarded(service.get_case(db,case_id)); req=await guarded(service.remind_request(db,case,current_user,request_id)); await db.commit(); return RequestOut.model_validate(req,from_attributes=True)
@router.post("/{case_id}/reroute-request",response_model=RequestOut)
async def reroute(case_id:UUID,data:RerouteRequest,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_TRIAGE))):
    case=await guarded(service.get_case(db,case_id)); req=await guarded(service.reroute_request(db,case,current_user,data.request_id,data.recipient_id,data.selection_basis,data.expected_version)); await db.commit(); return RequestOut.model_validate(req,from_attributes=True)
@router.post("/{case_id}/resolve",response_model=CaseOut)
async def resolve(case_id:UUID,data:ResolveCase,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_RESOLVE))):
    case=await guarded(service.get_case_for_update(db,case_id)); await guarded(service.resolve_case(db,case,current_user,data)); await db.commit(); return out(case)
@router.post("/{case_id}/escalate",response_model=RouteOut)
async def escalate(case_id:UUID,data:EscalateCase,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ESCALATE))):
    case=await guarded(service.get_case_for_update(db,case_id)); r=await guarded(service.escalate_case(db,case,current_user,data)); await db.commit(); return RouteOut.model_validate(r,from_attributes=True)
@router.post("/{case_id}/request-reopen",response_model=CaseOut)
async def reopen(case_id:UUID,data:ReopenRequest,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); await guarded(service.request_reopen(db,case,current_user,data)); await db.commit(); return out(case)
@router.post("/{case_id}/route-to-council",response_model=CouncilRouteOut,status_code=202)
async def council(case_id:UUID,data:CouncilRoute,db:AsyncSession=Depends(get_db),current_user:User=Depends(require_permission(Permission.PROBLEM_ROUTE_TO_COUNCIL))):
    case=await guarded(service.get_case_for_update(db,case_id)); await guarded(service.route_to_council(db,case,current_user,data.question,data.expected_version)); await db.commit(); return CouncilRouteOut(problem_id=case.id,council_case_id=case.council_case_id,status=case.status,question=data.question,contract="decision_case_draft_requested")
@router.get("/{case_id}/routes",response_model=list[RouteOut])
async def routes(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id));
    if not await service.can_view(db,case,current_user): raise HTTPException(404,detail={"error_code":"problem_not_found"})
    rows=(await db.execute(select(ProblemRoute).where(ProblemRoute.problem_id==case_id).order_by(ProblemRoute.sequence_no))).scalars().all(); return [RouteOut.model_validate(x,from_attributes=True) for x in rows]
@router.get("/{case_id}/timeline",response_model=list[TimelineEventOut])
async def timeline(case_id:UUID,db:AsyncSession=Depends(get_db),current_user:User=Depends(get_current_user)):
    case=await guarded(service.get_case(db,case_id)); bundle=await guarded(service.detail_bundle(db,case,current_user)); return [TimelineEventOut.model_validate(x,from_attributes=True) for x in bundle[-1]]
