"""Schémas Pydantic : configuration académique, séances, roster, historique, statistiques."""
import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, Field, model_validator

from app.core.schemas.base import LectureBase
from app.modules.presence.enums import ModeAppel, ModePointage, StatutPresence, StatutSeance
from app.modules.presence.schemas.academique import SemestreRead


class SemestreInline(BaseModel):
    numero: int = Field(ge=1, le=2)
    date_debut: date
    date_fin: date


class AnneeCreate(BaseModel):
    libelle: str = Field(pattern=r"^\d{4}-\d{4}$", examples=["2026-2027"])
    date_debut: date
    date_fin: date
    est_courante: bool = False
    semestres: list[SemestreInline] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def _coherence(self):
        if self.date_fin <= self.date_debut:
            raise ValueError("date_fin doit être postérieure à date_debut")
        if len({s.numero for s in self.semestres}) != len(self.semestres):
            raise ValueError("Numéros de semestre en double")
        for s in self.semestres:
            if s.date_fin <= s.date_debut:
                raise ValueError(f"Semestre {s.numero} : dates incohérentes")
        return self


class AnneeDetail(LectureBase):
    id: uuid.UUID
    libelle: str
    date_debut: date
    date_fin: date
    est_courante: bool
    semestres: list[SemestreRead] = []


class GenerationSeances(BaseModel):
    date_debut: date
    date_fin: date

    @model_validator(mode="after")
    def _plage(self):
        if self.date_fin < self.date_debut or (self.date_fin - self.date_debut).days > 62:
            raise ValueError("Plage de dates invalide (62 jours maximum)")
        return self


class SeanceJour(LectureBase):
    """Séance du jour affichée au professeur."""
    id: uuid.UUID
    date_seance: date
    heure_debut_prevue: time
    heure_fin_prevue: time
    statut: StatutSeance
    mode_appel: ModeAppel | None = None
    code_pointage: str | None = None
    liste_validee: bool
    code_cours: str
    intitule: str
    classe_nom: str
    section_code: str
    couleur: str | None = None
    nb_presents: int = 0
    est_rattrapage: bool = False
    motif_annulation: str | None = None


class SeanceLancee(LectureBase):
    id: uuid.UUID
    statut: StatutSeance
    mode_appel: ModeAppel | None = None
    code_pointage: str | None = None
    qr_payload: str | None = None  # à encoder en QR : « <seance_id>:<code> »
    ouverte_le: datetime | None = None


class LigneRoster(BaseModel):
    etudiant_id: uuid.UUID
    nom: str
    postnom: str | None = None
    prenom: str
    statut: StatutPresence | None = None
    mode_pointage: ModePointage | None = None
    pointe_le: datetime | None = None
    gps_valide: bool | None = None


class Roster(BaseModel):
    seance_id: uuid.UUID
    statut_seance: StatutSeance
    presents: int
    total: int
    lignes: list[LigneRoster]


class ResultatValidation(BaseModel):
    seance_id: uuid.UUID
    presents: int
    absents: int
    total: int


class PointageReponse(LectureBase):
    seance_id: uuid.UUID
    statut: StatutPresence
    mode_pointage: ModePointage
    pointe_le: datetime
    distance_metres: float | None = None


class ProchainCours(BaseModel):
    cours_id: uuid.UUID
    code_cours: str
    intitule: str
    professeur_nom: str | None = None
    date: date
    heure_debut: time
    heure_fin: time
    en_cours: bool
    seance_id: uuid.UUID | None = None
    seance_ouverte: bool = False


class HistoriqueItem(BaseModel):
    seance_id: uuid.UUID
    date_seance: date
    heure_debut: time
    code_cours: str
    intitule: str
    statut: StatutPresence
    mode_pointage: ModePointage


class Historique(BaseModel):
    total: int
    presents: int
    absents: int
    taux_presence: float | None = None  # pourcentage de présence (excusés non comptés)
    items: list[HistoriqueItem]


class StatClasse(BaseModel):
    classe_nom: str
    section_code: str
    seances: int
    presents: int
    absents: int
    taux_presence: float | None = None


class StatProfesseur(BaseModel):
    professeur_id: uuid.UUID
    nom: str
    absences: int


class Statistiques(BaseModel):
    depuis: date
    classes: list[StatClasse]
    professeurs_absents: list[StatProfesseur]


class SeanceHistorique(BaseModel):
    """Séance passée du professeur avec son bilan."""
    id: uuid.UUID
    date_seance: date
    heure_debut_prevue: time
    heure_fin_prevue: time
    statut: StatutSeance
    code_cours: str
    intitule: str
    classe_nom: str
    section_code: str
    couleur: str | None = None
    presents: int = 0
    absents: int = 0
    total: int = 0


class HistoriqueProfesseur(BaseModel):
    items: list[SeanceHistorique]
    total: int
    non_lancees: int  # séances où le professeur est marqué absent automatiquement
