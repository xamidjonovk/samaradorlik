from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init, worker_process_shutdown, worker_shutdown

from app.shared.celery.loop import reset_loop, shutdown_loop
from app.shared.core.config import settings

# NOTE: SQLAlchemy mapper registration (importing every domain's models module)
# happens in the entrypoint `app.celery.app`, which is what docker-compose
# starts via `celery -A app.celery.app`. Doing it here would create a
# forbidden app.shared -> app.domains import path.

celery_app = Celery(
    "hokimiyat",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.REDIS_URL.replace("/0", "/2"),
    include=[
        "app.celery.tasks.deadline_check",
        "app.celery.tasks.escalation_check",
        "app.celery.tasks.estimate_watchdog",
        "app.celery.tasks.notifications",
        "app.celery.tasks.push",
        "app.celery.tasks.recurring",
        "app.celery.tasks.backup",
        "app.celery.tasks.audit_export",
        "app.celery.tasks.stt_worker",
        "app.celery.tasks.finalize_worker",
        "app.celery.tasks.audio_reaper",
        "app.celery.tasks.analyze_response",
        "app.celery.tasks.majlis_reminders",
        "app.celery.tasks.daily_digest",
        "app.celery.tasks.overdue_digest",
        "app.celery.tasks.dashboard_items",
        "app.celery.tasks.quick_voice_task",
        "app.celery.tasks.assistant_submission",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Tashkent",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)

celery_app.conf.beat_schedule = {
    # Check overdue tasks every 15 minutes
    "check-overdue-tasks": {
        "task": "app.celery.tasks.deadline_check.check_overdue_tasks",
        "schedule": 60 * 15,  # every 15 min
    },
    # TASK_FLOW.md §10 — escalation pass; threshold + cadence are tunable.
    "check-escalations": {
        "task": "app.celery.tasks.escalation_check.check_escalations",
        "schedule": 60 * settings.ESCALATION_SCAN_INTERVAL_MIN,
    },
    # samaradorlik-hpj — effort-estimate slack watchdog + review-wizard re-nag.
    "estimate-watchdog": {
        "task": "app.celery.tasks.estimate_watchdog.check_estimate_slack",
        "schedule": 60 * settings.ESTIMATE_WATCHDOG_SCAN_INTERVAL_MIN,
    },
    # Dashboardga fayllar — Telegram-only reminders at 19:00 and 21:00 for
    # the concrete recurring 20:00 deadline. A 15-minute scan keeps delivery
    # close to the intended hour without overlapping workers.
    "dashboard-items-due": {
        "task": "app.celery.tasks.dashboard_items.notify_pending_dashboard_items",
        "schedule": 15 * 60,
    },
    # Send 48h deadline reminders — check every hour
    "send-48h-reminders": {
        "task": "app.celery.tasks.notifications.send_deadline_reminders",
        "schedule": 60 * 60,
        "kwargs": {"hours_before": 48},
    },
    # Send 24h deadline reminders — check every 30 min
    "send-24h-reminders": {
        "task": "app.celery.tasks.notifications.send_deadline_reminders",
        "schedule": 60 * 30,
        "kwargs": {"hours_before": 24},
    },
    # Send 2h deadline reminders — every 10 min; ±5-min window keeps ticks non-overlapping
    "send-2h-reminders": {
        "task": "app.celery.tasks.notifications.send_deadline_reminders",
        "schedule": 60 * 10,  # every 10 min
        "kwargs": {"hours_before": 2, "window_half_hours": 1 / 12},  # 5-min half-window
    },
    # Send 1h deadline reminders — every 10 min; ±5-min window
    "send-1h-reminders": {
        "task": "app.celery.tasks.notifications.send_deadline_reminders",
        "schedule": 60 * 10,  # every 10 min
        "kwargs": {"hours_before": 1, "window_half_hours": 1 / 12},  # 5-min half-window
    },
    # Send 30-min deadline reminders — every 5 min; ±2.5-min window
    "send-30m-reminders": {
        "task": "app.celery.tasks.notifications.send_deadline_reminders",
        "schedule": 60 * 5,  # every 5 min
        "kwargs": {"hours_before": 0.5, "window_half_hours": 1 / 24},  # 2.5-min half-window
    },
    # Kunlik yig'ma — ish kunlari 09:00 (Toshkent). `timezone` yuqorida
    # Asia/Tashkent, shuning uchun crontab mahalliy vaqtda ishlaydi.
    # Dam olish/bayram tekshiruvi taskning ichida (ish taqvimi bo'yicha).
    "send-daily-task-digest": {
        "task": "app.celery.tasks.daily_digest.send_daily_digest",
        "schedule": crontab(hour=9, minute=0),
    },
    # Muddati o'tgan topshiriqlar — rahbariyat uchun kunlik yig'ma ro'yxat,
    # ish kunlari 08:00 (Toshkent). Ilgari har bir eskalatsiya alohida xabar
    # bo'lib ketardi — sabab va batafsili `overdue_digest.py` da.
    "send-overdue-digest": {
        "task": "app.celery.tasks.overdue_digest.send_overdue_digest",
        "schedule": crontab(hour=8, minute=0),
    },
    # Weekly digest — Monday 09:00 Tashkent time
    "weekly-digest": {
        "task": "app.celery.tasks.notifications.send_weekly_digest",
        "schedule": crontab(hour=9, minute=0, day_of_week=1),
    },
    # TZ §4: materialize recurring tasks. Generation fires when an occurrence's
    # deadline passes, so the scan runs every 15 min — an hourly scan left the
    # next occurrence missing for up to an hour after the previous one expired.
    "generate-recurring-tasks": {
        "task": "app.celery.tasks.recurring.generate_recurring_tasks",
        "schedule": 60 * 15,
    },
    # Majlis reminders — sweep every 5 min for meetings starting within 2h that
    # still have an un-reminded participant. A periodic sweep over durable state
    # rather than a one-off ETA task: restarts and time changes both survive it.
    "send-majlis-reminders": {
        "task": "app.celery.tasks.majlis_reminders.send_majlis_reminders",
        "schedule": 60 * 5,
    },
    # Reap audio sessions stuck in status=recording (tab closed / network drop)
    "reap-stuck-audio-sessions": {
        "task": "app.celery.tasks.audio_reaper.reap_stuck_sessions",
        "schedule": 60,  # every 60 seconds
    },
}

# TZ §11: DB backup every 6 hours (00:00, 06:00, 12:00, 18:00 Tashkent).
# Gated behind BACKUP_ENABLED — see GUIDE.md "Database backups" section.
if settings.BACKUP_ENABLED:
    celery_app.conf.beat_schedule["db-backup-6h"] = {
        "task": "app.celery.tasks.backup.backup_database",
        "schedule": crontab(minute=0, hour="*/6"),
    }


# ---------------------------------------------------------------------------
# Event-loop lifecycle (see app.shared.celery.loop for the why)
# ---------------------------------------------------------------------------

@worker_process_init.connect
def _init_worker_loop(**_kwargs) -> None:
    """Drop any loop inherited from the parent when a prefork child starts."""
    reset_loop()


@worker_process_shutdown.connect
def _shutdown_worker_process_loop(**_kwargs) -> None:
    """Dispose the DB engine and close this child's loop cleanly."""
    shutdown_loop()


@worker_shutdown.connect
def _shutdown_worker_loop(**_kwargs) -> None:
    """Same cleanup for solo/threads pools, which have no per-process signal."""
    shutdown_loop()
