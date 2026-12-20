"""Schémas Pydantic : structure académique."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator

from app.core.schemas.base import LectureBase
from app.modules.presence.enums import Cycle, Niveau


class SectionBase(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    nom: str = Field(min_length=1, max_length=100)


class SectionCreate(SectionBase):
    pass


class SectionRead(SectionBase, LectureBase):
    id: uuid.UUID
    est_active: bool


class AnneeAcademiqueCreate(BaseModel):
    libelle: str = Field(pattern=r"^\d{4}-\d{4}$")
    date_debut: date
    date_fin: date
    est_courante: bool = False

    @model_validator(mode="after")
    def _dates(self):
        if self.date_fin <= self.date_debut:
            raise ValueError("date_fin doit être postérieure à date_debut")
        return self


class AnneeAcademiqueRead(AnneeAcademiqueCreate, LectureBase):
    id: uuid.UUID


class SemestreCreate(BaseModel):
    annee_id: uuid.UUID
    numero: int = Field(ge=1, le=2)
    date_debut: date
    date_fin: date


class SemestreRead(SemestreCreate, LectureBase):
    id: uuid.UUID


class ClasseCreate(BaseModel):
    """Rattache une classe à une section. Soit une classe/salle existante du noyau, soit une nouvelle (nom + quota)."""
    section_id: uuid.UUID
    annee_id: uuid.UUID | None = None  # défaut : année courante
    classe_salle_id: uuid.UUID | None = None
    nom: str | None = Field(default=None, min_length=1, max_length=100)
    quota_max: int | None = Field(default=None, ge=0)
    cycle: Cycle = Cycle.LICENCE
    niveau: Niveau

    @model_validator(mode="after")
    def _source(self):
        if self.classe_salle_id is None and (not self.nom or self.quota_max is None):
            raise ValueError("Indiquez une classe existante, ou un nom et un nombre de places")
        return self


class ClasseRead(LectureBase):
    id: uuid.UUID
    section_id: uuid.UUID
    annee_id: uuid.UUID
    classe_salle_id: uuid.UUID
    cycle: Cycle
    niveau: Niveau
    nom: str
    quota_max: int
    quota_actuel: int
    quota_debloque: bool
    quota_debloque_le: datetime | None = None
