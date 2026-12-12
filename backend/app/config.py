"""Environment-driven settings. Secrets live in backend/.env (git-ignored) and never leave the server."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore",
                                      env_ignore_empty=True)  # `KEY=` left blank means "not set"

    # Postgres (local, Supabase session pooler, AWS RDS ...) in normal use.
    # The SQLite default exists only so the app starts with zero setup on a fresh checkout.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'brand_growth_studio.db').as_posix()}"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    backup_dir: Path = BACKEND_DIR / "backups"
    max_import_bytes: int = 20_000_000
    storage_dir: Path = BACKEND_DIR / "storage"
    max_upload_bytes: int = 300_000_000

    # AI. "auto" = Gemini when GEMINI_API_KEY is set, otherwise the clearly-labelled mock provider.
    ai_provider: str = "auto"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-flash-latest"
    ai_monthly_token_budget: int = 1_000_000
    ai_run_token_cap: int = 80_000

    # Reel Factory
    ffmpeg_path: str | None = None   # blank = bundled imageio-ffmpeg, then PATH
    font_path: str | None = None     # blank = auto-detect a system font for captions
    render_timeout_s: int = 900

    # Live web search for trend research (optional). Used instead of Gemini's Google Search quota.
    search_provider: str = "auto"          # auto | tavily | brave | gemini
    tavily_api_key: str | None = None
    brave_api_key: str | None = None

    # Voice engines (all optional)
    gemini_tts_model: str = "gemini-3.8-flash-tts"
    gemini_tts_voice: str = "Kore"
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id: str | None = None
    elevenlabs_model: str = "eleven_multilingual_v2"

    # Instagram (official Graph API). Tokens live ONLY in backend/.env, never in the database or the browser.
    ig_user_id: str | None = None
    ig_access_token: str | None = None
    ig_graph_base: str = "https://graph.facebook.com/v23.0"
    ig_upload_base: str = "https://rupload.facebook.com/ig-api-upload/v23.0"
    public_media_base_url: str | None = None   # set only after deployment: lets Instagram fetch the video by URL

    @field_validator("database_url")
    @classmethod
    def _normalise_url(cls, v: str) -> str:
        v = v.strip()
        # Supabase/Heroku style URLs -> explicit psycopg 3 driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://"):]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://"):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
