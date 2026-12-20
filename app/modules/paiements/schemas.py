import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.schemas.base import LectureBase
from app.modules.paiements.enums import MAX_TRANCHES, NIVEAUX, SESSIONS, Periodicite, StatutPaiement

MONTANT_MAX = Decimal("1000000")


# ----------------------------------------------------------------------------- catalogue des frais (administration)
class TrancheIn(BaseModel):
    montant: Decimal = Field(gt=0, le=MONTANT_MAX, decimal_places=2)
    date_limite: date | None = None


class FraisCreate(BaseModel):
    nom: str = Field(min_length=3, max_length=100)
    modalites: str = Field(default="", max_length=2000)             # toutes les modalités, en texte libre
    niveaux: list[str] = []                                          # vide = tous les niveaux
    periodicite: Periodicite = Periodicite.ANNEE
    montant_libre: bool = False                                      # montant saisi par le caissier (autres frais)
    tranches: list[TrancheIn] = Field(default=[], max_length=MAX_TRANCHES)
    est_actif: bool = True

    @field_validator("niveaux")
    @classmethod
    def _niveaux(cls, v: list[str]) -> list[str]:
        v = sorted({n.strip().upper() for n in v})
        if any(n not in NIVEAUX for n in v):
            raise ValueError(f"Niveaux possibles : {', '.join(NIVEAUX)}")
        return v

    @model_validator(mode="after")
    def _coherence(self):
        if self.montant_libre and self.tranches:
            raise ValueError("Un frais à montant libre n'a pas de tranches")
        if not self.montant_libre and not self.tranches:
            raise ValueError("Indiquez au moins une tranche (ou choisissez le montant libre)")
        return self


class TrancheRead(LectureBase):
    numero: int
    montant: Decimal
    date_limite: date | None = None


class FraisRead(LectureBase):
    id: uuid.UUID
    nom: str
    modalites: str
    niveaux: list[str]
    periodicite: Periodicite
    montant_libre: bool
    est_actif: bool
    tranches: list[TrancheRead]
    total: Decimal
    utilise: bool = False   # déjà des reçus : montants et tranches verrouillés


# ----------------------------------------------------------------------------- paiements
class PaiementCreate(BaseModel):
    etudiant_id: uuid.UUID
    frais_id: uuid.UUID
    session: Literal["S1", "S2"] | None = None                                          # obligatoire pour un frais « à chaque semestre »
    montant: Decimal | None = Field(default=None, gt=0, le=MONTANT_MAX, decimal_places=2)  # uniquement pour un frais à montant libre
    date_paiement: date | None = None                                                    # défaut : aujourd'hui
    annee_academique: str | None = Field(default=None, pattern=r"^\d{4}-\d{4}$")         # défaut : année courante de l'étudiant
    reference_transaction: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=60)                                # précision libre (frais à montant libre)


class AnnulationPaiement(BaseModel):
    motif: str = Field(min_length=3, max_length=300)


class PaiementRead(LectureBase):
    id: uuid.UUID
    numero_recu: str
    etudiant_id: uuid.UUID
    etudiant_nom: str
    classe_nom: str | None = None
    niveau: str | None = None
    section_code: str | None = None
    annee_academique: str
    frais_id: uuid.UUID | None = None
    frais_nom: str | None = None
    session_code: str = ""
    tranche_numero: int | None = None
    nb_tranches: int | None = None
    description: str
    montant: Decimal
    devise: str
    date_paiement: date
    reference_transaction: str | None = None
    statut: StatutPaiement
    motif_annulation: str | None = None
    annule_le: datetime | None = None
    created_at: datetime
    enregistre_par_nom: str | None = None


class PaiementListe(BaseModel):
    total: int
    total_valide: Decimal            # somme des reçus VALIDES correspondant aux filtres
    items: list[PaiementRead]


# ----------------------------------------------------------------------------- situation d'un étudiant
class TrancheEtat(BaseModel):
    numero: int
    montant: Decimal
    date_limite: date | None = None
    statut: Literal["paye", "a_payer", "bloque"]   # « bloque » : la tranche précédente n'est pas encore payée
    en_retard: bool = False
    recu_id: uuid.UUID | None = None


class LigneFrais(BaseModel):
    frais_id: uuid.UUID
    nom: str
    modalites: str
    periodicite: Periodicite
    session: str | None = None
    montant_libre: bool = False
    total: Decimal
    paye: Decimal
    reste: Decimal
    solde: bool
    prochaine_tranche: int | None = None
    tranches: list[TrancheEtat]


class SituationEtudiant(BaseModel):
    etudiant_id: uuid.UUID
    nom_complet: str
    classe_nom: str | None = None
    niveau: str | None = None
    annee_academique: str | None = None
    lignes: list[LigneFrais] = []
    total_du: Decimal = Decimal("0")
    total_paye: Decimal = Decimal("0")
    reste: Decimal = Decimal("0")
    paiements: list[PaiementRead] = []


class EtudiantRecherche(BaseModel):
    utilisateur_id: uuid.UUID
    nom_complet: str
    email: str | None = None
    classe_nom: str | None = None
    niveau: str | None = None
    section_code: str | None = None
    annee_academique: str | None = None


class VerificationRead(BaseModel):
    """Page publique du QR du reçu : le strict nécessaire, nom de l'étudiant abrégé."""
    valide: bool
    statut: StatutPaiement
    numero_recu: str
    date_paiement: date
    montant: Decimal
    devise: str
    description: str
    annee_academique: str
    etudiant: str
    annule_le: datetime | None = None
