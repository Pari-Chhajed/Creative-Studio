"""Publishing workflow: preflight -> explicit Approve -> publish (API) or mark as published (manual).

Nothing is ever published without the owner pressing Approve, and any change to an approved post sends it back to draft.
"""
import threading
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..integrations import instagram as ig
from ..media import ffmpeg as ff
from ..models import Asset, CalendarItem, PublishAttempt
from ..storage import Storage

CAPTION_MAX, HASHTAG_MAX, REEL_MAX_S, REEL_MAX_BYTES = 2200, 30, 90, 300_000_000
CONTENT_FIELDS = ("title", "content_type", "scheduled_for", "caption", "hashtags", "media_asset_id")
_lock = threading.Lock()


class PublishError(Exception):
    pass


def full_caption(it: CalendarItem) -> str:
    tags = " ".join(h if h.startswith("#") else f"#{h}" for h in (it.hashtags or []))
    return "\n\n".join(x for x in ((it.caption or "").strip(), tags) if x)


def preflight(db: Session, storage: Storage, it: CalendarItem) -> dict:
    """Returns {"ok", "problems": [blocking], "warnings": [...], "api_ready": bool}."""
    problems, warnings = [], []
    cap = full_caption(it)
    if not (it.caption or "").strip():
        problems.append("Write a caption.")
    if len(cap) > CAPTION_MAX:
        problems.append(f"Caption plus hashtags is {len(cap)} characters; Instagram allows {CAPTION_MAX}.")
    if len(it.hashtags or []) > HASHTAG_MAX:
        problems.append(f"Instagram allows at most {HASHTAG_MAX} hashtags.")
    elif len(it.hashtags or []) > 10:
        warnings.append("More than ~10 hashtags rarely helps; a few relevant ones usually work better.")
    api_ok = it.content_type == "reel"
    if not it.media_asset_id:
        problems.append("Attach the finished video (pick a rendered reel or an uploaded video).")
    else:
        a = db.get(Asset, it.media_asset_id)
        if not a or a.brand_id != it.brand_id:
            problems.append("The attached media no longer exists.")
        else:
            if a.rights == "unknown":
                problems.append("The rights of this media are 'unknown'. Set them in Brand Brain (owned / licensed / permitted) before publishing.")
            if it.content_type == "reel":
                if a.mime_type != "video/mp4":
                    problems.append("Reels must be an MP4 video.")
                if a.size_bytes > REEL_MAX_BYTES:
                    problems.append("The video is larger than 300 MB.")
                try:
                    p = ff.probe(storage.path(a.storage_key))
                    if p.duration and p.duration > REEL_MAX_S:
                        problems.append(f"The reel is {p.duration:.0f}s; the API allows up to {REEL_MAX_S}s.")
                    if p.width and p.height and p.height < p.width:
                        warnings.append("The video is not vertical (9:16); it will look small as a Reel.")
                except Exception:
                    warnings.append("Could not check the video's length/shape (FFmpeg unavailable).")
    if not api_ok:
        warnings.append("Only Reels can be posted by the API from this computer. Publish this one manually, then use 'Mark as published'.")
    return {"ok": not problems, "problems": problems, "warnings": warnings, "api_ready": api_ok and ig.configured()}


def approve(db: Session, storage: Storage, it: CalendarItem) -> CalendarItem:
    if it.status == "published":
        raise PublishError("Already published.")
    pf = preflight(db, storage, it)
    if not pf["ok"]:
        raise PublishError("Fix first: " + " ".join(pf["problems"]))
    it.status, it.approved_at = "approved", datetime.now(timezone.utc)
    db.commit()
    return it


def unapprove(db: Session, it: CalendarItem) -> CalendarItem:
    if it.status == "published":
        raise PublishError("Already published.")
    it.status, it.approved_at = "draft", None
    db.commit()
    return it


def start_attempt(db: Session, storage: Storage, it: CalendarItem) -> PublishAttempt:
    if it.status != "approved" or not it.approved_at:
        raise PublishError("Approve the post first. Nothing is published without your approval.")
    if it.content_type != "reel":
        raise PublishError("Only Reels can be posted by the API from this computer. Publish manually and mark it as published.")
    pf = preflight(db, storage, it)
    if not pf["ok"]:
        raise PublishError("Fix first: " + " ".join(pf["problems"]))
    if not ig.configured():
        raise PublishError("Instagram is not connected. Add IG_USER_ID and IG_ACCESS_TOKEN to backend/.env.")
    with _lock:
        running = db.scalar(select(PublishAttempt).where(PublishAttempt.item_id == it.id, PublishAttempt.status == "running"))
        if running:
            raise PublishError("A publish attempt is already running for this post.")
        att = PublishAttempt(brand_id=it.brand_id, item_id=it.id, method="api", status="running")
        db.add(att); db.commit()
    return att


def run_attempt(session_factory, attempt_id: str, storage: Storage, client_factory=ig.InstagramClient) -> None:
    with session_factory() as db:
        att = db.get(PublishAttempt, attempt_id)
        it = db.get(CalendarItem, att.item_id)
        try:
            asset = db.get(Asset, it.media_asset_id)
            media_id, link = client_factory().publish_reel(storage.path(asset.storage_key), full_caption(it))
            it.status, it.published_at, it.post_url, it.external_id = "published", datetime.now(timezone.utc), link, media_id
            att.status, att.detail = "success", f"Instagram media id {media_id}"
        except (ig.InstagramError, OSError) as e:
            att.status, att.detail = "failed", str(e)[:1000]
        except Exception:
            att.status, att.detail = "failed", "Unexpected error while publishing. Check the account before retrying."
        att.finished_at = datetime.now(timezone.utc)
        db.commit()


def mark_published(db: Session, it: CalendarItem, url: str | None) -> CalendarItem:
    if it.status == "published":
        raise PublishError("Already published.")
    if it.status != "approved":
        raise PublishError("Approve the post first.")
    if url and not url.lower().startswith(("https://", "http://")):
        raise PublishError("The post link must start with https://")
    it.status, it.published_at, it.post_url = "published", datetime.now(timezone.utc), (url or None)
    db.add(PublishAttempt(brand_id=it.brand_id, item_id=it.id, method="manual", status="success", detail="Marked as published by the owner",
                          finished_at=datetime.now(timezone.utc)))
    db.commit()
    return it


def recover_interrupted(db: Session) -> None:
    db.execute(update(PublishAttempt).where(PublishAttempt.status == "running").values(
        status="failed", detail="Interrupted by a restart. Check the Instagram account before retrying (it may have been posted)."))
