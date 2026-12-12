from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db, get_session_factory
from ..integrations import instagram as ig
from ..models import CalendarItem, PublishAttempt
from ..schemas_ai import CalendarOut
from ..services import publishing as svc
from ..storage import Storage, get_storage

router = APIRouter(prefix="/api", tags=["publishing"])


class AttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    item_id: str
    method: str
    status: str
    detail: str | None
    created_at: datetime
    finished_at: datetime | None


class MarkIn(BaseModel):
    post_url: str | None = Field(default=None, max_length=1000)


def _item(db: Session, bid: str, iid: str) -> CalendarItem:
    it = db.get(CalendarItem, iid)
    if not it or it.brand_id != bid:
        raise HTTPException(404, "Calendar item not found")
    return it


def _wrap(fn, *a):
    try:
        return fn(*a)
    except svc.PublishError as e:
        raise HTTPException(422, str(e))


@router.get("/instagram/status")
def status():
    return {"configured": ig.configured(), "verified_against_live_account": False,
            "note": "Uses Meta's official API for Reels only. Not yet tested against a live account; manual publishing is always available."}


@router.post("/instagram/test")
def test_connection():
    try:
        return {"ok": True, "account": ig.InstagramClient().check()}
    except ig.InstagramError as e:
        raise HTTPException(422, str(e))


@router.get("/brands/{bid}/calendar/{iid}/preflight")
def preflight(bid: str, iid: str, db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    return svc.preflight(db, storage, _item(db, bid, iid))


@router.post("/brands/{bid}/calendar/{iid}/approve", response_model=CalendarOut)
def approve(bid: str, iid: str, db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    return _wrap(svc.approve, db, storage, _item(db, bid, iid))


@router.post("/brands/{bid}/calendar/{iid}/unapprove", response_model=CalendarOut)
def unapprove(bid: str, iid: str, db: Session = Depends(get_db)):
    return _wrap(svc.unapprove, db, _item(db, bid, iid))


@router.post("/brands/{bid}/calendar/{iid}/publish", response_model=AttemptOut, status_code=202)
def publish(bid: str, iid: str, bg: BackgroundTasks, db: Session = Depends(get_db), storage: Storage = Depends(get_storage),
            sf=Depends(get_session_factory)):
    att = _wrap(svc.start_attempt, db, storage, _item(db, bid, iid))
    bg.add_task(svc.run_attempt, sf, att.id, storage)
    return att


@router.post("/brands/{bid}/calendar/{iid}/mark-published", response_model=CalendarOut)
def mark_published(bid: str, iid: str, d: MarkIn, db: Session = Depends(get_db)):
    return _wrap(svc.mark_published, db, _item(db, bid, iid), d.post_url)


@router.get("/brands/{bid}/calendar/{iid}/attempts", response_model=list[AttemptOut])
def attempts(bid: str, iid: str, db: Session = Depends(get_db)):
    _item(db, bid, iid)
    return list(db.scalars(select(PublishAttempt).where(PublishAttempt.item_id == iid).order_by(PublishAttempt.created_at.desc())))
