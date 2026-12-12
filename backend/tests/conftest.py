import os

# Must be set before the app is imported: tests never touch the real database.
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.mock import MockProvider
from app.database import Base, get_db, get_session_factory
from app.routers.ai import provider_dep
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    app.dependency_overrides[get_session_factory] = lambda: Session
    app.dependency_overrides[provider_dep] = lambda: MockProvider()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _no_real_keys(monkeypatch):
    """Tests must never use real keys from backend/.env."""
    from app.config import get_settings
    s = get_settings()
    for k in ("gemini_api_key", "tavily_api_key", "brave_api_key", "elevenlabs_api_key", "elevenlabs_voice_id", "ig_user_id", "ig_access_token", "public_media_base_url"):
        monkeypatch.setattr(s, k, None)
