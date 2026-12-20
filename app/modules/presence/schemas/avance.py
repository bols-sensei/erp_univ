"""Planning avancé (annulations, remplacements, rattrapages, conflits), annonces, rapports et suivi en direct."""
import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, Field, model_validator

from app.core.schemas.base import LectureBase
from app.modules.presence.enums import CibleAnnonce, StatutSeance

__all__ = ["SeancePlanning", "ConflitPaire", "AnnulationRequest", "RemplacementRequest", "RattrapageRequest", "AnnonceCreate",
           "AnnonceRead", "LigneAbsences", "RapportAbsences", "SeanceDirect", "SuiviDirect"]


class SeancePlanning(LectureBase):
    """Séance réelle (datée) : annulée, remplacée, rattrapage, en conflit… Sert à la Section, aux professeurs et aux étudiants."""
    id: uuid.UUID
    date_seance: date
    heure_debut_prevue: time
    heure_fin_prevue: time
    statut: StatutSeance
    cours_id: uuid.UUID
    code_cours: str
    intitule: str
    classe_id: uuid.UUID
    classe_nom: str
    section_code: str
    professeur_id: uuid.UUID | None = None
    professeur_nom: str | None = None
    titulaire_nom: str | None = None  # renseigné si la séance est assurée par un remplaçant
    est_rattrapage: bool = False
    motif_annulation: str | None = None
    en_conflit: bool = False


class ConflitPaire(BaseModel):
    date_seance: date
    raison: str  # « professeur » ou « classe »
    seance_a: uuid.UUID
    seance_b: uuid.UUID
    libelle_a: str
    libelle_b: str


class AnnulationRequest(BaseModel):
    motif: str = Field(min_length=3, max_length=300)


class RemplacementRequest(BaseModel):
    professeur_id: uuid.UUID
    forcer: bool = False  # passer outre un conflit d'horaire


class RattrapageRequest(BaseModel):
    cours_id: uuid.UUID
    date_seance: date
    heure_debut: time
    heure_fin: time
    professeur_id: uuid.UUID | None = None  # défaut : professeur du cours
    seance_origine_id: uuid.UUID | None = None  # séance annulée que ce rattrapage remplace
    forcer: bool = False

    @model_validator(mode="after")
    def _heures(self):
        if self.heure_fin <= self.heure_debut:
            raise ValueError("L'heure de fin doit suivre l'heure de début")
        return self


class AnnonceCreate(BaseModel):
    section_id: uuid.UUID
    classe_id: uuid.UUID | None = None  # vide = toute la section
    cible: CibleAnnonce = CibleAnnonce.TOUS
    titre: str = Field(min_length=3, max_length=150)
    message: str = Field(min_length=3, max_length=2000)


class AnnonceRead(LectureBase):
    id: uuid.UUID
    section_code: str
    classe_nom: str | None = None
    cible: CibleAnnonce
    titre: str
    message: str
    auteur_nom: str | None = None
    created_at: datetime
    nb_destinataires: int | None = None  # renseigné à la création


class LigneAbsences(BaseModel):
    etudiant_id: uuid.UUID
    nom_complet: str
    classe_nom: str
    section_code: str
    seances: int
    presents: int
    absents: int
    excuses: int
    taux_presence: float | None = None


class RapportAbsences(BaseModel):
    du: date
    au: date
    seuil: int
    total_etudiants: int
    lignes: list[LigneAbsences]


class SeanceDirect(BaseModel):
    id: uuid.UUID
    code_cours: str
    intitule: str
    classe_nom: str
    section_code: str
    professeur_nom: str | None = None
    heure_debut_prevue: time
    heure_fin_prevue: time
    statut: StatutSeance
    ouverte_le: datetime | None = None
    presents: int = 0
    attendus: int = 0


class SuiviDirect(BaseModel):
    maintenant: datetime
    en_cours: list[SeanceDirect]
    a_venir: list[SeanceDirect]
    non_lancees: list[SeanceDirect]  # heure de début dépassée, séance pas encore ouverte
