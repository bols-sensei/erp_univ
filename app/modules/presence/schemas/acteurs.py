"""Schémas Pydantic : étudiants, professeurs, base de référence."""
import uuid

from pydantic import BaseModel, Field

from app.core.schemas.base import LectureBase
from app.core.schemas.user import UtilisateurRead


class EtudiantRead(LectureBase):
    utilisateur_id: uuid.UUID
    classe_id: uuid.UUID
    matricule: str | None = None
    identite_conforme: bool
    utilisateur: UtilisateurRead


class EtudiantReferenceCreate(BaseModel):
    matricule: str | None = None
    nom: str
    postnom: str | None = None
    prenom: str
    classe_id: uuid.UUID | None = None


class EtudiantReferenceRead(EtudiantReferenceCreate, LectureBase):
    id: uuid.UUID


class ProfesseurSectionCreate(BaseModel):
    section_id: uuid.UUID
    couleur: str = Field(default="#3B82F6", pattern=r"^#[0-9A-Fa-f]{6}$")


class ProfesseurSectionRead(ProfesseurSectionCreate, LectureBase):
    est_actif: bool


class ProfesseurRead(LectureBase):
    utilisateur_id: uuid.UUID
    matricule: str | None = None
    grade: str | None = None
    utilisateur: UtilisateurRead
