from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    APP_NAME: str = "Hokimiyat Samaradorlik Tizimi"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://hokimiyat:hokimiyat_secret@postgres:5432/hokimiyat"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://:redis_secret@redis:6379/0"
    CELERY_BROKER_URL: str = "redis://:redis_secret@redis:6379/1"
    REDIS_CACHE_TTL: int = 60  # seconds

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "kafka:29092"
    KAFKA_CONSUMER_GROUP: str = "hokimiyat-api"

    # Auth / JWT
    SECRET_KEY: str = "changeme_in_production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    MOBILE_REFRESH_TOKEN_EXPIRE_DAYS: int = 90
    BOOTSTRAP_TOKEN_EXPIRE_MINUTES: int = 5  # short-lived, only for first-login 2FA setup
    PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES: int = 10  # post-login, scoped to /auth/change-password only

    # Security
    MAX_LOGIN_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    SESSION_EXPIRE_HOURS: int = 8  # web session

    # MinIO / S3
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minio_secret"
    MINIO_SECURE: bool = False
    MINIO_BUCKET: str = "hokimiyat-files"
    MINIO_BACKUP_BUCKET: str = "backups"
    MINIO_AUDIO_BUCKET: str = "audio-chunks"

    # Backup (TZ §11: every 6h, 30 daily + 12 weekly retention)
    # Disabled by default — flip BACKUP_ENABLED=true in .env to turn on.
    BACKUP_ENABLED: bool = False
    BACKUP_RETENTION_DAILY: int = 30
    BACKUP_RETENTION_WEEKLY: int = 12

    # Firebase (Push)
    FCM_SERVER_KEY: str = ""
    # Either an absolute filepath to the service-account JSON *or* its raw
    # JSON content. Leave empty for local/dev; firebase-admin only initializes
    # when populated. Default points at the container-mounted secrets dir.
    FIREBASE_CREDENTIALS_JSON: str = "/app/secrets/firebase-adminsdk.json"
    # Custom push sound filename (must match a file bundled in the mobile app).
    # Must include extension for APNs; Android uses stem only (res/raw lookup).
    # Swap requires a mobile rebuild + bumping Android channel IDs if the
    # per-channel sound is changed (Android caches sound at channel creation).
    PUSH_SOUND_FILENAME: str = "mixkit.wav"

    # Email
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@hokimiyat.uz"

    # SMS
    SMS_GATEWAY_URL: str = ""
    SMS_GATEWAY_TOKEN: str = ""

    # Task defaults
    DEFAULT_DEADLINE_DAYS: int = 3
    URGENT_TASK_DEADLINE_HOURS: int = 24
    WORKLOAD_WARNING_THRESHOLD: int = 4  # max in-progress tasks

    # Score weights
    SCORE_ON_TIME: int = 10
    SCORE_LATE_1_3: int = -5
    SCORE_LATE_3_7: int = -15
    SCORE_LATE_7_PLUS: int = -30
    # TASK_FLOW.md §13: cancelled tracked as negative or neutral. Default
    # neutral (0) — still records ScoreHistory row for audit.
    SCORE_CANCELLED: int = 0

    # Notifications
    WEEKLY_DIGEST_DAY: int = 0   # Monday
    WEEKLY_DIGEST_HOUR: int = 9  # 09:00
    DEADLINE_REMINDER_48H: bool = True
    DEADLINE_REMINDER_24H: bool = True

    # TASK_FLOW.md §10 escalation engine.
    # Hours past a task's deadline before the escalation pass adds the
    # ESCALATED flag. Independent from the 15-min DELAYED scan: a task is
    # DELAYED immediately at deadline, ESCALATED only after this grace window.
    ESCALATION_THRESHOLD_HOURS: int = 24
    # Active ESCALATED flags across a user's tasks needed to trigger the
    # repeat-offender assignment lock. Counts only currently-active flags
    # so a user's tasks completing un-escalates them organically.
    ESCALATION_REPEAT_LIMIT: int = 3
    # How often the escalation_check celery beat task runs, in minutes.
    ESCALATION_SCAN_INTERVAL_MIN: int = 30

    # samaradorlik-hpj — effort-estimate watchdog.
    # Grace hours kept in hand before the estimate stops fitting the remaining
    # time. slack = (deadline - now) - estimate_upper_bound; warn at
    # slack <= WATCHDOG_SLACK_BUFFER_HOURS. 0 = warn exactly when the estimate
    # would consume every remaining hour. Raise it to nag earlier.
    WATCHDOG_SLACK_BUFFER_HOURS: float = 0
    # How often estimate_watchdog runs, in minutes.
    ESTIMATE_WATCHDOG_SCAN_INTERVAL_MIN: int = 60
    # Hours between re-nags to an executor who has not completed the review
    # wizard. Default daily.
    WIZARD_RENAG_INTERVAL_HOURS: int = 24

    # STT provider — "gemini" (default) or "whisper" (fallback)
    # Flip STT_PROVIDER=whisper to revert to faster-whisper without code change.
    STT_PROVIDER: str = "gemini"

    # Language code for STT (both Gemini and faster-whisper).  "uz" prevents
    # Whisper auto-detect from defaulting to Russian/Turkish for Uzbek speech.
    STT_LANGUAGE: str = "uz"

    # Backwards-compat alias — old env var WHISPER_LANGUAGE is still honoured
    # via the STT_LANGUAGE field (they share the same semantic meaning).
    WHISPER_LANGUAGE: str = "uz"  # kept for workers that still read this directly

    # Gemini STT / AI
    GEMINI_API_KEY: str = ""
    # gemini-2.0-flash is fast + cheap; override with gemini-2.5-pro for higher accuracy.
    GEMINI_STT_MODEL: str = "gemini-2.0-flash"

    # Gemini batch STT (projects-lvbo / projects-shcy)
    # When True the PATCH /sessions/{id}/end endpoint publishes to
    # audio.session.finalize (new finalize-worker path) instead of
    # ai.analysis.requests (legacy stt-worker path).
    GEMINI_BATCH_ENABLED: bool = True
    # Model used by gemini_client.transcribe_meeting — override with
    # gemini-2.0-flash for lower cost in dev/staging.
    GEMINI_BATCH_MODEL: str = "gemini-2.5-pro"
    # Fallback model tried ONCE after GEMINI_BATCH_MODEL's retries are exhausted
    # and still return an empty transcript (bd samaradorlik-2v5). gemini-2.5-pro
    # deterministically re-returns empty for genuinely near-silent audio, but a
    # different model occasionally succeeds where -pro gives up — cheap
    # last-resort check before marking the session ERROR.
    GEMINI_BATCH_FALLBACK_MODEL: str = "gemini-2.5-flash"

    # Task response relevance analysis (samaradorlik-6fo). Gemini scores a
    # submitted TaskResponse against its task context; below RELEVANCE_THRESHOLD
    # the verdict is "irrelevant" → raises a flag + notifies the executor.
    RELEVANCE_THRESHOLD: int = 50
    # Per-file cap for multimodal analysis; larger files are skipped and noted
    # in the reasoning rather than uploaded.
    RESPONSE_ANALYSIS_MAX_FILE_MB: int = 20

    # Grace period (seconds) before WS heartbeat drop auto-finalizes a session.
    MEETING_GRACE_SECONDS: int = 120

    # Session-end STT: when True, the final transcript is produced by a single
    # Gemini call on the full merged session audio (ffmpeg-concatenated WebM).
    # Per-chunk STT is then live-preview only (or fully disabled via
    # STT_PARTIALS_ENABLED=false). When False the final transcript is the
    # concatenation of partial-chunk transcripts (legacy behaviour).
    STT_FULL_FILE_AT_END: bool = True

    # When False the per-chunk STT consumer skips transcription entirely (no
    # partial transcripts, no live preview). Use with STT_FULL_FILE_AT_END=True
    # to cut Gemini cost roughly in half on long sessions.
    STT_PARTIALS_ENABLED: bool = True

    # Inline byte ceiling for Gemini's inline audio path. Above this we upload
    # via the Files API. Gemini's documented cap is 20 MB; leave 1 MB headroom.
    GEMINI_INLINE_AUDIO_MAX_BYTES: int = 19 * 1024 * 1024

    # Server-side ceiling for a single voice-task / VO recording upload. The
    # browser caps recording at 5 min (MAX_RECORDING_SECONDS), but that is UX
    # only — the endpoint accepts whatever a client posts. 5 min of Opus is
    # ~1 MB; 8 MB leaves room for higher-bitrate codecs (mp4/aac) while still
    # rejecting the runaway uploads that overflow Gemini's output budget.
    VOICE_UPLOAD_MAX_BYTES: int = 8 * 1024 * 1024

    # Pre-flight silence check (bd samaradorlik-2v5): ffmpeg silencedetect noise
    # floor and minimum silence-ratio before a session is short-circuited to
    # ERROR/audio_silent WITHOUT ever calling Gemini. Avoids burning 5 retried
    # API calls on recordings that are silent by construction (e.g. muted mic).
    AUDIO_SILENCE_NOISE_DB: str = "-30dB"
    AUDIO_SILENCE_MIN_DURATION: float = 0.5
    AUDIO_SILENCE_RATIO_THRESHOLD: float = 0.8

    # ------------------------------------------------------------------
    # Yandex Cloud — ovozli yordamchi (SpeechKit STT/TTS + YandexGPT).
    # Faqat dashboarddagi "AI tahlil" tugmasi shu provayderdan foydalanadi;
    # ovozdan topshiriq yaratish yo'li Gemini da qoladi. Kalit bo'lmasa
    # barcha voice funksiyalari None qaytaradi va UI tugmani yashiradi.
    # ------------------------------------------------------------------
    YANDEX_API_KEY: str = ""
    YANDEX_FOLDER_ID: str = ""
    YANDEX_TTS_VOICE: str = "nigora"
    YANDEX_GPT_MODEL: str = "yandexgpt/latest"
    YANDEX_VOICE_LANG: str = "uz-UZ"
    # SpeechKit v1 ba'zi lokalarni qo'llamaydi — birinchi urinish 4xx bersa
    # shu til bilan bir marta qayta uriniladi (bo'sh qoldirilsa — urinilmaydi).
    YANDEX_STT_FALLBACK_LANG: str = "ru-RU"
    # SpeechKit v1 recognize hard limit — undan kattasi kesiladi.
    YANDEX_STT_MAX_BYTES: int = 1_000_000
    # ~0.1s LPCM 16 kHz mono = 3200 bayt. Undan qisqasi shovqin, STT ga bermaymiz.
    YANDEX_STT_MIN_BYTES: int = 3200
    # tts:synthesize matn uzunligi chegarasi.
    YANDEX_TTS_MAX_CHARS: int = 4900

    # AI analysis worker
    ANTHROPIC_API_KEY: str = ""
    AI_MODEL: str = "claude-3-5-haiku-20241022"  # cheap + fast; override in .env for opus/sonnet
    # Dashboard Excel reports call the LLM rarely (once per upload) but need
    # stronger reasoning than transcript triage. Empty → falls back to AI_MODEL.
    DATA_REPORT_AI_MODEL: str = ""

    # LLM provider — "local" (llama-server) or "claude" (Anthropic API).
    # Mirrors the STT_PROVIDER pattern.  Flip LLM_PROVIDER=claude to revert
    # to Claude without touching code.
    LLM_PROVIDER: str = "claude"

    # llama-server settings (used when LLM_PROVIDER=local)
    # Path to the GGUF model file inside the container (or host if running bare).
    # Default: Qwen2.5-7B-Instruct Q4_K_M — strong multilingual + Uzbek reasoning.
    LLAMA_MODEL_PATH: str = "/models/Qwen2.5-7B-Instruct-Q4_K_M.gguf"
    # Base URL of the llama-server OpenAI-compatible API.
    LLAMA_SERVER_URL: str = "http://localhost:8080"
    # GPU layers to offload. 28 fits ~5.5GB VRAM on RTX 3050 6GB for Q4_K_M 7B.
    # Set to 0 to run fully on CPU.
    LLAMA_NGL: int = 28

    # projects-bhvq: human review gate.
    # When True the task-agent-worker writes AiTaskCandidate rows instead of
    # live Task rows. Reviewer must approve via POST /audio/candidates/{id}/approve.
    # Set AI_TASK_REVIEW_MODE=false to revert to auto-create (original behaviour).
    AI_TASK_REVIEW_MODE: bool = True

    # Telegram account linking (samaradorlik-47k).
    # TELEGRAM_BOT_TOKEN is consumed only by the long-poll bot worker; the API
    # needs just the username to build t.me/<bot>?start=<token> deeplinks.
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = ""
    # getUpdates long-poll timeout, seconds.
    TELEGRAM_POLL_TIMEOUT: int = 30
    # Public HTTPS origin of the web app, used as the Telegram Mini App URL.
    # Telegram refuses to open a `web_app` button on a non-HTTPS or
    # non-resolvable host, so when this is empty the bot simply omits the
    # "open in app" buttons instead of rendering ones that fail on tap.
    TELEGRAM_MINIAPP_URL: str = "https://kotibiyat.uz"
    # Max age of a Mini App `initData` payload accepted by /telegram/miniapp/auth.
    TELEGRAM_INITDATA_MAX_AGE_SEC: int = 86400

    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    # Matches any pinggy ephemeral subdomain (free + pro tiers):
    #   https://<sub>.pinggy.link  ·  https://<sub>.run.pinggy-free.link
    #   https://<sub>.a.pinggy.link  · http variants for local curl probes
    CORS_ORIGIN_REGEX: str = (
        r"^https?://xn--nv8h.uz$"
    )


settings = Settings()
