from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..integrations import instagram as ig
from ..models import Brand, CalendarItem, PostMetric
from ..services import analytics as svc

router = APIRouter(prefix="/api", tags=["analytics"])
_N = Field(default=None, ge=0, le=10**12)


class MetricIn(BaseModel):
    views: int | None = _N
    reach: int | None = _N
    likes: int | None = _N
    comments: int | None = _N
    saves: int | None = _N
    shares: int | None = _N
    profile_visits: int | None = _N
    follows: int | None = _N
    note: str | None = Field(default=None, max_length=500)


class MetricOut(MetricIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    item_id: str
    source: str
    captured_at: datetime


def _item(db: Session, bid: str, iid: str) -> CalendarItem:
    it = db.get(CalendarItem, iid)
    if not it or it.brand_id != bid:
        raise HTTPException(404, "Calendar item not found")
    return it


@router.get("/brands/{bid}/analytics")
def analytics(bid: str, db: Session = Depends(get_db)):
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")
    return svc.summary(db, bid)


@router.post("/brands/{bid}/calendar/{iid}/metrics", response_model=MetricOut, status_code=201)
def add_metrics(bid: str, iid: str, d: MetricIn, db: Session = Depends(get_db)):
    try:
        return svc.add_snapshot(db, _item(db, bid, iid), "manual", d.model_dump(exclude={"note"}), d.note)
    except svc.AnalyticsError as e:
        raise HTTPException(422, str(e))


@router.get("/brands/{bid}/calendar/{iid}/metrics", response_model=list[MetricOut])
def list_metrics(bid: str, iid: str, db: Session = Depends(get_db)):
    _item(db, bid, iid)
    return list(db.scalars(select(PostMetric).where(PostMetric.item_id == iid).order_by(PostMetric.captured_at.desc())))


@router.post("/brands/{bid}/calendar/{iid}/metrics/fetch", response_model=MetricOut, status_code=201)
def fetch_from_instagram(bid: str, iid: str, db: Session = Depends(get_db)):
    it = _item(db, bid, iid)
    if not it.external_id:
        raise HTTPException(422, "This post was not published through the API, so Instagram numbers can't be fetched. Add them by hand.")
    try:
        vals = ig.InstagramClient().media_insights(it.external_id)
        return svc.add_snapshot(db, it, "instagram", vals, "Fetched from Instagram insights")
    except (ig.InstagramError, svc.AnalyticsError) as e:
        raise HTTPException(422, str(e))


@router.delete("/brands/{bid}/metrics/{mid}", status_code=204)
def delete_metric(bid: str, mid: str, db: Session = Depends(get_db)):
    m = db.get(PostMetric, mid)
    if not m or m.brand_id != bid:
        raise HTTPException(404, "Metric not found")
    db.delete(m); db.commit()
    return Response(status_code=204)
