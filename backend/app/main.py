"""BankPulse FastAPI application entry point."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import BankSession, SyncLog, WoobConnection
from app.routers import bank, categories, dashboard, transactions, wealth, woob
from app.seed import seed_database
from app.services.enable_banking import EnableBankingClient, EnableBankingError
from app.services.sync_service import sync_all_accounts
from app.services.woob_service import sync_woob_connection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _scheduled_bank_sync(trigger: str = "scheduled") -> None:
    """Background sync job executed at most twice a day for Enable Banking + unattended Woob sessions."""
    db = SessionLocal()
    try:
        dsp2_sessions = [
            s for s in db.query(BankSession).all() if not s.session_id.startswith("woob:")
        ]
        if dsp2_sessions:
            logger.info("Starting %s DSP2 bank synchronization...", trigger)
            log = await sync_all_accounts(db, trigger=trigger)
            logger.info(
                "%s DSP2 sync completed: %d accounts, %d new transactions.",
                trigger.capitalize(),
                log.accounts_synced,
                log.transactions_added,
            )

        for conn in db.query(WoobConnection).all():
            try:
                res = await sync_woob_connection(db, conn, interactive=False)
                logger.info("Woob %s sync (%s): %s", trigger, conn.display_name, res.get("status"))
            except Exception as woob_exc:
                logger.warning("Woob %s sync failed (%s): %s", trigger, conn.display_name, woob_exc)
    except EnableBankingError as exc:
        logger.warning("%s sync skipped/failed (%s): %s", trigger.capitalize(), exc.code, exc.message)
    except Exception as exc:
        logger.exception("Unexpected error during %s sync: %s", trigger, exc)
    finally:
        db.close()


def _should_auto_sync_on_startup() -> bool:
    """Return True if an active DSP2 or Woob connection exists and last sync is >30m old."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        dsp2_sessions = [
            s for s in db.query(BankSession).all() if not s.session_id.startswith("woob:")
        ]
        has_active_dsp2 = EnableBankingClient().is_configured() and any(
            (s.valid_until if s.valid_until.tzinfo else s.valid_until.replace(tzinfo=timezone.utc)) > now
            for s in dsp2_sessions
        )
        has_woob = db.query(WoobConnection).count() > 0
        if not has_active_dsp2 and not has_woob:
            return False

        last_ok = (
            db.query(SyncLog)
            .filter(SyncLog.status == "success")
            .order_by(SyncLog.finished_at.desc())
            .first()
        )
        if last_ok and last_ok.finished_at:
            finished = (
                last_ok.finished_at
                if last_ok.finished_at.tzinfo
                else last_ok.finished_at.replace(tzinfo=timezone.utc)
            )
            if (now - finished) < timedelta(minutes=30):
                return False
        return True
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Initialize SQLite schema & seed default categories/rules
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    # Configure max 2 daily scheduled syncs
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    sync_slots = settings.parsed_sync_hours()
    for idx, (hour, minute) in enumerate(sync_slots, start=1):
        scheduler.add_job(
            _scheduled_bank_sync,
            CronTrigger(hour=hour, minute=minute, timezone=settings.timezone),
            id=f"dsp2_sync_{idx}",
            replace_existing=True,
        )
        logger.info("Scheduled daily sync #%d at %02d:%02d (%s)", idx, hour, minute, settings.timezone)

    if sync_slots:
        scheduler.start()

    startup_task = None
    if _should_auto_sync_on_startup():
        logger.info("Active connection detected on startup — triggering automatic background sync.")
        startup_task = asyncio.create_task(_scheduled_bank_sync(trigger="startup"))

    yield

    if startup_task and not startup_task.done():
        startup_task.cancel()
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="BankPulse — Finances Personnelles (DSP2 & Woob)",
    description="API locale de centralisation, synchronisation et catégorisation bancaire multi-banques et PEA.",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins = list(
    {
        settings.frontend_url.rstrip("/"),
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(EnableBankingError)
async def enable_banking_exception_handler(_request: Request, exc: EnableBankingError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


@app.get("/api/health", tags=["system"])
def health_check():
    return {"status": "ok", "mode": "read-only"}


app.include_router(bank.router)
app.include_router(dashboard.router)
app.include_router(transactions.router)
app.include_router(categories.router)
app.include_router(wealth.router)
app.include_router(woob.router)
