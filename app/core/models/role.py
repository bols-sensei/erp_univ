"""Rôles et table d'association Utilisateur <-> Rôle (Many-to-Many)."""
import enum
from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.core.models.user import Utilisateur

class RoleCode(str, enum.Enum):
    """Rôles du noyau (RBAC). Les modules futurs peuvent en déclarer d'autres (ex. « caissier »)."""
    ETUDIANT = "etudiant"
    PROFESSEUR = "professeur"
    SECTION = "section"
    ADMIN = "admin"


# (libellé, description) — synchronisés en base au démarrage
ROLES_NOYAU: dict[RoleCode, tuple[str, str]] = {
    RoleCode.ETUDIANT: ("Étudiant", "S'inscrit lui-même et pointe sa présence"),
    RoleCode.PROFESSEUR: ("Professeur", "Compte créé sur invitation de la Section"),
    RoleCode.SECTION: ("Section", "Responsable de section : invitations, quotas, alertes"),
    RoleCode.ADMIN: ("Administrateur", "Accès complet au système"),
}

# Table d'association pure (sans attribut supplémentaire)
utilisateur_roles = Table(
    "core_utilisateur_roles",
    Base.metadata,
    Column("utilisateur_id", ForeignKey("core_utilisateurs.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("core_roles.id", ondelete="CASCADE"), primary_key=True),
)


class Role(UUIDPrimaryKeyMixin, Base):
    """Rôle applicatif. Chaque module déclare ses rôles (synchronisés au démarrage)."""
    __tablename__ = "core_roles"

    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)  # ex: "etudiant"
    libelle: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(255))
    module: Mapped[str | None] = mapped_column(String(50))  # module propriétaire (None = noyau)

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(
        secondary=utilisateur_roles, back_populates="roles", lazy="raise"
    )
