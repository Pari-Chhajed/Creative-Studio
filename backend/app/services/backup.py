"""Versioned, provider-independent JSON export/import covering every table.

- Secrets are never part of the schema, so they can never be exported.
- Import is additive: rows whose primary key already exists are skipped, never overwritten.
- Asset *files* are not in the JSON (only metadata); copy the storage folder separately.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, inspect
from sqlalchemy.orm import Session

from ..models import (AppSetting, Artifact, Asset, Brand, BrandProfile, CalendarItem, KnowledgeItem, Product,
                      Handoff, PostMetric, PublishAttempt, RenderJob, RunStep, TrendObservation, WorkflowRun)
from ..schemas import BackupFile, ImportResult

SCHEMA_VERSION = 6
SUPPORTED = {1, 2, 3, 4, 5, 6}
# Parents before children so foreign keys are satisfied on import.
TABLES = [("brands", Brand), ("brand_profiles", BrandProfile), ("products", Product),
          ("knowledge_items", KnowledgeItem), ("assets", Asset), ("workflow_runs", WorkflowRun),
          ("run_steps", RunStep), ("artifacts", Artifact), ("calendar_items", CalendarItem),
          ("post_metrics", PostMetric), ("publish_attempts", PublishAttempt), ("handoffs", Handoff),
          ("trend_observations", TrendObservation), ("render_jobs", RenderJob), ("app_settings", AppSetting)]


class UnsupportedBackup(Exception):
    pass


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _pk(model) -> str:
    return inspect(model).primary_key[0].name


def _row_out(obj) -> dict:
    out = {}
    for col in inspect(type(obj)).columns:
        v = getattr(obj, col.key)
        out[col.key] = _aware(v).isoformat() if isinstance(v, datetime) else v
    return out


def export_data(db: Session) -> dict:
    data: dict = {"schema_version": SCHEMA_VERSION, "exported_at": datetime.now(timezone.utc).isoformat()}
    for name, model in TABLES:
        rows = db.query(model).all()
        rows.sort(key=lambda r: str(getattr(r, "created_at", "")))
        data[name] = [_row_out(r) for r in rows]
    return data


def _build(model, row: dict):
    cols = {c.key: c for c in inspect(model).columns}
    kwargs = {}
    for k, v in row.items():
        if k not in cols:
            continue  # unknown/future fields are ignored, never executed
        if isinstance(cols[k].type, DateTime) and isinstance(v, str):
            v = _aware(datetime.fromisoformat(v))
        kwargs[k] = v
    return model(**kwargs)


def import_data(db: Session, payload: BackupFile) -> ImportResult:
    if payload.schema_version not in SUPPORTED:
        raise UnsupportedBackup(
            f"Backup schema_version {payload.schema_version} is not supported (supported: {sorted(SUPPORTED)}).")
    by_table: dict[str, int] = {}
    skipped: list[str] = []
    ids: dict[str, set] = {name: {r[0] for r in db.query(getattr(model, _pk(model))).all()} for name, model in TABLES}
    try:
        for name, model in TABLES:
            pk = _pk(model)
            fks = [(c.key, next(iter(c.foreign_keys)).column.table.name, c.nullable) for c in inspect(model).columns if c.foreign_keys]
            count = 0
            for row in getattr(payload, name, []) or []:
                rid = row.get(pk)
                if not rid or rid in ids[name]:
                    skipped.append(str(rid))
                    continue
                drop = False
                for col, parent, nullable in fks:
                    if row.get(col) and row[col] not in ids.get(parent, set()):
                        if nullable:
                            row = {**row, col: None}  # optional link whose target is missing
                        else:
                            drop = True  # orphan: required parent is neither in the DB nor in this file
                if drop:
                    skipped.append(str(rid))
                    continue
                db.add(_build(model, row)); ids[name].add(rid); count += 1
            db.flush()
            by_table[name] = count
        db.commit()
    except Exception:
        db.rollback()  # all-or-nothing: a bad file leaves the database untouched
        raise
    return ImportResult(imported=sum(by_table.values()), skipped_existing=len(skipped), skipped_ids=skipped,
                        by_table=by_table)
