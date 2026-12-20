"""Schémas Pydantic : séances, pointage, présences, alertes."""
import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, field_validator, Field

from app.core.schemas.base import LectureBase
from app.modules.presence.enums import ModeAppel, ModePointage, StatutPresence, StatutSeance, TypeAlerte


class SeanceLancement(BaseModel):
    mode_appel: ModeAppel = ModeAppel.QR_CODE


class SeanceRead(LectureBase):
    id: uuid.UUID
    cours_id: uuid.UUID
    professeur_id: uuid.UUID | None = None
    date_seance: date
    heure_debut_prevue: time
    heure_fin_prevue: time
    statut: StatutSeance
    mode_appel: ModeAppel | None = None
    code_pointage: str | None = None
    ouverte_le: datetime | None = None
    liste_validee: bool


class PointageRequest(BaseModel):
    """Pointage étudiant : QR scanné OU code saisi, + position GPS."""
    seance_id: uuid.UUID | None = None
    code: str | None = Field(default=None, max_length=64, description="Contenu du QR ou code saisi")
    mode: ModePointage = ModePointage.QR_CODE
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    pointe_le_client: datetime | None = None  # horodatage local si pointage hors ligne
    pointe_hors_ligne: bool = False


class PresenceEtudiantRead(LectureBase):
    id: uuid.UUID
    seance_id: uuid.UUID
    etudiant_id: uuid.UUID
    statut: StatutPresence
    mode_pointage: ModePointage
    pointe_le: datetime
    distance_metres: float | None = None
    gps_valide: bool | None = None


class PresenceManuelleItem(BaseModel):
    etudiant_id: uuid.UUID
    statut: StatutPresence

    @field_validator("statut")
    @classmethod
    def _sans_retard(cls, v: StatutPresence) -> StatutPresence:
        return StatutPresence.PRESENT if v == StatutPresence.RETARD else v  # le retard n'existe plus : c'est une présence


class ValidationListe(BaseModel):
    """Le professeur valide la liste finale des présents."""
    presences: list[PresenceManuelleItem] = []


class PresenceProfesseurRead(LectureBase):
    seance_id: uuid.UUID
    professeur_id: uuid.UUID | None = None
    statut: StatutPresence
    calcule_automatiquement: bool


class AlerteRead(LectureBase):
    id: uuid.UUID
    section_id: uuid.UUID
    type: TypeAlerte
    message: str
    etudiant_id: uuid.UUID | None = None
    seance_id: uuid.UUID | None = None
    lue: bool
    created_at: datetime
