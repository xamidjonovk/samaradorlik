import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin
from app.api.v1.ws import router as ws_router
from app.domains.ai import api as ai
from app.domains.ai_command_center import api as ai_command_center
from app.domains.assistant import api as assistant
from app.domains.audio import api as audio
from app.domains.districts import api as districts
from app.domains.permissions import api as permissions
from app.domains.problem_cases import api as problem_cases
from app.domains.audit import api as audit
from app.domains.auth import api as auth
from app.domains.auth.deps import require_nav
from app.domains.blockers import api as blockers
from app.domains.calendar import api as calendar
from app.domains.dashboard_files import api as dashboard_files
from app.domains.data_reports import api as data_reports
from app.domains.deadline_requests import api as deadline_requests
from app.domains.departments import api as departments
from app.domains.notifications import api as notifications
from app.domains.org_tree import api as org_tree
from app.domains.recurrences import api as recurrences
from app.domains.region_analytics import api as region_analytics
from app.domains.virtual_office import api as virtual_office
from app.domains.voice import api as voice
from app.domains.reports import api as reports
from app.domains.saved_views import api as saved_views
from app.domains.initiative import api as initiative
from app.domains.majlis import api as majlis
from app.domains.staff import api as staff
from app.domains.startups import api as startups
from app.domains.task_sources import api as task_sources
from app.domains.taskflow import api as taskflow
from app.domains.tasks import api as tasks
from app.domains.telegram import api as telegram
from app.domains.users import api as users
from app.shared.core.config import settings
from app.shared.kafka.producer import stop_producer
from app.orchestration.ai_actions import register_ai_action_adapters
import app.shared.db.registry  # noqa: F401 — registers domains with no api.py (e.g. staff)

register_ai_action_adapters()

logger = logging.getLogger(__name__)

_consumer_task: asyncio.Task | None = None
_score_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Hokimiyat API...")

    # Per-domain Kafka consumers — registered here, owned by their domain.
    from app.domains.tasks.events import run_dashboard_consumer, run_score_consumer
    global _consumer_task, _score_task
    _consumer_task = asyncio.create_task(run_dashboard_consumer())
    _score_task = asyncio.create_task(run_score_consumer())
    logger.info("Kafka consumers started")

    # Recover stale recording sessions (projects-xqyx): publish finalize signals
    # for any RECORDING sessions whose WS heartbeat has expired.
    from app.domains.audio.ws_heartbeat import recover_stale_sessions
    asyncio.create_task(recover_stale_sessions())

    yield

    if _consumer_task:
        _consumer_task.cancel()
        try:
            await _consumer_task
        except asyncio.CancelledError:
            pass

    if _score_task:
        _score_task.cancel()
        try:
            await _score_task
        except asyncio.CancelledError:
            pass

    await stop_producer()
    logger.info("Shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_router = APIRouter(prefix="/v1")
api_router.include_router(ai.router)
api_router.include_router(ai_command_center.router)
api_router.include_router(ai_command_center.reply_router)
api_router.include_router(voice.router)
api_router.include_router(auth.router)
api_router.include_router(tasks.router)
api_router.include_router(tasks.removal_router)
api_router.include_router(blockers.router)
api_router.include_router(users.router)
api_router.include_router(departments.router)
api_router.include_router(org_tree.router, dependencies=[Depends(require_nav("org_tree"))])
api_router.include_router(notifications.router)
api_router.include_router(admin.router)
api_router.include_router(deadline_requests.task_router)
api_router.include_router(deadline_requests.router)
api_router.include_router(calendar.router)
api_router.include_router(majlis.router)
api_router.include_router(saved_views.router)
api_router.include_router(recurrences.router)
api_router.include_router(reports.router)
api_router.include_router(data_reports.router)
api_router.include_router(dashboard_files.router)
api_router.include_router(audit.router)
api_router.include_router(audio.router)
api_router.include_router(initiative.router, dependencies=[Depends(require_nav("initiatives"))])
api_router.include_router(startups.router)
api_router.include_router(districts.router)
api_router.include_router(permissions.router)
api_router.include_router(problem_cases.router)
api_router.include_router(task_sources.router)
api_router.include_router(taskflow.router)
api_router.include_router(region_analytics.router)
api_router.include_router(virtual_office.router, dependencies=[Depends(require_nav("virtual_office"))])
api_router.include_router(staff.router)
api_router.include_router(telegram.router)
api_router.include_router(assistant.router)

app.include_router(api_router)
app.include_router(ws_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": settings.APP_NAME}
