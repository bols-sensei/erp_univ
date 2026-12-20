from app.core.schemas.auth import (ActivationProfesseur, AlerteInscriptionRead, InscriptionEtudiant,
                                   InscriptionReponse, InvitationCreate, InvitationCreee, InvitationRead,
                                   RefreshRequest, TokenPair)
from app.core.schemas.classe import ClasseSalleCreate, ClasseSalleQuotaUpdate, ClasseSalleRead
from app.core.schemas.compte import ActifUpdate, CompteItem, CompteUpdate, ComptePage, NouveauMotDePasse
from app.core.schemas.etudiant import EtudiantItem, EtudiantPage
from app.core.schemas.user import CompteCreate, RoleRead, UtilisateurRead, UtilisateurUpdate

__all__ = [
    "ActifUpdate", "ActivationProfesseur", "CompteItem", "CompteUpdate", "ComptePage", "NouveauMotDePasse", "AlerteInscriptionRead", "ClasseSalleCreate", "ClasseSalleQuotaUpdate",
    "ClasseSalleRead", "CompteCreate", "EtudiantItem", "EtudiantPage", "InscriptionEtudiant", "InscriptionReponse", "InvitationCreate",
    "InvitationCreee", "InvitationRead", "RefreshRequest", "RoleRead", "TokenPair", "UtilisateurRead",
    "UtilisateurUpdate",
]
