from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Kind = Literal["competitor", "reference_ad", "influencer", "offer", "note"]
Rights = Literal["owned", "licensed", "influencer_permitted", "unknown"]
LongText = Field(default=None, max_length=20000)


def _strip(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class ProfileIn(BaseModel):
    story: str | None = LongText
    mission: str | None = LongText
    positioning: str | None = LongText
    audience: str | None = LongText
    customer_problems: str | None = LongText
    tone_of_voice: str | None = LongText
    visual_identity: str | None = LongText
    pricing_offers: str | None = LongText
    claims_allowed: str | None = LongText
    claims_restricted: str | None = LongText
    creative_rules: str | None = LongText
    colors: list[str] = Field(default_factory=list, max_length=30)
    fonts: list[str] = Field(default_factory=list, max_length=30)
    socials: dict[str, str] = Field(default_factory=dict)

    @field_validator("story", "mission", "positioning", "audience", "customer_problems", "tone_of_voice",
                     "visual_identity", "pricing_offers", "claims_allowed", "claims_restricted", "creative_rules")
    @classmethod
    def _s(cls, v):
        return _strip(v)

    @field_validator("colors", "fonts")
    @classmethod
    def _l(cls, v):
        return [x.strip()[:60] for x in v if x and x.strip()]

    @field_validator("socials")
    @classmethod
    def _d(cls, v):
        return {k.strip()[:40]: x.strip()[:300] for k, x in v.items() if k.strip() and x.strip()}


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)
    brand_id: str
    updated_at: datetime


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sku: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    price_text: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=10000)
    features: list[str] = Field(default_factory=list, max_length=50)
    restrictions: str | None = Field(default=None, max_length=5000)

    @field_validator("name")
    @classmethod
    def _n(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("sku", "category", "price_text", "description", "restrictions")
    @classmethod
    def _s(cls, v):
        return _strip(v)

    @field_validator("features")
    @classmethod
    def _f(cls, v):
        return [x.strip()[:200] for x in v if x and x.strip()]


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    created_at: datetime
    updated_at: datetime


class KnowledgeIn(BaseModel):
    kind: Kind
    title: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, max_length=20000)
    meta: dict[str, str] = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def _t(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("url", "body")
    @classmethod
    def _s(cls, v):
        return _strip(v)

    @field_validator("meta")
    @classmethod
    def _m(cls, v):
        return {k.strip()[:60]: str(x).strip()[:1000] for k, x in v.items() if k.strip()}


class KnowledgeOut(KnowledgeIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    created_at: datetime
    updated_at: datetime


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    brand_id: str
    product_id: str | None
    kind: str
    original_name: str
    mime_type: str
    size_bytes: int
    rights: str
    license_note: str | None
    license_source: str | None
    permitted_use: str | None
    notes: str | None
    created_at: datetime


class AssetPatch(BaseModel):
    rights: Rights | None = None
    license_note: str | None = Field(default=None, max_length=2000)
    license_source: str | None = Field(default=None, max_length=300)
    permitted_use: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=5000)
    product_id: str | None = None


class SearchHit(BaseModel):
    type: str
    id: str
    title: str
    snippet: str
