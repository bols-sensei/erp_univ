"""Schémas Pydantic : authentification JWT, inscription, invitations, alertes."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field

from app.core.models.alerte import StatutAlerte, TypeAlerteInscription
from app.core.schemas.base import LectureBase, MotDePasse
from app.core.schemas.user import UtilisateurRead


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # durée de vie de l'access token, en secondes


class InscriptionEtudiant(BaseModel):
    """Auto-inscription : identité vérifiée contre la base de référence, classe/salle choisie par l'étudiant."""
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
    email: EmailStr
    mot_de_passe: MotDePasse
    classe_salle_id: uuid.UUID


class InscriptionReponse(BaseModel):
    utilisateur: UtilisateurRead
    identite_verifiee: bool
    message: str


class InvitationCreate(BaseModel):
    """La Section invite un professeur : l'identité est saisie par la Section."""
    email: EmailStr
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    postnom: str | None = Field(default=None, max_length=100)
    contexte: dict[str, Any] | None = None  # données libres pour les modules (ex. section_id)


class InvitationRead(LectureBase):
    id: uuid.UUID
    email: EmailStr
    role_code: str
    expire_le: datetime
    utilise_le: datetime | None = None


class InvitationCreee(InvitationRead):
    """Réponse à la création : le jeton n'est montré qu'UNE fois (seul son hash est stocké)."""
    jeton: str
    lien_activation: str


class ActivationProfesseur(BaseModel):
    jeton: str
    mot_de_passe: MotDePasse


class AlerteInscriptionRead(LectureBase):
    id: uuid.UUID
    type: TypeAlerteInscription
    statut: StatutAlerte
    message: str
    utilisateur_id: uuid.UUID | None = None
    classe_salle_id: uuid.UUID | None = None
    donnees: dict[str, Any] | None = None
    created_at: datetime
    resolu_le: datetime | None = None
