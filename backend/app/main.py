import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import get_settings
from .database import describe_url, engine
from .routers import backup, brain, brands

log = logging.getLogger("bgs")
settings = get_settings()

@asynccontextmanager
async def lifespan(_: FastAPI):
    log.warning("Database: %s", describe_url(settings.database_url))
    yield


app = FastAPI(title="Brand Growth Studio API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.include_router(brands.router)
app.include_router(backup.router)
app.include_router(brain.router)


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
