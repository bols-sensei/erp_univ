"""Suivi des présences par cours et par étudiant (professeur : ses cours ; section : ses sections)."""
import uuid
from datetime import date, datetime, time

from pydantic import BaseModel

from app.modules.presence.enums import ModePointage, StatutPresence

__all__ = ["CoursSuivi", "EtudiantSuivi", "SuiviCours", "LigneSeanceEtudiant", "CoursEtudiant", "FicheEtudiant"]


class CoursSuivi(BaseModel):
    cours_id: uuid.UUID
    code_cours: str
    intitule: str
    classe_id: uuid.UUID
    classe_nom: str
    section_code: str
    professeur_nom: str | None = None
    seances: int = 0                      # séances clôturées sur la période
    taux_presence: float | None = None    # présents / (présents + absents), excusés non comptés


class EtudiantSuivi(BaseModel):
    etudiant_id: uuid.UUID
    nom_complet: str
    seances: int
    presents: int
    absents: int
    excuses: int
    taux_presence: float | None = None


class SuiviCours(BaseModel):
    cours: CoursSuivi
    du: date
    au: date
    etudiants: list[EtudiantSuivi]


class LigneSeanceEtudiant(BaseModel):
    seance_id: uuid.UUID
    date_seance: date
    heure_debut: time
    heure_fin: time
    statut: StatutPresence                # « present », « absent » ou « excuse » (l'ancien « retard » compte comme présent)
    mode_pointage: ModePointage
    pointe_le: datetime | None = None


class CoursEtudiant(BaseModel):
    cours_id: uuid.UUID
    code_cours: str
    intitule: str
    seances: int
    presents: int
    absents: int
    excuses: int
    taux_presence: float | None = None
    details: list[LigneSeanceEtudiant]


class FicheEtudiant(BaseModel):
    etudiant_id: uuid.UUID
    nom_complet: str
    classe_nom: str
    section_code: str
    du: date
    au: date
    seances: int
    presents: int
    absents: int
    excuses: int
    taux_presence: float | None = None
    cours: list[CoursEtudiant]
