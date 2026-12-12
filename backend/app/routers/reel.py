from datetime import datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db, get_session_factory
from ..media import ffmpeg as ff
from ..models import Artifact, Brand, RenderJob
from ..schemas_brain import AssetOut
from ..services import render, voiceover
from ..storage import Storage, get_storage

router = APIRouter(prefix="/api", tags=["reel-factory"])


class RenderIn(BaseModel):
    kind: str
    title: str | None = Field(default=None, max_length=200)
    params: dict[str, Any] = Field(default_factory=dict)


class RenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    kind: str
    title: str
    status: str
    params: dict
    output_asset_id: str | None
    warnings: list
    error: str | None
    log_tail: str | None
    created_at: datetime
    finished_at: datetime | None


class VoiceIn(BaseModel):
    text: str = Field(max_length=3000)
    title: str | None = Field(default=None, max_length=80)
    engine: str = "windows"


def _brand(db: Session, bid: str) -> None:
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")


@router.get("/reel/status")
def reel_status():
    try:
        exe = ff.find_ffmpeg()
        ok, err = True, None
    except ff.FFmpegMissing as e:
        exe, ok, err = None, False, str(e)
    return {"ffmpeg": ok, "ffmpeg_error": err, "font": bool(render.find_font()), "draft_voiceover": voiceover.available(), "voice_engines": voiceover.engines(),
            "kinds": list(render.KINDS)}


@router.post("/brands/{bid}/renders", response_model=RenderOut, status_code=201)
def start_render(bid: str, data: RenderIn, bg: BackgroundTasks, db: Session = Depends(get_db),
                 storage: Storage = Depends(get_storage), sf=Depends(get_session_factory)):
    _brand(db, bid)
    try:
        job = render.create_job(db, storage, bid, data.kind, data.title, data.params)
    except render.UserError as e:
        raise HTTPException(422, str(e))
    except ValidationError as e:
        raise HTTPException(422, "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()))
    except ff.FFmpegMissing as e:
        raise HTTPException(503, str(e))
    bg.add_task(render.run_job, sf, job.id, storage)
    return job


@router.get("/brands/{bid}/renders", response_model=list[RenderOut])
def list_renders(bid: str, db: Session = Depends(get_db)):
    _brand(db, bid)
    return list(db.scalars(select(RenderJob).where(RenderJob.brand_id == bid).order_by(RenderJob.created_at.desc()).limit(50)))


@router.get("/renders/{rid}", response_model=RenderOut)
def get_render(rid: str, db: Session = Depends(get_db)):
    job = db.get(RenderJob, rid)
    if not job:
        raise HTTPException(404, "Render not found")
    return job


@router.delete("/renders/{rid}", status_code=204)
def delete_render(rid: str, db: Session = Depends(get_db)):
    job = db.get(RenderJob, rid)
    if not job:
        raise HTTPException(404, "Render not found")
    if job.status == "running":
        raise HTTPException(409, "This render is running; wait for it to finish.")
    db.delete(job)  # the rendered video stays in the media library; delete it there if you no longer need it
    db.commit()
    return Response(status_code=204)


@router.post("/brands/{bid}/voiceover", response_model=AssetOut, status_code=201)
def draft_voiceover(bid: str, data: VoiceIn, db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    _brand(db, bid)
    try:
        return voiceover.make_voiceover(db, storage, bid, data.text, data.title, data.engine)
    except render.UserError as e:
        raise HTTPException(422, str(e))


@router.get("/brands/{bid}/artifacts/{aid}/srt", response_class=PlainTextResponse)
def script_srt(bid: str, aid: str, seconds_each: float = 3.0, db: Session = Depends(get_db)):
    a = db.get(Artifact, aid)
    if not a or a.brand_id != bid or a.kind != "script":
        raise HTTPException(404, "Script not found")
    if not 0.5 <= seconds_each <= 10:
        raise HTTPException(422, "seconds_each must be between 0.5 and 10.")
    try:
        text = render.srt_from_script((a.content or {}).get("script") or {}, seconds_each)
    except render.UserError as e:
        raise HTTPException(422, str(e))
    return PlainTextResponse(text, headers={"Content-Disposition": 'attachment; filename="subtitles.srt"'})
