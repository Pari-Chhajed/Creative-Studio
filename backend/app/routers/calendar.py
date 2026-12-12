from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Brand, CalendarItem
from ..schemas_ai import CalendarIn, CalendarOut

router = APIRouter(prefix="/api/brands/{bid}/calendar", tags=["calendar"])


def _brand(db: Session, bid: str) -> None:
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")


def _item(db: Session, bid: str, iid: str) -> CalendarItem:
    it = db.get(CalendarItem, iid)
    if not it or it.brand_id != bid:
        raise HTTPException(404, "Calendar item not found")
    return it


@router.get("", response_model=list[CalendarOut])
def list_items(bid: str, start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db)):
    _brand(db, bid)
    q = select(CalendarItem).where(CalendarItem.brand_id == bid)
    if start:
        q = q.where(CalendarItem.scheduled_for >= start)
    if end:
        q = q.where(CalendarItem.scheduled_for < end)
    # undated drafts sort last
    return list(db.scalars(q.order_by(CalendarItem.scheduled_for.is_(None), CalendarItem.scheduled_for, CalendarItem.created_at)))


@router.post("", response_model=CalendarOut, status_code=201)
def create_item(bid: str, data: CalendarIn, db: Session = Depends(get_db)):
    _brand(db, bid)
    _check_schedulable(data)
    it = CalendarItem(brand_id=bid, **data.model_dump())
    db.add(it); db.commit()
    return it


@router.put("/{iid}", response_model=CalendarOut)
def update_item(bid: str, iid: str, data: CalendarIn, db: Session = Depends(get_db)):
    it = _item(db, bid, iid)
    _check_schedulable(data)
    for k, v in data.model_dump().items():
        setattr(it, k, v)
    db.commit()
    return it


@router.delete("/{iid}", status_code=204)
def delete_item(bid: str, iid: str, db: Session = Depends(get_db)):
    db.delete(_item(db, bid, iid)); db.commit()
    return Response(status_code=204)


def _check_schedulable(d: CalendarIn) -> None:
    if d.status in ("scheduled", "published") and not d.scheduled_for:
        raise HTTPException(422, "Scheduled or published items need a date.")
