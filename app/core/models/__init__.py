"""Import de tous les modèles du noyau (nécessaire pour la résolution des relations et Alembic)."""
from app.core.models.alerte import AlerteInscription, StatutAlerte, TypeAlerteInscription
from app.core.models.classe import ClasseSalle
from app.core.models.invitation import Invitation
from app.core.models.notification import Notification
from app.core.models.perimetre import perimetres_utilisateur
from app.core.models.systeme import JournalAudit, Parametre
from app.core.models.role import ROLES_NOYAU, Role, RoleCode, utilisateur_roles
from app.core.models.tentative import TentativeConnexion
from app.core.models.token import RefreshToken
from app.core.models.user import Utilisateur

__all__ = [
    "AlerteInscription", "ClasseSalle", "Invitation", "JournalAudit", "Notification", "Parametre", "ROLES_NOYAU", "perimetres_utilisateur", "RefreshToken", "Role", "RoleCode",
    "StatutAlerte", "TentativeConnexion", "TypeAlerteInscription", "Utilisateur", "utilisateur_roles",
]
