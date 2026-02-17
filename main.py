import logging
import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import analytics, appointments, chat, conversations, leads, profile

logger = logging.getLogger(__name__)

app = FastAPI(
    title="RealtyFlow AI",
    description="AI-powered real estate sales agent with RAG",
    version="1.0.0",
)

# Prevent accidental double-start in a single process (reload, multiple imports, etc.)
_email_monitor_started = False
_email_monitor_lock = threading.Lock()

def _is_true(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes"}


def _resolve_cors_origins() -> list[str]:
    """
    Resolve CORS origins from env:
    - FRONTEND_ORIGINS: comma-separated origins
    - ENVIRONMENT/environment: defaults to development
    """
    raw = (os.getenv("FRONTEND_ORIGINS") or "").strip()
    if raw:
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        if origins:
            return origins

    env = (os.getenv("ENVIRONMENT") or os.getenv("environment") or "development").strip().lower()
    if env in {"development", "dev", "local"}:
        return ["*"]

    # Conservative production default.
    return ["https://realtyflow-ai-flow.lovable.app"]


cors_origins = _resolve_cors_origins()
# Accept Lovable hosted preview domains by default to avoid brittle per-preview CORS failures.
cors_origin_regex = (
    (os.getenv("FRONTEND_ORIGIN_REGEX") or "").strip()
    or r"^https://([a-z0-9-]+\.)?(lovable\.app|lovableproject\.com)$"
)

# CORS policy
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    # Wildcard origins + credentials breaks browser CORS. We don't use cookies here.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@app.on_event("startup")
async def create_tables_event() -> None:
    """
    Temporary safety net: create tables on startup so newly-added models
    (like AgentProfile) don't require a manual migration step to start.
    """
    env = (os.getenv("ENVIRONMENT") or os.getenv("environment") or "development").strip().lower()
    default_auto_create = "true" if env in {"development", "dev", "local"} else "false"
    auto_create_tables = _is_true(os.getenv("AUTO_CREATE_TABLES", default_auto_create))
    if not auto_create_tables:
        logger.info("DB auto-create tables skipped (AUTO_CREATE_TABLES=false).")
        return

    try:
        from backend.database.connection import engine
        from backend.database.connection import Base
        from backend.database import models  # noqa: F401  Ensures models register with Base

        Base.metadata.create_all(bind=engine)
        logger.info("DB tables ensured (create_all).")
    except Exception as e:
        logger.error("Failed creating DB tables on startup: %s", e, exc_info=True)


@app.on_event("startup")
async def startup_event():
    """Start lead monitor in a background thread when FastAPI starts."""
    print("=" * 70)
    print("FASTAPI STARTUP EVENT TRIGGERED")
    print("=" * 70)
    logger.info("FASTAPI STARTUP EVENT TRIGGERED")

    enable_monitoring = os.getenv("ENABLE_EMAIL_MONITORING", "true").strip().lower() == "true"
    if not enable_monitoring:
        print("Email monitoring is DISABLED (ENABLE_EMAIL_MONITORING=false)")
        print("=" * 70)
        logger.warning("Email monitoring disabled via ENABLE_EMAIL_MONITORING=false")
        return

    # Show whether critical env vars are present (do not print secrets).
    logger.info("GMAIL_READ_MODE=%s", os.getenv("GMAIL_READ_MODE"))
    logger.info("GMAIL_ADDRESS env present: %s", bool((os.getenv("GMAIL_ADDRESS") or "").strip()))
    logger.info("GMAIL_APP_PASSWORD env present: %s", bool((os.getenv("GMAIL_APP_PASSWORD") or "").strip()))
    try:
        from backend.config import get_settings

        settings = get_settings()
        logger.info("GMAIL_ADDRESS settings present: %s", bool((getattr(settings, "GMAIL_ADDRESS", "") or "").strip()))
        logger.info("GMAIL_APP_PASSWORD settings present: %s", bool((getattr(settings, "GMAIL_APP_PASSWORD", "") or "").strip()))
    except Exception as e:
        logger.warning("Could not load settings for Gmail diagnostics: %s", e)
    logger.info("RESEND_API_KEY present: %s", bool((os.getenv("RESEND_API_KEY") or "").strip()))
    logger.info("RESEND_FROM_EMAIL present: %s", bool((os.getenv("RESEND_FROM_EMAIL") or "").strip()))

    global _email_monitor_started
    with _email_monitor_lock:
        if _email_monitor_started:
            logger.info("Email monitoring already started; skipping duplicate startup")
            return
        _email_monitor_started = True

    print("Email monitoring is ENABLED")
    logger.info("Email monitoring is ENABLED")

    def run_email_monitor() -> None:
        try:
            print("Starting lead monitor thread...")
            logger.info("Starting lead monitor thread...")

            # Uses IMAP+SMTP or Gmail API depending on env configuration.
            from backend.services.lead_monitor import monitor_forever
            from backend.config import get_settings

            settings = get_settings()
            interval = int(getattr(settings, "GMAIL_POLL_INTERVAL", 60))
            logger.info("Lead monitor polling interval: %s seconds", interval)

            monitor_forever(poll_interval=interval)
        except Exception as e:
            print(f"EMAIL MONITOR ERROR: {e}")
            logger.error("Email monitor failed: %s", e, exc_info=True)

    monitor_thread = threading.Thread(
        target=run_email_monitor,
        daemon=True,
        name="EmailMonitorThread",
    )
    monitor_thread.start()

    print("Email monitor thread started successfully")
    print("=" * 70)
    logger.info("Email monitor thread started in background")


# Core dashboard routers expected by frontend clients.
app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(leads.router, prefix="/api", tags=["leads"])
app.include_router(analytics.router, prefix="/api", tags=["analytics"])
app.include_router(appointments.router, prefix="/api", tags=["appointments"])
app.include_router(conversations.router, prefix="/api", tags=["conversations"])
app.include_router(profile.router, prefix="/api", tags=["profile"])

# Backwards-compatible aliases (some frontends call without `/api` prefix).
app.include_router(chat.router, tags=["chat"])
app.include_router(leads.router, tags=["leads"])
app.include_router(analytics.router, tags=["analytics"])
app.include_router(appointments.router, tags=["appointments"])
app.include_router(conversations.router, tags=["conversations"])
app.include_router(profile.router, tags=["profile"])

# Optional feature routers are loaded defensively so missing third-party
# integrations do not block startup of core dashboard APIs.
try:
    from backend.api.routes import follow_ups

    app.include_router(follow_ups.router, prefix="/api", tags=["follow_ups"])
    app.include_router(follow_ups.router, tags=["follow_ups"])
except Exception as err:
    logger.warning("Skipping follow_ups router: %s", err)

try:
    from backend.api.routes import properties

    app.include_router(properties.router, prefix="/api", tags=["properties"])
    app.include_router(properties.router, tags=["properties"])
except Exception as err:
    logger.warning("Skipping properties router: %s", err)


@app.get("/")
async def root():
    """Simple root route used by deployment checks and quick sanity tests."""
    return {"message": "RealtyFlow AI is running!"}


@app.get("/health")
async def health():
    """Liveness endpoint used by monitoring and local test scripts."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
