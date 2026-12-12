from sqlalchemy.orm import Session

from ..models import Brand
from ..repositories import BrandRepository
from ..schemas import BrandCreate, BrandUpdate


class BrandNameTaken(Exception):
    pass


class BrandNotFound(Exception):
    pass


class BrandService:
    def __init__(self, db: Session):
        self.repo = BrandRepository(db)

    def list(self) -> "list[Brand]":
        return self.repo.list_all()

    def get(self, brand_id: str) -> Brand:
        brand = self.repo.get(brand_id)
        if not brand:
            raise BrandNotFound(brand_id)
        return brand

    def create(self, data: BrandCreate) -> Brand:
        if self.repo.find_by_name(data.name):
            raise BrandNameTaken(data.name)
        brand = self.repo.add(Brand(**data.model_dump()))
        self.repo.commit()
        return brand

    def update(self, brand_id: str, data: BrandUpdate) -> Brand:
        brand = self.get(brand_id)
        changes = data.model_dump(exclude_unset=True)
        new_name = changes.get("name")
        if new_name:
            other = self.repo.find_by_name(new_name)
            if other and other.id != brand.id:
                raise BrandNameTaken(new_name)
        for key, value in changes.items():
            if key in ("name", "category") and value is None:
                continue  # required columns can't be nulled
            setattr(brand, key, value)
        self.repo.commit()
        return brand

    def delete(self, brand_id: str, storage=None) -> None:
        brand = self.get(brand_id)
        keys = [a.storage_key for a in brand.assets]
        self.repo.delete(brand)
        self.repo.commit()
        if storage:  # files are removed only after the DB delete succeeded
            for key in keys:
                storage.delete(key)
