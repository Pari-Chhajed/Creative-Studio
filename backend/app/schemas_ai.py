from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RunCreate(BaseModel):
    workflow_key: str
    input: dict[str, str] = Field(default_factory=dict)


class StepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    idx: int
    key: str
    kind: str
    agent: str
    status: str
    prompt: str | None
    output: Any | None
    decision: Any | None
    tokens_in: int
    tokens_out: int
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    workflow_key: str
    title: str
    status: str
    provider: str
    outcome: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class RunDetail(RunOut):
    input: dict
    steps: list[StepOut]


class Decision(BaseModel):
    action: Literal["approve", "reject", "revise"]
    choice: int | None = None
    note: str | None = Field(default=None, max_length=1000)


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    run_id: str | None
    kind: str
    title: str
    content: Any
    created_at: datetime


class CalendarIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content_type: Literal["reel", "post", "carousel", "story"] = "reel"
    status: Literal["draft", "approved", "scheduled", "published"] = "draft"   # approved/published only via the Publishing Centre
    scheduled_for: datetime | None = None
    caption: str | None = Field(default=None, max_length=5000)
    hashtags: list[str] = Field(default_factory=list, max_length=30)
    notes: str | None = Field(default=None, max_length=5000)
    media_asset_id: str | None = None

    @field_validator("title")
    @classmethod
    def _t(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("hashtags")
    @classmethod
    def _h(cls, v):
        return [x.strip()[:60] for x in v if x and x.strip()]


class CalendarOut(CalendarIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    artifact_id: str | None
    platform: str
    approved_at: datetime | None
    published_at: datetime | None
    post_url: str | None
    external_id: str | None = None
    created_at: datetime
    updated_at: datetime
