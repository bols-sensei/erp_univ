"""Schémas Pydantic : utilisateurs, rôles, comptes privilégiés."""
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.models.role import RoleCode
from app.core.schemas.base import LectureBase, MotDePasse


class RoleRead(LectureBase):
    id: uuid.UUID
    code: str
    libelle: str
    module: str | None = None


class UtilisateurBase(BaseModel):
    email: EmailStr
    nom: str = Field(min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    telephone: str | None = Field(default=None, max_length=30)


class UtilisateurUpdate(BaseModel):
    nom: str | None = None
    postnom: str | None = None
    prenom: str | None = None
    telephone: str | None = None


class UtilisateurRead(UtilisateurBase, LectureBase):
    id: uuid.UUID
    est_actif: bool
    est_verifie: bool
    classe_salle_id: uuid.UUID | None = None
    roles: list[RoleRead] = []
    created_at: datetime


class CompteCreate(UtilisateurBase):
    """Création d'un compte SECTION, ADMIN (ou rôle de module « créable », ex. caissier) par un administrateur.
    Le rôle est vérifié par la route contre les rôles créables des modules actifs."""
    mot_de_passe: MotDePasse
    role: str = Field(min_length=2, max_length=40)
