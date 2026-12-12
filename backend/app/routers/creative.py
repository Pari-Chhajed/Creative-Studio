"""Editable content rules and trend observations."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import rules
from ..ai.agents import DEFAULT_CONTENT_RULES, FIXED_RULES
from ..database import get_db
from ..models import Brand, TrendObservation

router = APIRouter(prefix="/api", tags=["creative-control"])


class RulesIn(BaseModel):
    text: str = Field(max_length=12000)


@router.get("/rules")
def get_rules(db: Session = Depends(get_db)):
    text, is_default = rules.get_global_rules(db)
    return {"text": text, "is_default": is_default, "default_text": DEFAULT_CONTENT_RULES,
            "fixed_rules": FIXED_RULES}  # shown read-only so you can see what cannot be changed


@router.put("/rules")
def put_rules(data: RulesIn, db: Session = Depends(get_db)):
    if not data.text.strip():
        rules.reset_global_rules(db)
    else:
        rules.set_global_rules(db, data.text.strip())
    return get_rules(db)


@router.delete("/rules")
def reset_rules(db: Session = Depends(get_db)):
    rules.reset_global_rules(db)
    return get_rules(db)


Kind = Literal["format", "audio", "hook", "visual", "competitor", "market", "other"]


class TrendIn(BaseModel):
    kind: Kind = "other"
    topic: str = Field(min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=3000)
    source_url: str | None = Field(default=None, max_length=1000)
    source_title: str | None = Field(default=None, max_length=300)
    observed_at: datetime | None = None
    confidence: Literal["low", "medium", "high"] = "low"

    @field_validator("topic")
    @classmethod
    def _t(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class TrendOut(TrendIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    observed_at: datetime
    origin: str
    created_at: datetime


def _brand(db: Session, bid: str) -> None:
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")


@router.get("/brands/{bid}/trends", response_model=list[TrendOut])
def list_trends(bid: str, db: Session = Depends(get_db)):
    _brand(db, bid)
    return list(db.scalars(select(TrendObservation).where(TrendObservation.brand_id == bid)
                           .order_by(TrendObservation.observed_at.desc()).limit(200)))


@router.post("/brands/{bid}/trends", response_model=TrendOut, status_code=201)
def add_trend(bid: str, data: TrendIn, db: Session = Depends(get_db)):
    _brand(db, bid)
    t = TrendObservation(brand_id=bid, origin="manual", **{**data.model_dump(), "observed_at": data.observed_at or datetime.now(timezone.utc)})
    db.add(t)
    db.commit()
    return t


@router.delete("/brands/{bid}/trends/{tid}", status_code=204)
def delete_trend(bid: str, tid: str, db: Session = Depends(get_db)):
    t = db.get(TrendObservation, tid)
    if not t or t.brand_id != bid:
        raise HTTPException(404, "Trend not found")
    db.delete(t)
    db.commit()
    return Response(status_code=204)
