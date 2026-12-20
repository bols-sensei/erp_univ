"""Schémas Pydantic : cours, emploi du temps, import Excel."""
import uuid
from datetime import time
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.schemas.base import LectureBase
from app.modules.presence.enums import StatutImport


class CreneauCreate(BaseModel):
    jour_semaine: int = Field(ge=1, le=7, description="1 = lundi")
    heure_debut: time
    heure_fin: time

    @model_validator(mode="after")
    def _heures(self):
        if self.heure_fin <= self.heure_debut:
            raise ValueError("heure_fin doit être postérieure à heure_debut")
        return self


class CreneauRead(CreneauCreate, LectureBase):
    id: uuid.UUID
    cours_id: uuid.UUID
    est_actif: bool


class CoursCreate(BaseModel):
    classe_id: uuid.UUID
    semestre_id: uuid.UUID
    professeur_id: uuid.UUID | None = None
    code: str = Field(max_length=30)
    intitule: str = Field(max_length=200)
    volume_horaire: int | None = Field(default=None, gt=0)
    creneaux: list[CreneauCreate] = []

    @model_validator(mode="after")
    def _pas_de_doublon(self):
        cles = [(c.jour_semaine, c.heure_debut) for c in self.creneaux]
        if len(set(cles)) != len(cles):
            raise ValueError("Deux créneaux commencent à la même heure le même jour")
        return self


class CoursRead(LectureBase):
    id: uuid.UUID
    classe_id: uuid.UUID
    semestre_id: uuid.UUID
    professeur_id: uuid.UUID | None = None
    code: str
    intitule: str
    volume_horaire: int | None = None


class ImportPlanningRead(LectureBase):
    id: uuid.UUID
    section_id: uuid.UUID
    semestre_id: uuid.UUID
    nom_fichier: str
    statut: StatutImport
    nb_lignes_total: int
    nb_lignes_ok: int
    nb_lignes_erreur: int
    rapport: dict[str, Any] | None = None


class EntreeEmploiDuTemps(LectureBase):
    """Ligne d'emploi du temps affichée à l'étudiant / au professeur (couleur selon la section)."""
    creneau_id: uuid.UUID
    cours_id: uuid.UUID
    code_cours: str
    intitule: str
    jour_semaine: int
    heure_debut: time
    heure_fin: time
    classe_nom: str | None = None
    section_code: str | None = None
    couleur: str | None = None
    professeur_nom: str | None = None
