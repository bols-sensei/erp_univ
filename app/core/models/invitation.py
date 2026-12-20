"""Invitations génériques (ex : la section invite un professeur). Le contexte métier reste libre (JSONB)."""
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Invitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "core_invitations"

    email: Mapped[str] = mapped_column(String(255), index=True)
    role_code: Mapped[str] = mapped_column(String(50))  # rôle attribué à l'acceptation
    jeton_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256, jamais en clair
    expire_le: Mapped[datetime]
    utilise_le: Mapped[datetime | None]
    # Compte (inactif) créé en même temps que l'invitation ; activé quand le professeur choisit son mot de passe
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="CASCADE"))
    invite_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))
    # Données propres au module émetteur (ex : {"section_id": "...", "couleur": "#EF4444"})
    contexte: Mapped[dict[str, Any] | None]
    module: Mapped[str | None] = mapped_column(String(50))
