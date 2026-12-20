"""Schémas Pydantic : gestion des comptes (professeurs, section, admin)."""
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.core.schemas.base import LectureBase, MotDePasse

StatutCompte = Literal["actif", "en_attente", "desactive"]


class CompteItem(LectureBase):
    id: uuid.UUID
    nom: str
    postnom: str | None = None
    prenom: str
    email: EmailStr
    telephone: str | None = None
    roles: list[str]
    statut: StatutCompte           # en_attente = invitation pas encore activée
    est_actif: bool
    invitation_expire_le: datetime | None = None
    derniere_connexion: datetime | None = None
    created_at: datetime


class ComptePage(BaseModel):
    items: list[CompteItem]
    total: int


class CompteUpdate(BaseModel):
    nom: str | None = Field(default=None, min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
    prenom: str | None = Field(default=None, min_length=1, max_length=100)
    telephone: str | None = Field(default=None, max_length=30)


class ActifUpdate(BaseModel):
    est_actif: bool


class NouveauMotDePasse(BaseModel):
    mot_de_passe: MotDePasse
