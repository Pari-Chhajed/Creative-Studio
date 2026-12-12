"""Runs workflows step by step, persisting everything so a run can be inspected, resumed or audited."""
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Artifact, CalendarItem, RunStep, TrendObservation, WorkflowRun, utcnow
from ..services.brain import BrainService
from .agents import system_prompt
from .rules import rules_for_brand, trends_for_brand
from .providers import AIProvider, ProviderError, parse_json
from .workflows import WORKFLOWS, StepSpec

log = logging.getLogger("bgs.engine")


class BudgetExceeded(Exception):
    pass


def claim(db: Session, run_id: str, from_statuses: tuple[str, ...]) -> bool:
    """Atomically move a run to 'running' so two workers can never advance it at once."""
    res = db.execute(update(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.status.in_(from_statuses))
                     .values(status="running", error=None))
    db.commit()
    return res.rowcount == 1


def month_tokens(db: Session) -> int:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    q = select(func.coalesce(func.sum(RunStep.tokens_in + RunStep.tokens_out), 0)).where(RunStep.started_at >= start)
    return int(db.scalar(q) or 0)


def run_tokens(db: Session, run_id: str) -> int:
    """Tokens used since the owner's last decision. Human-driven revising never trips the cap; only runaway automatic loops do."""
    last = db.scalar(select(func.max(RunStep.idx)).where(RunStep.run_id == run_id, RunStep.kind == "approval", RunStep.status == "done"))
    q = select(func.coalesce(func.sum(RunStep.tokens_in + RunStep.tokens_out), 0)).where(RunStep.run_id == run_id)
    if last is not None:
        q = q.where(RunStep.idx > last)
    return int(db.scalar(q) or 0)


def advance(session_factory, run_id: str, provider: AIProvider) -> None:
    """Executes steps until the run needs a human, finishes, or fails. Safe to call from a background task."""
    with session_factory() as db:
        try:
            _advance(db, run_id, provider)
        except Exception as exc:  # last-resort guard: never leave a run stuck in 'running'
            log.exception("run %s crashed", run_id)
            db.rollback()
            run = db.get(WorkflowRun, run_id)
            if run and run.status == "running":
                run.status, run.error = "failed", f"Unexpected error: {type(exc).__name__}: {exc}"[:500]
                db.commit()


def _advance(db: Session, run_id: str, provider: AIProvider) -> None:
    s = get_settings()
    while True:
        db.expire_all()
        run = db.get(WorkflowRun, run_id)
        if not run or run.status != "running":
            return  # cancelled or claimed elsewhere
        wf = WORKFLOWS[run.workflow_key]
        steps = list(run.steps)
        if any(st.status == "waiting_approval" for st in steps):  # never stack a second approval
            run.status = "waiting_approval"; db.commit()
            return
        try:
            spec = wf.next(run.input, steps)
        except Exception as exc:
            return _fail(db, run, None, f"Workflow could not continue: {exc}")
        if spec is None:
            return _complete(db, run, wf, steps)
        step = RunStep(run_id=run.id, idx=len(steps), key=spec.key, kind=spec.kind, agent=spec.agent, started_at=utcnow())
        db.add(step)
        if spec.kind == "approval":
            step.status, step.output = "waiting_approval", spec.approval
            run.status = "waiting_approval"
            db.commit()
            return
        step.status, step.prompt = "running", spec.prompt
        db.commit()
        try:
            if run_tokens(db, run.id) >= s.ai_run_token_cap:
                raise BudgetExceeded(f"This automatic stretch used its token cap ({s.ai_run_token_cap}) without your input. Raise AI_RUN_TOKEN_CAP to continue.")
            if month_tokens(db) >= s.ai_monthly_token_budget:
                raise BudgetExceeded(f"Monthly token budget reached ({s.ai_monthly_token_budget}). Raise AI_MONTHLY_TOKEN_BUDGET to continue.")
            system = system_prompt(spec.agent, BrainService(db).context_text(run.brand_id), rules_for_brand(db, run.brand_id),
                                   trends_for_brand(db, run.brand_id))
            data, tin, tout = _call(provider, spec, system)
        except (ProviderError, BudgetExceeded, ValueError) as exc:
            return _fail(db, run, step, str(exc))
        step.output, step.tokens_in, step.tokens_out = data, tin, tout
        step.status, step.finished_at = "done", utcnow()
        db.commit()


