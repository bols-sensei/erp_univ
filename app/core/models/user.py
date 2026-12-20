"""Table Utilisateurs UNIQUE, partagée par tous les modules."""
from datetime import datetime
from typing import TYPE_CHECKING

import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.core.models.role import Role, utilisateur_roles

if TYPE_CHECKING:
    from app.core.models.token import RefreshToken


class Utilisateur(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "core_utilisateurs"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    # Hash Argon2. NULL tant que le professeur invité n'a pas activé son compte.
    mot_de_passe_hash: Mapped[str | None] = mapped_column(String(255))

    # Identité (système Nom / Post-nom / Prénom en usage en RDC)
    nom: Mapped[str] = mapped_column(String(100))
    postnom: Mapped[str | None] = mapped_column(String(100))
    prenom: Mapped[str] = mapped_column(String(100))
    telephone: Mapped[str | None] = mapped_column(String(30))

    est_actif: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Identité confirmée (étudiant : triplet trouvé en base de référence ; professeur : invitation activée)
    est_verifie: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Classe/salle choisie à l'inscription (étudiants)
    classe_salle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core_classes_salles.id", ondelete="SET NULL"), index=True
    )
    derniere_connexion: Mapped[datetime | None]

    # selectin : les rôles sont toujours chargés avec l'utilisateur (nécessaires aux contrôles d'accès)
    roles: Mapped[list[Role]] = relationship(
        secondary=utilisateur_roles, back_populates="utilisateurs", lazy="selectin"
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="utilisateur", cascade="all, delete-orphan", lazy="raise"
    )

    @property
    def codes_roles(self) -> list[str]:
        return [r.code for r in self.roles]
