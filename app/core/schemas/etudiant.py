"""Schémas Pydantic : liste des étudiants pour la Section."""
import uuid
from datetime import datetime

from pydantic import EmailStr

from app.core.schemas.base import LectureBase


class EtudiantItem(LectureBase):
    id: uuid.UUID
    nom: str
    postnom: str | None = None
    prenom: str
    email: EmailStr
    est_actif: bool
    est_verifie: bool
    classe_salle_id: uuid.UUID | None = None
    classe_nom: str | None = None
    created_at: datetime


class EtudiantPage(LectureBase):
    items: list[EtudiantItem]
    total: int
