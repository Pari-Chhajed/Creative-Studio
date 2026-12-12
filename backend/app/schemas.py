from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="Other", min_length=1, max_length=100)
    website: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("name", "category")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("website", "description")
    @classmethod
    def _strip_optional(cls, v):
        return _clean(v)


class BrandUpdate(BaseModel):
    """Partial update: only fields that are sent are changed."""
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    website: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("name", "category")
    @classmethod
    def _strip_required(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("website", "description")
    @classmethod
    def _strip_optional(cls, v):
        return _clean(v)


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    category: str
    website: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


# ---- backup / portability ----
class BackupBrand(BaseModel):
    id: str = Field(min_length=36, max_length=36)
    name: str = Field(min_length=1, max_length=160)
    category: str = Field(default="Other", max_length=100)
    website: str | None = None
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class BackupFile(BaseModel):
    schema_version: int
    exported_at: datetime | None = None
    brands: list[BackupBrand] = []


class ImportResult(BaseModel):
    imported: int
    skipped_existing: int
    skipped_ids: list[str]
