import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..schemas import BackupFile, ImportResult
from ..services import backup

router = APIRouter(prefix="/api/backup", tags=["backup"])


@router.get("/export")
def export_backup(db: Session = Depends(get_db)):
    return backup.export_data(db)


@router.post("/import", response_model=ImportResult)
async def import_backup(request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    if len(body) > get_settings().max_import_bytes:
        raise HTTPException(413, "Backup file is too large.")
    try:
        payload = BackupFile.model_validate(json.loads(body))
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, f"Invalid backup file: {exc}")
    try:
        return backup.import_data(db, payload)
    except backup.UnsupportedBackup as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:  # malformed rows: nothing was imported (transaction rolled back)
        raise HTTPException(422, f"Backup could not be imported; nothing was changed. ({type(exc).__name__}: {exc})")
