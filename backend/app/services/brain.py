"""Brand Brain: profile, products, knowledge items, assets, retrieval."""
import os
from typing import BinaryIO

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Asset, Brand, BrandProfile, KnowledgeItem, Product
from ..schemas_brain import (AssetPatch, KnowledgeIn, ProductIn, ProfileIn, SearchHit)
from ..storage import ALLOWED, Storage, TooLarge


class NotFound(Exception):
    pass


class BadUpload(Exception):
    pass


class BrainService:
    def __init__(self, db: Session, storage: Storage | None = None):
        self.db = db
        self.storage = storage

    # ---- guards ----
    def brand(self, brand_id: str) -> Brand:
        b = self.db.get(Brand, brand_id)
        if not b:
            raise NotFound("Brand not found")
        return b

    def _owned(self, model, item_id: str, brand_id: str):
        item = self.db.get(model, item_id)
        if not item or item.brand_id != brand_id:
            raise NotFound(f"{model.__name__} not found")
        return item

    # ---- profile ----
    def get_profile(self, brand_id: str) -> BrandProfile:
        self.brand(brand_id)
        p = self.db.get(BrandProfile, brand_id)
        if not p:  # a brand with no profile yet reads as an empty one (not persisted)
            p = BrandProfile(brand_id=brand_id, colors=[], fonts=[], socials={})
            p.updated_at = self.brand(brand_id).updated_at
        return p

    def save_profile(self, brand_id: str, data: ProfileIn) -> BrandProfile:
        self.brand(brand_id)
        p = self.db.get(BrandProfile, brand_id)
        if not p:
            p = BrandProfile(brand_id=brand_id)
            self.db.add(p)
        for k, v in data.model_dump().items():
            setattr(p, k, v)
        self.db.commit()
        return p

    # ---- products ----
    def list_products(self, brand_id: str) -> list[Product]:
        self.brand(brand_id)
        return list(self.db.scalars(select(Product).where(Product.brand_id == brand_id).order_by(Product.created_at.desc())))

    def add_product(self, brand_id: str, data: ProductIn) -> Product:
        self.brand(brand_id)
        p = Product(brand_id=brand_id, **data.model_dump())
        self.db.add(p); self.db.commit()
        return p

    def update_product(self, brand_id: str, pid: str, data: ProductIn) -> Product:
        p = self._owned(Product, pid, brand_id)
        for k, v in data.model_dump().items():
            setattr(p, k, v)
        self.db.commit()
        return p

    def delete_product(self, brand_id: str, pid: str) -> None:
        self.db.delete(self._owned(Product, pid, brand_id)); self.db.commit()

    # ---- knowledge ----
    def list_knowledge(self, brand_id: str, kind: str | None = None) -> list[KnowledgeItem]:
        self.brand(brand_id)
        q = select(KnowledgeItem).where(KnowledgeItem.brand_id == brand_id)
        if kind:
            q = q.where(KnowledgeItem.kind == kind)
        return list(self.db.scalars(q.order_by(KnowledgeItem.created_at.desc())))

    def add_knowledge(self, brand_id: str, data: KnowledgeIn) -> KnowledgeItem:
        self.brand(brand_id)
        k = KnowledgeItem(brand_id=brand_id, **data.model_dump())
        self.db.add(k); self.db.commit()
        return k

    def update_knowledge(self, brand_id: str, kid: str, data: KnowledgeIn) -> KnowledgeItem:
        k = self._owned(KnowledgeItem, kid, brand_id)
        for key, v in data.model_dump().items():
            setattr(k, key, v)
        self.db.commit()
        return k

    def delete_knowledge(self, brand_id: str, kid: str) -> None:
        self.db.delete(self._owned(KnowledgeItem, kid, brand_id)); self.db.commit()

    # ---- assets ----
    def list_assets(self, brand_id: str, kind: str | None = None) -> list[Asset]:
        self.brand(brand_id)
        q = select(Asset).where(Asset.brand_id == brand_id)
        if kind:
            q = q.where(Asset.kind == kind)
        return list(self.db.scalars(q.order_by(Asset.created_at.desc())))

    def upload(self, brand_id: str, filename: str, stream: BinaryIO, max_bytes: int, *, rights: str,
               license_note: str | None, notes: str | None, product_id: str | None,
               license_source: str | None = None, permitted_use: str | None = None) -> Asset:
        assert self.storage is not None
        self.brand(brand_id)
        name = os.path.basename(filename.replace("\\", "/")).strip()[:255] or "file"
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED:
            raise BadUpload(f"File type '{ext or 'none'}' is not allowed. Allowed: {', '.join(sorted(ALLOWED))}")
        if product_id:
            self._owned(Product, product_id, brand_id)
        kind, mime = ALLOWED[ext]
        try:
            key, size, digest = self.storage.save(brand_id, ext, stream, max_bytes)
        except TooLarge:
            raise BadUpload(f"File is larger than the {max_bytes // 1_000_000} MB limit.")
        if size == 0:
            self.storage.delete(key)
            raise BadUpload("File is empty.")
        asset = Asset(brand_id=brand_id, product_id=product_id, kind=kind, original_name=name, storage_key=key,
                      mime_type=mime, size_bytes=size, sha256=digest, rights=rights,
                      license_note=(license_note or "").strip() or None, notes=(notes or "").strip() or None,
                      license_source=(license_source or "").strip()[:300] or None, permitted_use=(permitted_use or "").strip()[:300] or None)
        try:
            self.db.add(asset); self.db.commit()
        except Exception:
            self.db.rollback(); self.storage.delete(key); raise
        return asset

    def get_asset(self, asset_id: str) -> Asset:
        a = self.db.get(Asset, asset_id)
        if not a:
            raise NotFound("Asset not found")
        return a

    def patch_asset(self, brand_id: str, aid: str, data: AssetPatch) -> Asset:
        a = self._owned(Asset, aid, brand_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("product_id"):
            self._owned(Product, changes["product_id"], brand_id)
        if changes.get("rights") is None:
            changes.pop("rights", None)
        for k, v in changes.items():
            setattr(a, k, v)
        self.db.commit()
        return a

    def delete_asset(self, brand_id: str, aid: str) -> None:
        a = self._owned(Asset, aid, brand_id)
        key = a.storage_key
        self.db.delete(a); self.db.commit()
        if self.storage:
            self.storage.delete(key)

    # ---- retrieval for AI agents ----
    def search(self, brand_id: str, q: str, limit: int = 20) -> list[SearchHit]:
        self.brand(brand_id)
        q = q.strip()
        if not q:
            return []
        hits: list[SearchHit] = []
        for p in self.db.scalars(select(Product).where(Product.brand_id == brand_id, or_(
                Product.name.icontains(q, autoescape=True), Product.description.icontains(q, autoescape=True),
                Product.category.icontains(q, autoescape=True)))):
            hits.append(SearchHit(type="product", id=p.id, title=p.name, snippet=(p.description or p.price_text or "")[:200]))
        for k in self.db.scalars(select(KnowledgeItem).where(KnowledgeItem.brand_id == brand_id, or_(
                KnowledgeItem.title.icontains(q, autoescape=True), KnowledgeItem.body.icontains(q, autoescape=True)))):
            hits.append(SearchHit(type=k.kind, id=k.id, title=k.title, snippet=(k.body or k.url or "")[:200]))
        for a in self.db.scalars(select(Asset).where(Asset.brand_id == brand_id, or_(
                Asset.original_name.icontains(q, autoescape=True), Asset.notes.icontains(q, autoescape=True)))):
            hits.append(SearchHit(type=f"asset:{a.kind}", id=a.id, title=a.original_name, snippet=(a.notes or "")[:200]))
        prof = self.db.get(BrandProfile, brand_id)
        if prof:
            for field in ("story", "mission", "positioning", "audience", "customer_problems", "tone_of_voice",
                          "visual_identity", "pricing_offers", "claims_allowed", "claims_restricted"):
                val = getattr(prof, field) or ""
                if q.lower() in val.lower():
                    hits.append(SearchHit(type="profile", id=field, title=field.replace("_", " ").title(), snippet=val[:200]))
        return hits[:limit]

    def context_text(self, brand_id: str) -> str:
        """Compact Brand Brain digest that AI agents prepend to prompts."""
        b = self.brand(brand_id)
        p = self.db.get(BrandProfile, brand_id)
        lines = [f"BRAND: {b.name} ({b.category})"]
        if b.website:
            lines.append(f"Website: {b.website}")
        if b.description:
            lines.append(f"About: {b.description}")
        if p:
            for label, field in [("Story", "story"), ("Mission", "mission"), ("Positioning", "positioning"),
                                 ("Audience", "audience"), ("Customer problems", "customer_problems"),
                                 ("Tone of voice", "tone_of_voice"), ("Visual identity", "visual_identity"),
                                 ("Pricing/offers", "pricing_offers"), ("Allowed claims", "claims_allowed"),
                                 ("RESTRICTED claims (never say)", "claims_restricted")]:
                if getattr(p, field):
                    lines.append(f"{label}: {getattr(p, field)}")
            if p.colors:
                lines.append("Colours: " + ", ".join(p.colors))
            if p.fonts:
                lines.append("Fonts: " + ", ".join(p.fonts))
        for pr in self.list_products(brand_id)[:30]:
            lines.append(f"Product: {pr.name}" + (f" [{pr.price_text}]" if pr.price_text else "")
                         + (f" - {pr.description}" if pr.description else "")
                         + (f" | RESTRICTIONS: {pr.restrictions}" if pr.restrictions else ""))
        for k in self.list_knowledge(brand_id)[:40]:
            lines.append(f"{k.kind.replace('_', ' ').title()}: {k.title}" + (f" - {k.body}" if k.body else ""))
        return "\n".join(lines)
