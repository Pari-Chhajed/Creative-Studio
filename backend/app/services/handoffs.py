"""Hand-offs: send a prepared task to an outside tool, then bring the result back into the studio.

The app never logs into those tools or scrapes them. It prepares a clear brief, you do the work there (with your own
account and plan), then upload the file here. Returned files are stored with rights=unknown unless you say otherwise,
plus a provenance note, because the terms of each tool decide what you may do with the result.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Artifact, Asset, Brand, Handoff
from ..storage import Storage
from .brain import BrainService

GUARDRAIL = ("IMPORTANT: the real product photo/video is the source of truth. Do not change the design, stone count, setting, "
             "proportions or finish of the product; AI visuals may only support it (backgrounds, hands, mood).")

# url = where to open the tool (the owner signs in with their own account). `terms` = licence reminder, not legal advice.
TOOLS: dict[str, dict] = {
    "veo": {"name": "Veo (Google Flow / Gemini)", "url": "https://labs.google/flow", "purposes": ["video_clip"],
            "terms": "AI video terms and plan limits apply. Check your plan before using clips in paid ads. Clips carry an invisible AI watermark."},
    "elevenlabs": {"name": "ElevenLabs", "url": "https://elevenlabs.io/app/speech-synthesis", "purposes": ["voiceover"],
                   "terms": "The free plan requires attribution and does not allow commercial use. Use a paid plan for ads. Never clone a real person's voice without written permission."},
    "capcut": {"name": "CapCut", "url": "https://www.capcut.com/editor", "purposes": ["edit", "captions"],
               "terms": "Check CapCut's commercial-use terms for templates, effects and music. Trending sounds are not licensed for brand ads."},
    "canva": {"name": "Canva", "url": "https://www.canva.com/", "purposes": ["design", "edit"],
              "terms": "Pro content has its own licence rules; check before commercial use."},
    "runway": {"name": "Runway", "url": "https://app.runwayml.com/", "purposes": ["video_clip", "edit"],
               "terms": "Check your plan's commercial-use terms."},
    "other": {"name": "Other tool", "url": None, "purposes": ["video_clip", "voiceover", "edit", "design", "captions", "music", "other"],
              "terms": "Check the tool's terms before commercial use."},
}
PURPOSES = ("video_clip", "voiceover", "edit", "design", "captions", "music", "other")


class HandoffError(Exception):
    pass


def tools_info() -> list[dict]:
    return [{"key": k, **v} for k, v in TOOLS.items()]


def build_brief(db: Session, brand_id: str, purpose: str, artifact_id: str | None, scene: int | None, extra: str | None) -> tuple[str, str | None]:
    """Make a ready-to-paste brief. Returns (brief, artifact_id)."""
    brand = db.get(Brand, brand_id)
    lines: list[str] = [f"Brand: {brand.name}" + (f" ({brand.category})" if brand.category else "")]
    art = None
    if artifact_id:
        art = db.get(Artifact, artifact_id)
        if not art or art.brand_id != brand_id:
            raise HandoffError("That saved script was not found for this brand.")
        c = art.content if isinstance(art.content, dict) else {}
        scenes = c.get("scenes") or []
        if purpose == "voiceover":
            text = c.get("voiceover") or " ".join(s.get("voiceover", "") for s in scenes if isinstance(s, dict)).strip()
            lines += ["", "VOICEOVER TEXT (read exactly as written; calm, warm, natural pace):", text or "(the script has no voiceover text yet)"]
        elif purpose in ("video_clip", "edit", "captions"):
            chosen = [s for s in scenes if isinstance(s, dict) and (scene is None or s.get("n") == scene)]
            if scene is not None and not chosen:
                raise HandoffError(f"Scene {scene} does not exist in that script.")
            lines += ["", f"SCRIPT: {art.title}", "Hooks: " + " | ".join(h for h in c.get("hooks", []) if h)]
            for s in chosen:
                lines.append(f"Scene {s.get('n')}: {s.get('shot', '')}. Camera: {s.get('camera', '')}. On-screen text: {s.get('on_screen_text', '')}. Voiceover: {s.get('voiceover', '')}")
            if purpose == "video_clip":
                lines += ["", "Format: vertical 9:16, 5-8 seconds per clip, no text or logos baked into the video.", GUARDRAIL]
            if purpose == "captions":
                lines += ["", "Task: add readable captions (large, high contrast, inside the safe area, Hindi or English as written)."]
    if extra and extra.strip():
        lines += ["", "NOTES FROM THE OWNER:", extra.strip()[:2000]]
    if purpose == "video_clip" and not art:
        lines += ["", "Format: vertical 9:16, 5-8 seconds.", GUARDRAIL]
    return "\n".join(lines), (art.id if art else None)


def create(db: Session, brand_id: str, tool_key: str, purpose: str, title: str, artifact_id: str | None, scene: int | None,
           extra: str | None, brief: str | None) -> Handoff:
    tool = TOOLS.get(tool_key)
    if not tool:
        raise HandoffError("Unknown tool.")
    if purpose not in PURPOSES:
        raise HandoffError("Unknown purpose.")
    if not db.get(Brand, brand_id):
        raise HandoffError("Brand not found.")
    built, aid = build_brief(db, brand_id, purpose, artifact_id, scene, extra)
    h = Handoff(brand_id=brand_id, tool_key=tool_key, tool_name=tool["name"], tool_url=tool["url"], purpose=purpose,
                title=(title or f"{tool['name']}: {purpose}").strip()[:200], brief=(brief or built).strip()[:20000], artifact_id=aid)
    db.add(h); db.commit()
    return h


def return_result(db: Session, storage: Storage, h: Handoff, filename: str, stream, max_bytes: int, rights: str,
                  license_note: str | None, notes: str | None, source_text: str | None) -> Asset:
    if h.status != "waiting":
        raise HandoffError(f"This hand-off is already {h.status}.")
    note = (f"Made in {h.tool_name} from hand-off '{h.title}'. " + (license_note or "")).strip()
    asset = BrainService(db, storage).upload(h.brand_id, filename, stream, max_bytes, rights=rights, license_note=note,
                                             notes=notes, product_id=None, license_source=f"{h.tool_name} (hand-off)",
                                             permitted_use=(source_text or None))
    h.status = "returned"; h.returned_asset_id = asset.id
    db.commit()
    return asset


def list_for(db: Session, brand_id: str) -> list[Handoff]:
    return list(db.scalars(select(Handoff).where(Handoff.brand_id == brand_id).order_by(Handoff.created_at.desc()).limit(100)))
