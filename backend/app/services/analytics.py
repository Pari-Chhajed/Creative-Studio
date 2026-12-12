"""Growth analytics: honest summaries of the numbers you actually have.

Rules: a missing number is 'not available', never 0; averages show how many posts they rest on; small samples are flagged.
Engagement rate = (likes + comments + saves + shares) / reach, only when reach is known.
"""
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import METRIC_FIELDS, CalendarItem, PostMetric

MIN_SAMPLE = 5
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class AnalyticsError(Exception):
    pass


def clean_values(raw: dict) -> dict[str, int]:
    vals = {}
    for k in METRIC_FIELDS:
        v = raw.get(k)
        if v is None or v == "":
            continue
        if isinstance(v, bool) or not isinstance(v, int) or v < 0 or v > 10**12:
            raise AnalyticsError(f"'{k}' must be a whole number from 0 up.")
        vals[k] = v
    return vals


def add_snapshot(db: Session, item: CalendarItem, source: str, raw: dict, note: str | None = None) -> PostMetric:
    if item.status != "published":
        raise AnalyticsError("Numbers can only be added to published posts.")
    vals = clean_values(raw)
    if not vals:
        raise AnalyticsError("Enter at least one number.")
    m = PostMetric(brand_id=item.brand_id, item_id=item.id, source=source, note=(note or "").strip()[:500] or None, **vals)
    db.add(m); db.commit()
    return m


def engagement_rate(m: dict) -> float | None:
    reach = m.get("reach")
    parts = [m.get(k) for k in ("likes", "comments", "saves", "shares") if m.get(k) is not None]
    if not reach or not parts:
        return None
    return round(sum(parts) / reach * 100, 2)


def _latest(db: Session, brand_id: str) -> dict[str, PostMetric]:
    out: dict[str, PostMetric] = {}
    for m in db.scalars(select(PostMetric).where(PostMetric.brand_id == brand_id).order_by(PostMetric.captured_at)):
        out[m.item_id] = m      # later snapshots overwrite earlier ones
    return out


def _avg(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def summary(db: Session, brand_id: str) -> dict:
    items = list(db.scalars(select(CalendarItem).where(CalendarItem.brand_id == brand_id, CalendarItem.status == "published")
                            .order_by(CalendarItem.published_at.desc())))
    latest = _latest(db, brand_id)
    posts = []
    for it in items:
        m = latest.get(it.id)
        vals = {k: getattr(m, k) for k in METRIC_FIELDS} if m else None
        posts.append({"item_id": it.id, "title": it.title, "content_type": it.content_type, "published_at": it.published_at,
                      "post_url": it.post_url, "can_fetch": bool(it.external_id), "snapshot_at": m.captured_at if m else None,
                      "source": m.source if m else None, "metrics": vals, "engagement_rate": engagement_rate(vals) if vals else None})
    measured = [p for p in posts if p["metrics"]]
    totals = {}
    for k in METRIC_FIELDS:
        have = [p["metrics"][k] for p in measured if p["metrics"].get(k) is not None]
        totals[k] = {"sum": sum(have) if have else None, "posts_with_data": len(have)}
    by_type: dict[str, list] = defaultdict(list)
    by_day: dict[int, list] = defaultdict(list)
    for p in measured:
        if p["engagement_rate"] is not None:
            by_type[p["content_type"]].append(p["engagement_rate"])
            if p["published_at"]:
                by_day[p["published_at"].weekday()].append(p["engagement_rate"])
    group = lambda d, name: [{"label": name(k), "posts": len(v), "avg_engagement_rate": _avg(v), "enough_data": len(v) >= MIN_SAMPLE}
                             for k, v in sorted(d.items())]
    notes = []
    if not items:
        notes.append("No published posts yet. Publish (or mark as published) a post, then add its numbers.")
    elif not measured:
        notes.append("Published posts have no numbers yet. Add them by hand or fetch them from Instagram.")
    if measured and len(measured) < MIN_SAMPLE:
        notes.append(f"Only {len(measured)} post(s) have numbers: treat comparisons as hints, not conclusions (need ~{MIN_SAMPLE}+ per group).")
    if measured and any(p["engagement_rate"] is None for p in measured):
        notes.append("Some posts lack reach, so their engagement rate is unavailable.")
    notes.append("Not available here: follower demographics, best-time-from-your-audience, competitor numbers.")
    top = sorted((p for p in posts if p["engagement_rate"] is not None), key=lambda p: -p["engagement_rate"])
    return {"posts": posts, "totals": totals, "by_type": group(by_type, str), "by_weekday": group(by_day, lambda d: WEEKDAYS[d]),
            "top": [p["item_id"] for p in top[:3]], "notes": notes, "min_sample": MIN_SAMPLE,
            "generated_at": datetime.now(timezone.utc)}


def digest(db: Session, brand_id: str) -> str:
    """Plain-text numbers for the Growth Analyst. Missing numbers are printed as n/a."""
    s = summary(db, brand_id)
    if not any(p["metrics"] for p in s["posts"]):
        raise AnalyticsError("There are no post numbers to analyse yet. Add numbers to at least one published post first.")
    f = lambda v: "n/a" if v is None else str(v)
    lines = [f"Posts with numbers (engagement rate = (likes+comments+saves+shares)/reach; n/a when reach is missing):"]
    for p in s["posts"]:
        if not p["metrics"]:
            continue
        m = p["metrics"]
        lines.append(f"- {p['title']} [{p['content_type']}, published {p['published_at']:%Y-%m-%d %a}, source {p['source']}]: "
                     + ", ".join(f"{k}={f(m[k])}" for k in METRIC_FIELDS) + f", engagement_rate={f(p['engagement_rate'])}%")
    lines.append("By type: " + "; ".join(f"{g['label']} n={g['posts']} avg_er={f(g['avg_engagement_rate'])}%" for g in s["by_type"]))
    lines.append("By weekday: " + "; ".join(f"{g['label']} n={g['posts']} avg_er={f(g['avg_engagement_rate'])}%" for g in s["by_weekday"]))
    lines += ["Data notes: " + " ".join(s["notes"])]
    return "\n".join(lines)[:8000]
