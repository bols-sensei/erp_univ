"""Schémas Pydantic : classes/salles et quotas."""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.core.schemas.base import LectureBase


class ClasseSalleCreate(BaseModel):
    nom: str = Field(min_length=1, max_length=100, examples=["L1 AP A"])
    quota_max: int = Field(ge=0)


class ClasseSalleQuotaUpdate(BaseModel):
    """Modification du quota et/ou déblocage des inscriptions par la Section."""
    quota_max: int | None = Field(default=None, ge=0)
    quota_debloque: bool | None = None


class ClasseSalleRead(LectureBase):
    id: uuid.UUID
    nom: str
    quota_max: int
    quota_actuel: int
    quota_debloque: bool
    quota_debloque_le: datetime | None = None
    est_active: bool
