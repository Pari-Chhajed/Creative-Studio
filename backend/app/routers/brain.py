import functools

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..schemas_brain import (AssetOut, AssetPatch, KnowledgeIn, KnowledgeOut, Kind, ProductIn, ProductOut,
                             ProfileIn, ProfileOut, Rights, SearchHit)
from ..services.brain import BadUpload, BrainService, NotFound
from ..storage import Storage, get_storage

router = APIRouter(prefix="/api", tags=["brand-brain"])


def svc(db: Session = Depends(get_db), storage: Storage = Depends(get_storage)) -> BrainService:
    return BrainService(db, storage)


def nf(fn):
    """Translate NotFound into HTTP 404."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except NotFound as e:
            raise HTTPException(404, str(e))
    return wrapper


@router.get("/brands/{bid}/profile", response_model=ProfileOut)
@nf
def get_profile(bid: str, s: BrainService = Depends(svc)):
    return s.get_profile(bid)


@router.put("/brands/{bid}/profile", response_model=ProfileOut)
@nf
def put_profile(bid: str, data: ProfileIn, s: BrainService = Depends(svc)):
    return s.save_profile(bid, data)


@router.get("/brands/{bid}/products", response_model=list[ProductOut])
@nf
def list_products(bid: str, s: BrainService = Depends(svc)):
    return s.list_products(bid)


@router.post("/brands/{bid}/products", response_model=ProductOut, status_code=201)
@nf
def add_product(bid: str, data: ProductIn, s: BrainService = Depends(svc)):
    return s.add_product(bid, data)


@router.put("/brands/{bid}/products/{pid}", response_model=ProductOut)
@nf
def update_product(bid: str, pid: str, data: ProductIn, s: BrainService = Depends(svc)):
    return s.update_product(bid, pid, data)


@router.delete("/brands/{bid}/products/{pid}", status_code=204)
@nf
def delete_product(bid: str, pid: str, s: BrainService = Depends(svc)):
    s.delete_product(bid, pid)
    return Response(status_code=204)


@router.get("/brands/{bid}/knowledge", response_model=list[KnowledgeOut])
@nf
def list_knowledge(bid: str, kind: Kind | None = None, s: BrainService = Depends(svc)):
    return s.list_knowledge(bid, kind)


@router.post("/brands/{bid}/knowledge", response_model=KnowledgeOut, status_code=201)
@nf
def add_knowledge(bid: str, data: KnowledgeIn, s: BrainService = Depends(svc)):
    return s.add_knowledge(bid, data)


@router.put("/brands/{bid}/knowledge/{kid}", response_model=KnowledgeOut)
@nf
def update_knowledge(bid: str, kid: str, data: KnowledgeIn, s: BrainService = Depends(svc)):
    return s.update_knowledge(bid, kid, data)


@router.delete("/brands/{bid}/knowledge/{kid}", status_code=204)
@nf
def delete_knowledge(bid: str, kid: str, s: BrainService = Depends(svc)):
    s.delete_knowledge(bid, kid)
    return Response(status_code=204)


@router.get("/brands/{bid}/assets", response_model=list[AssetOut])
@nf
def list_assets(bid: str, kind: str | None = None, s: BrainService = Depends(svc)):
    return s.list_assets(bid, kind)


@router.post("/brands/{bid}/assets", response_model=AssetOut, status_code=201)
@nf
def upload_asset(bid: str, file: UploadFile = File(...), rights: Rights = Form("unknown"),
                 license_note: str | None = Form(None), notes: str | None = Form(None),
                 product_id: str | None = Form(None), license_source: str | None = Form(None),
                 permitted_use: str | None = Form(None), s: BrainService = Depends(svc)):
    try:
        return s.upload(bid, file.filename or "file", file.file, get_settings().max_upload_bytes,
                        rights=rights, license_note=license_note, notes=notes, product_id=product_id or None,
                        license_source=license_source, permitted_use=permitted_use)
    except BadUpload as e:
        raise HTTPException(422, str(e))


@router.patch("/brands/{bid}/assets/{aid}", response_model=AssetOut)
@nf
def patch_asset(bid: str, aid: str, data: AssetPatch, s: BrainService = Depends(svc)):
    return s.patch_asset(bid, aid, data)


@router.delete("/brands/{bid}/assets/{aid}", status_code=204)
@nf
def delete_asset(bid: str, aid: str, s: BrainService = Depends(svc)):
    s.delete_asset(bid, aid)
    return Response(status_code=204)


@router.get("/assets/{aid}/file")
@nf
def asset_file(aid: str, s: BrainService = Depends(svc)):
    a = s.get_asset(aid)
    path = s.storage.path(a.storage_key)
    if not path.exists():
        raise HTTPException(404, "File is missing from storage (was it moved?).")
    return FileResponse(path, media_type=a.mime_type, filename=a.original_name,
                        content_disposition_type="inline", headers={"X-Content-Type-Options": "nosniff"})


@router.get("/brands/{bid}/search", response_model=list[SearchHit])
@nf
def search(bid: str, q: str, s: BrainService = Depends(svc)):
    return s.search(bid, q)


@router.get("/brands/{bid}/context")
@nf
def context(bid: str, s: BrainService = Depends(svc)):
    """The exact Brand Brain digest agents will receive — lets you audit what the AI 'knows'."""
    return {"text": s.context_text(bid)}
