"""All persistence goes through here so business logic stays database-agnostic."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Brand


class BrandRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self) -> "list[Brand]":
        return list(self.db.scalars(select(Brand).order_by(Brand.created_at.desc(), Brand.name)))

    def get(self, brand_id: str) -> Brand | None:
        return self.db.get(Brand, brand_id)

    def find_by_name(self, name: str) -> Brand | None:
        return self.db.scalars(select(Brand).where(func.lower(Brand.name) == name.lower())).first()

    def existing_ids(self, ids: list[str]) -> set[str]:
        if not ids:
            return set()
        return set(self.db.scalars(select(Brand.id).where(Brand.id.in_(ids))))

    def add(self, brand: Brand) -> Brand:
        self.db.add(brand)
        return brand

    def delete(self, brand: Brand) -> None:
        self.db.delete(brand)

    def commit(self) -> None:
        self.db.commit()
