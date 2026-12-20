"""Schémas Pydantic : sections et responsables, affectations des professeurs, cours, base de référence des étudiants."""
import uuid
from datetime import time
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.core.schemas.base import LectureBase
from app.modules.presence.schemas.planning import CoursCreate, CreneauRead


class ResponsableRead(LectureBase):
    id: uuid.UUID
    nom: str
    prenom: str
    email: EmailStr


class SectionDetail(LectureBase):
    id: uuid.UUID
    code: str
    nom: str
    est_active: bool
    responsables: list[ResponsableRead] = []


Couleur = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class AffectationUpsert(BaseModel):
    couleur: Couleur | None = None


class AffectationRead(BaseModel):
    professeur_id: uuid.UUID
    section_id: uuid.UUID
    section_code: str
    couleur: str
    est_actif: bool


class CoursDetail(LectureBase):
    id: uuid.UUID
    code: str
    intitule: str
    volume_horaire: int | None = None
    classe_id: uuid.UUID
    classe_nom: str
    section_code: str
    semestre_id: uuid.UUID
    semestre_numero: int
    professeur_id: uuid.UUID | None = None
    professeur_nom: str | None = None
    creneaux: list[CreneauRead] = []


class ReferenceCreate(BaseModel):
    section_id: uuid.UUID | None = None  # obligatoire pour une section ; facultatif (base globale) pour l'administrateur
    nom: str = Field(min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    matricule: str | None = Field(default=None, max_length=50)


class ReferenceRead(LectureBase):
    id: uuid.UUID
    section_id: uuid.UUID | None = None
    nom: str
    postnom: str | None = None
    prenom: str
    matricule: str | None = None


class ReferencePage(BaseModel):
    items: list[ReferenceRead]
    total: int


class ImportReferenceResultat(BaseModel):
    lignes: int
    ajoutes: int
    ignores: int      # doublons (identité ou matricule déjà présents)
    erreurs: list[dict]


class ProfesseurInvitation(BaseModel):
    """Invitation d'un professeur par une section : il est affecté d'emblée à cette section."""
    section_id: uuid.UUID
    email: EmailStr
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
