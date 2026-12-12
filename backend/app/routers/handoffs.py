from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Handoff
from ..schemas_brain import AssetOut
from ..services import handoffs as svc
from ..services.brain import BadUpload, NotFound
from ..storage import Storage, get_storage

router = APIRouter(prefix="/api", tags=["handoffs"])


class HandoffIn(BaseModel):
    tool_key: str
    purpose: str
    title: str | None = Field(default=None, max_length=200)
    artifact_id: str | None = None
    scene: int | None = None
    notes: str | None = Field(default=None, max_length=2000)
    brief: str | None = Field(default=None, max_length=20000)   # overrides the auto-built brief


class HandoffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    tool_key: str
    tool_name: str
    tool_url: str | None
    purpose: str
    title: str
    brief: str
    artifact_id: str | None
    status: str
    returned_asset_id: str | None
    created_at: datetime


def _get(db: Session, hid: str) -> Handoff:
    h = db.get(Handoff, hid)
    if not h:
        raise HTTPException(404, "Hand-off not found")
    return h


@router.get("/handoff-tools")
def tools():
    return svc.tools_info()


@router.get("/brands/{bid}/handoffs", response_model=list[HandoffOut])
def list_handoffs(bid: str, db: Session = Depends(get_db)):
    return svc.list_for(db, bid)


@router.post("/brands/{bid}/handoffs", response_model=HandoffOut, status_code=201)
def create_handoff(bid: str, d: HandoffIn, db: Session = Depends(get_db)):
    try:
        return svc.create(db, bid, d.tool_key, d.purpose, d.title or "", d.artifact_id, d.scene, d.notes, d.brief)
    except svc.HandoffError as e:
        raise HTTPException(404 if "Brand not found" in str(e) else 422, str(e))


@router.post("/handoffs/{hid}/return", response_model=AssetOut, status_code=201)
def return_result(hid: str, file: UploadFile = File(...), rights: Literal["owned", "licensed", "unknown"] = Form("unknown"),
                  license_note: str | None = Form(None), notes: str | None = Form(None),
                  db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    h = _get(db, hid)
    try:
        return svc.return_result(db, storage, h, file.filename or "result", file.file, get_settings().max_upload_bytes,
                                 rights, license_note, notes, None)
    except (svc.HandoffError, BadUpload) as e:
        raise HTTPException(422, str(e))
    except NotFound as e:
        raise HTTPException(404, str(e))


@router.post("/handoffs/{hid}/cancel", response_model=HandoffOut)
def cancel(hid: str, db: Session = Depends(get_db)):
    h = _get(db, hid)
    if h.status == "waiting":
        h.status = "cancelled"; db.commit()
    return h


@router.delete("/handoffs/{hid}", status_code=204)
def delete(hid: str, db: Session = Depends(get_db)):
    db.delete(_get(db, hid)); db.commit()
    return Response(status_code=204)
