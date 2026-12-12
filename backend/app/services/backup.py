"""Versioned, provider-independent JSON export/import.

Secrets are never part of the schema, so they can never be exported.
Import is additive: records whose UUID already exists are skipped, never overwritten.
"""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Brand
from ..repositories import BrandRepository
from ..schemas import BackupFile, ImportResult

SCHEMA_VERSION = 1


class UnsupportedBackup(Exception):
    pass


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def export_data(db: Session) -> dict:
    brands = BrandRepository(db).list_all()
    return {
        "schema_version": SCHEMA_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "brands": [
            {
                "id": b.id, "name": b.name, "category": b.category, "website": b.website,
                "description": b.description,
                "created_at": _aware(b.created_at).isoformat(),
                "updated_at": _aware(b.updated_at).isoformat(),
            }
            for b in sorted(brands, key=lambda x: x.created_at)
        ],
    }


def import_data(db: Session, payload: BackupFile) -> ImportResult:
    if payload.schema_version != SCHEMA_VERSION:
        raise UnsupportedBackup(
            f"Backup schema_version {payload.schema_version} is not supported (expected {SCHEMA_VERSION})."
        )
    repo = BrandRepository(db)
    ids = [b.id for b in payload.brands]
    existing = repo.existing_ids(ids)
    imported, skipped = 0, []
    seen: set[str] = set()
    for b in payload.brands:
        if b.id in existing or b.id in seen:
            skipped.append(b.id)
            continue
        seen.add(b.id)
        repo.add(Brand(
            id=b.id, name=b.name, category=b.category, website=b.website, description=b.description,
            created_at=_aware(b.created_at), updated_at=_aware(b.updated_at),
        ))
        imported += 1
    repo.commit()
    return ImportResult(imported=imported, skipped_existing=len(skipped), skipped_ids=skipped)