def _call(provider: AIProvider, spec: StepSpec, system: str):
    res = provider.generate(spec.task, system, spec.prompt, json_mode=True, search=spec.search)
    tin, tout = res.tokens_in, res.tokens_out

    def parsed(r):
        data = parse_json(r.text)
        if r.sources:
            data["_sources"] = r.sources  # grounded web sources, kept with the output for transparency
        return data
    try:
        return parsed(res), tin, tout
    except ValueError:  # one repair attempt
        fix = provider.generate(spec.task, system, spec.prompt + "\n\nYour previous reply was not valid JSON. "
                                "Reply again with ONLY the JSON object.", json_mode=True, search=spec.search)
        tin, tout = tin + fix.tokens_in, tout + fix.tokens_out
        try:
            return parsed(fix), tin, tout
        except ValueError:
            raise ValueError("The AI did not return valid JSON twice in a row. Press Resume to try again.")


def _fail(db: Session, run: WorkflowRun, step: RunStep | None, message: str) -> None:
    if step is not None:
        step.status, step.error, step.finished_at = "failed", message, utcnow()
    run.status, run.error = "failed", message[:1000]
    db.commit()


def _complete(db: Session, run: WorkflowRun, wf, steps) -> None:
    try:
        result = wf.finish(run.input, steps)
    except Exception as exc:
        return _fail(db, run, None, f"Could not save results: {exc}")
    made = []
    for a in result["artifacts"]:
        art = Artifact(brand_id=run.brand_id, run_id=run.id, kind=a["kind"], title=a["title"], content=a["content"])
        db.add(art); made.append(art)
    for it in result["calendar"]:
        ci = _calendar_from_plan(run, it)
        if ci:
            db.add(ci)
    for t in result.get("trends", []):
        obs = _trend_from_obs(run, t)
        if obs:
            db.add(obs)
    run.status, run.outcome = "completed", result["outcome"]
    db.commit()


def _calendar_from_plan(run: WorkflowRun, it: dict) -> CalendarItem | None:
    try:
        when = datetime.fromisoformat(str(it.get("date")))
    except ValueError:
        when = None
    if when and when.tzinfo is None:
        when = when.replace(hour=18, tzinfo=timezone.utc)
    ctype = it.get("content_type") if it.get("content_type") in ("reel", "post", "carousel", "story") else "post"
    title = str(it.get("title") or "").strip()[:200]
    if not title:
        return None
    tags = [str(t)[:60] for t in (it.get("hashtags") or []) if str(t).strip()][:30]
    return CalendarItem(brand_id=run.brand_id, title=title, content_type=ctype, status="draft", scheduled_for=when,
                        caption=(it.get("caption_draft") or None), hashtags=tags, notes=(it.get("idea") or None))


def _trend_from_obs(run: WorkflowRun, o: dict) -> TrendObservation | None:
    topic = str(o.get("topic") or "").strip()[:200]
    if not topic:
        return None
    try:
        when = datetime.fromisoformat(str(o.get("observed_on")))
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    except ValueError:
        when = utcnow()
    srcs = o.get("_sources") or []
    url = str(o.get("source_url") or "").strip() or (srcs[0]["uri"] if srcs else None)
    kind = o.get("kind") if o.get("kind") in ("format", "audio", "hook", "visual", "competitor", "market") else "other"
    conf = o.get("confidence") if o.get("confidence") in ("low", "medium", "high") else "low"
    return TrendObservation(brand_id=run.brand_id, kind=kind, topic=topic, summary=(str(o.get("summary") or "")[:2000] or None),
                            source_url=(url[:1000] if url else None), source_title=(srcs[0]["title"][:300] if srcs else None),
                            observed_at=when, confidence=conf,
                            origin=o.get("_origin") if o.get("_origin") in ("ai_search", "ai_organised") else "ai_search")
