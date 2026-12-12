"""Editable content rules + trend context that get injected into every agent prompt."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AppSetting, BrandProfile, TrendObservation
from .agents import DEFAULT_CONTENT_RULES

KEY = "content_rules"


def get_global_rules(db: Session) -> tuple[str, bool]:
    """Returns (text, is_default)."""
    row = db.get(AppSetting, KEY)
    text = (row.value or {}).get("text") if row else None
    return (text, False) if text and text.strip() else (DEFAULT_CONTENT_RULES, True)


def set_global_rules(db: Session, text: str) -> None:
    row = db.get(AppSetting, KEY)
    if row:
        row.value = {"text": text}
    else:
        db.add(AppSetting(key=KEY, value={"text": text}))
    db.commit()


def reset_global_rules(db: Session) -> None:
    row = db.get(AppSetting, KEY)
    if row:
        db.delete(row)
        db.commit()


def rules_for_brand(db: Session, brand_id: str) -> str:
    text, _ = get_global_rules(db)
    prof = db.get(BrandProfile, brand_id)
    if prof and (prof.creative_rules or "").strip():
        text += f"\n\nEXTRA RULES FOR THIS BRAND (editable):\n{prof.creative_rules.strip()}"
    return text


def trends_for_brand(db: Session, brand_id: str, days: int = 21, limit: int = 15) -> str:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(select(TrendObservation).where(TrendObservation.brand_id == brand_id, TrendObservation.observed_at >= since)
                      .order_by(TrendObservation.observed_at.desc()).limit(limit))
    lines = []
    for t in rows:
        d = t.observed_at.date().isoformat()
        src = f" (source: {t.source_url})" if t.source_url else " (no source)"
        lines.append(f"- [{d} | {t.kind} | confidence {t.confidence} | {t.origin}] {t.topic}: {(t.summary or '')[:300]}{src}")
    return "\n".join(lines)
