import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import get_settings
from .database import describe_url, engine
from .routers import ai, backup, brain, brands, calendar, analytics, creative, handoffs, publishing, reel

log = logging.getLogger("bgs")
settings = get_settings()

def _recover_interrupted_runs() -> None:
    """Runs left 'running' by a crash/restart can never finish by themselves: mark them resumable."""
    try:
        from sqlalchemy import update
        from .database import SessionLocal
        from .models import RenderJob, WorkflowRun
        with SessionLocal() as db:
            db.execute(update(WorkflowRun).where(WorkflowRun.status == "running").values(
                status="failed", error="Interrupted by a restart. Press Resume to continue."))
            db.execute(update(RenderJob).where(RenderJob.status.in_(["running", "queued"])).values(
                status="failed", error="Interrupted by a restart. Start the render again."))
            from .services import publishing
            publishing.recover_interrupted(db)
            db.commit()
    except Exception:  # tables may not exist before the first migration
        log.warning("Could not check for interrupted runs (has `alembic upgrade head` been run?)")


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.warning("Database: %s", describe_url(settings.database_url))
    _recover_interrupted_runs()
    yield


app = FastAPI(title="Brand Growth Studio API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.include_router(brands.router)
app.include_router(backup.router)
app.include_router(brain.router)
app.include_router(ai.router)
app.include_router(calendar.router)
app.include_router(creative.router)
app.include_router(reel.router)
app.include_router(handoffs.router)
app.include_router(publishing.router)
app.include_router(analytics.router)


@app.get("/health")
def health():
    """Liveness plus a real database round-trip."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": engine.dialect.name, "database_ok": db_ok}
