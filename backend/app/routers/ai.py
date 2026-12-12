from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import engine
from ..ai.agents import ACTIVE, AGENTS
from ..ai.providers import AIProvider, ProviderError, get_provider
from ..ai.workflows import WORKFLOWS
from ..config import get_settings
from ..database import get_db, get_session_factory
from ..models import Artifact, Brand, CalendarItem, Product, RunStep, WorkflowRun
from ..schemas_ai import ArtifactOut, Decision, RunCreate, RunDetail, RunOut

router = APIRouter(prefix="/api", tags=["ai"])


def provider_dep() -> AIProvider:
    try:
        return get_provider()
    except ProviderError as e:
        raise HTTPException(503, str(e))


@router.get("/ai/status")
def ai_status(db: Session = Depends(get_db)):
    s = get_settings()
    try:
        p = get_provider()
        info = {"provider": p.name, "mock": p.is_mock, "model": getattr(p, "model", None), "error": None}
    except ProviderError as e:
        info = {"provider": None, "mock": False, "model": None, "error": str(e)}
    from ..ai.websearch import get_search_client
    sc = get_search_client()
    return {**info, "web_search": sc.name if sc else ("gemini-google-search (needs billing)" if info.get("provider") == "gemini" else None),
            "tokens_used_this_month": engine.month_tokens(db), "monthly_token_budget": s.ai_monthly_token_budget,
            "run_token_cap": s.ai_run_token_cap,
            "note": ("Mock provider: outputs are placeholders. Add GEMINI_API_KEY to backend/.env for real AI." if info["mock"]
                     else "Free-tier Gemini prompts may be used by Google to improve products; avoid private customer data.")}


@router.get("/agents")
def agents():
    return [{"key": a.key, "name": a.name, "role": a.role, "active": a.key in ACTIVE,
             "workflows": [w.key for w in WORKFLOWS.values() if a.key in w.agents]} for a in AGENTS.values()]


@router.get("/workflows")
def workflows():
    return [{"key": w.key, "title": w.title, "description": w.description, "agents": w.agents,
             "fields": [f.__dict__ for f in w.fields]} for w in WORKFLOWS.values()]


def _clean_input(wf, brand_id: str, raw: dict, db: Session) -> dict:
    out: dict = {}
    for f in wf.fields:
        v = (raw.get(f.key, f.default) if f.type == "checkbox" else (raw.get(f.key) or f.default or "")).strip()
        if not v:
            if f.required:
                raise HTTPException(422, f"'{f.label}' is required.")
            continue
        if len(v) > f.max_len:
            raise HTTPException(422, f"'{f.label}' is too long (max {f.max_len}).")
        if f.type == "checkbox":
            v = "true" if v.lower() in ("true", "1", "on", "yes") else ""
            if not v:
                continue
        if f.type == "number" and not v.lstrip("-").isdigit():
            raise HTTPException(422, f"'{f.label}' must be a number.")
        if f.type == "product":
            prod = db.get(Product, v)
            if not prod or prod.brand_id != brand_id:
                raise HTTPException(422, "Selected product does not belong to this brand.")
            out["_product"] = (f"{prod.name}" + (f" ({prod.price_text})" if prod.price_text else "")
                               + (f" - {prod.description}" if prod.description else "")
                               + (f" | features: {', '.join(prod.features)}" if prod.features else "")
                               + (f" | RESTRICTIONS: {prod.restrictions}" if prod.restrictions else ""))
        out[f.key] = v
    try:
        wf.validate(out)
        wf.prepare(db, brand_id, out)
    except (ValueError, KeyError) as e:
        raise HTTPException(422, str(e) or "Invalid input.")
    return out


@router.post("/brands/{bid}/runs", response_model=RunOut, status_code=201)
def start_run(bid: str, data: RunCreate, bg: BackgroundTasks, db: Session = Depends(get_db),
              provider: AIProvider = Depends(provider_dep), sf=Depends(get_session_factory)):
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")
    wf = WORKFLOWS.get(data.workflow_key)
    if not wf:
        raise HTTPException(404, "Unknown workflow")
    inp = _clean_input(wf, bid, data.input, db)
    first = next((v for k, v in inp.items() if not k.startswith("_") and v != "true"), "")
    run = WorkflowRun(brand_id=bid, workflow_key=wf.key, title=f"{wf.title}: {first[:80]}", status="queued", input=inp,
                      provider=provider.name)
    db.add(run); db.commit()
    engine.claim(db, run.id, ("queued",))
    bg.add_task(engine.advance, sf, run.id, provider)
    db.refresh(run)
    return run


@router.get("/brands/{bid}/runs", response_model=list[RunOut])
def list_runs(bid: str, db: Session = Depends(get_db)):
    if not db.get(Brand, bid):
        raise HTTPException(404, "Brand not found")
    return list(db.scalars(select(WorkflowRun).where(WorkflowRun.brand_id == bid).order_by(WorkflowRun.created_at.desc()).limit(50)))


