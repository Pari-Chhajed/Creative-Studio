from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import BrandCreate, BrandOut, BrandUpdate
from ..storage import Storage, get_storage
from ..services.brands import BrandNameTaken, BrandNotFound, BrandService

router = APIRouter(prefix="/api/brands", tags=["brands"])


@router.get("", response_model=list[BrandOut])
def list_brands(db: Session = Depends(get_db)):
    return BrandService(db).list()


@router.post("", response_model=BrandOut, status_code=201)
def create_brand(data: BrandCreate, db: Session = Depends(get_db)):
    try:
        return BrandService(db).create(data)
    except BrandNameTaken:
        raise HTTPException(409, f"A brand named '{data.name}' already exists.")


@router.get("/{brand_id}", response_model=BrandOut)
def get_brand(brand_id: str, db: Session = Depends(get_db)):
    try:
        return BrandService(db).get(brand_id)
    except BrandNotFound:
        raise HTTPException(404, "Brand not found")


@router.patch("/{brand_id}", response_model=BrandOut)
def update_brand(brand_id: str, data: BrandUpdate, db: Session = Depends(get_db)):
    try:
        return BrandService(db).update(brand_id, data)
    except BrandNotFound:
        raise HTTPException(404, "Brand not found")
    except BrandNameTaken:
        raise HTTPException(409, f"A brand named '{data.name}' already exists.")


@router.delete("/{brand_id}", status_code=204)
def delete_brand(brand_id: str, db: Session = Depends(get_db), storage: Storage = Depends(get_storage)):
    try:
        BrandService(db).delete(brand_id, storage)
    except BrandNotFound:
        raise HTTPException(404, "Brand not found")
    return Response(status_code=204)
