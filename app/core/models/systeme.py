"""Paramètres modifiables par l'administrateur et journal d'audit."""
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, UUIDPrimaryKeyMixin, maintenant


class Parametre(Base):
    """Paramètre clé/valeur (périmètre GPS, délais…). Les valeurs absentes retombent sur les défauts du code."""
    __tablename__ = "core_parametres"

    cle: Mapped[str] = mapped_column(String(60), primary_key=True)
    valeur: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))


class JournalAudit(UUIDPrimaryKeyMixin, Base):
    """Trace des actions sensibles : qui a fait quoi, sur quoi, quand."""
    __tablename__ = "core_journal_audit"
    __table_args__ = (Index("ix_core_audit_date", "created_at"), Index("ix_core_audit_action", "action"))

    acteur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"), index=True)
    acteur_nom: Mapped[str | None] = mapped_column(String(255))  # conservé même si le compte disparaît
    action: Mapped[str] = mapped_column(String(60))              # ex. « compte.desactive »
    cible_type: Mapped[str | None] = mapped_column(String(40))
    cible_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any] | None]
    adresse_ip: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(default=maintenant)
