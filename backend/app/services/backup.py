"""Versioned, provider-independent JSON export/import covering every table.

- Secrets are never part of the schema, so they can never be exported.
- Import is additive: rows whose primary key already exists are skipped, never overwritten.
- Asset *files* are not in the JSON (only metadata); copy the storage folder separately.
"""
from datetime import datetime, timezone

from sqlalchemy import DateTime, inspect
from sqlalchemy.orm import Session

from ..models import Asset, Brand, BrandProfile, KnowledgeItem, Product
from ..schemas import BackupFile, ImportResult

SCHEMA_VERSION = 2
SUPPORTED = {1, 2}
# Parents before children so foreign keys are satisfied on import.
TABLES = [("brands", Brand), ("brand_profiles", BrandProfile), ("products", Product),
          ("knowledge_items", KnowledgeItem), ("assets", Asset)]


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
    valid_brands = {r[0] for r in db.query(Brand.id).all()}
    valid_products = {r[0] for r in db.query(Product.id).all()}
    try:
        for name, model in TABLES:
            pk = _pk(model)
            rows = getattr(payload, name, []) or []
            existing = {r[0] for r in db.query(getattr(model, pk)).all()}
            count = 0
            for row in rows:
                rid = row.get(pk)
                if not rid or rid in existing:
                    skipped.append(str(rid))
                    continue
                if name != "brands" and row.get("brand_id") not in valid_brands:
                    skipped.append(str(rid))  # orphan: its brand is neither in the DB nor in this file
                    continue
                if name == "assets" and row.get("product_id") and row["product_id"] not in valid_products:
                    row = {**row, "product_id": None}
                db.add(_build(model, row)); existing.add(rid); count += 1
                if name == "brands":
                    valid_brands.add(rid)
                if name == "products":
                    valid_products.add(rid)
            db.flush()
            by_table[name] = count
        db.commit()
    except Exception:
        db.rollback()  # all-or-nothing: a bad file leaves the database untouched
        raise
    return ImportResult(imported=sum(by_table.values()), skipped_existing=len(skipped), skipped_ids=skipped,
                        by_table=by_table)
