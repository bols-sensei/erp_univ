"""Alertes générées à l'inscription (destinées à la Section)."""
import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, UUIDPrimaryKeyMixin, colonne_enum, maintenant
from app.core.models.classe import ClasseSalle
from app.core.models.user import Utilisateur


class TypeAlerteInscription(str, enum.Enum):
    NOM_INCOHERENT = "NOM_INCOHERENT"  # Nom/Prénom/Post-nom absent de la base de référence
    QUOTA_DEPASSE = "QUOTA_DEPASSE"    # tentative d'inscription bloquée par le quota


class StatutAlerte(str, enum.Enum):
    EN_ATTENTE = "en_attente"
    RESOLU = "resolu"


class AlerteInscription(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "core_alertes_inscription"
    __table_args__ = (Index("ix_core_alerte_statut_type", "statut", "type"),)

    # Nullable : pour QUOTA_DEPASSE aucun compte n'a été créé (l'identité est dans `donnees`)
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core_utilisateurs.id", ondelete="CASCADE"), index=True
    )
    classe_salle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_classes_salles.id", ondelete="SET NULL"))
    type: Mapped[TypeAlerteInscription] = mapped_column(colonne_enum(TypeAlerteInscription))
    statut: Mapped[StatutAlerte] = mapped_column(colonne_enum(StatutAlerte), default=StatutAlerte.EN_ATTENTE)
    message: Mapped[str] = mapped_column(String(500))
    donnees: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(default=maintenant)
    resolu_le: Mapped[datetime | None]
    resolu_par_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))

    utilisateur: Mapped[Utilisateur | None] = relationship(foreign_keys=[utilisateur_id], lazy="raise")
    classe_salle: Mapped[ClasseSalle | None] = relationship(lazy="raise")