def _run(db: Session, rid: str) -> WorkflowRun:
    run = db.get(WorkflowRun, rid)
    if not run:
        raise HTTPException(404, "Run not found")
    return run


@router.get("/runs/{rid}", response_model=RunDetail)
def get_run(rid: str, db: Session = Depends(get_db)):
    return _run(db, rid)


@router.post("/runs/{rid}/steps/{sid}/decision", response_model=RunOut)
def decide(rid: str, sid: str, d: Decision, bg: BackgroundTasks, db: Session = Depends(get_db),
           provider: AIProvider = Depends(provider_dep), sf=Depends(get_session_factory)):
    run = _run(db, rid)
    step = db.get(RunStep, sid)
    if not step or step.run_id != rid or step.kind != "approval":
        raise HTTPException(404, "Approval step not found")
    if step.status != "waiting_approval" or run.status != "waiting_approval":
        raise HTTPException(409, "This approval was already answered.")
    opts = (step.output or {}).get("options") or []
    choice = d.choice
    if d.action == "revise":
        if not (step.output or {}).get("allow_revise"):
            raise HTTPException(422, "No more revision rounds are available for this step.")
        if not (d.note or "").strip():
            raise HTTPException(422, "Tell the team what to change (a short note is required).")
        if choice is not None and not 0 <= choice < len(opts):
            raise HTTPException(422, "Invalid option.")
    if d.action == "approve" and (step.output or {}).get("allow_choice"):
        if choice is None or not 0 <= choice < len(opts):
            raise HTTPException(422, "Choose one of the options.")
    step.decision = {"action": d.action, "choice": choice, "note": d.note, "at": datetime.now(timezone.utc).isoformat()}
    step.status, step.finished_at = "done", datetime.now(timezone.utc)
    db.commit()
    if engine.claim(db, rid, ("waiting_approval",)):
        bg.add_task(engine.advance, sf, rid, provider)
    db.refresh(run)
    return run


@router.post("/runs/{rid}/resume", response_model=RunOut)
def resume(rid: str, bg: BackgroundTasks, db: Session = Depends(get_db),
           provider: AIProvider = Depends(provider_dep), sf=Depends(get_session_factory)):
    run = _run(db, rid)
    if run.status != "failed":
        raise HTTPException(409, "Only failed runs can be resumed.")
    for st in list(run.steps):  # drop the failed attempt; the workflow recreates it
        if st.status in ("failed", "running"):
            db.delete(st)
    db.commit()
    if engine.claim(db, rid, ("failed",)):
        bg.add_task(engine.advance, sf, rid, provider)
    db.refresh(run)
    return run


@router.post("/runs/{rid}/cancel", response_model=RunOut)
def cancel(rid: str, db: Session = Depends(get_db)):
    run = _run(db, rid)
    if run.status == "completed":
        raise HTTPException(409, "Run is already completed.")
    run.status = "cancelled"
    db.commit()
    return run


@router.delete("/runs/{rid}", status_code=204)
def delete_run(rid: str, db: Session = Depends(get_db)):
    run = _run(db, rid)
    if run.status in ("running",):
        raise HTTPException(409, "Cancel the run before deleting it.")
    db.delete(run); db.commit()
    return Response(status_code=204)


@router.get("/brands/{bid}/artifacts", response_model=list[ArtifactOut])
def list_artifacts(bid: str, kind: str | None = None, db: Session = Depends(get_db)):
    q = select(Artifact).where(Artifact.brand_id == bid)
    if kind:
        q = q.where(Artifact.kind == kind)
    return list(db.scalars(q.order_by(Artifact.created_at.desc()).limit(100)))


@router.delete("/brands/{bid}/artifacts/{aid}", status_code=204)
def delete_artifact(bid: str, aid: str, db: Session = Depends(get_db)):
    a = db.get(Artifact, aid)
    if not a or a.brand_id != bid:
        raise HTTPException(404, "Artifact not found")
    db.delete(a); db.commit()
    return Response(status_code=204)


@router.post("/brands/{bid}/artifacts/{aid}/to-calendar", status_code=201)
def artifact_to_calendar(bid: str, aid: str, db: Session = Depends(get_db)):
    a = db.get(Artifact, aid)
    if not a or a.brand_id != bid:
        raise HTTPException(404, "Artifact not found")
    if a.kind != "script":
        raise HTTPException(422, "Only scripts can be added to the calendar.")
    sc = (a.content or {}).get("script") or {}
    item = CalendarItem(brand_id=bid, artifact_id=a.id, title=a.title.replace("Script: ", "", 1)[:200], content_type="reel",
                        status="draft", caption=sc.get("caption"), hashtags=[str(h) for h in (sc.get("hashtags") or [])][:30],
                        notes="From approved script")
    db.add(item); db.commit()
    return {"id": item.id}
