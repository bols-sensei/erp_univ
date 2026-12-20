"""Classe/Salle : table minimale du noyau portant le QUOTA d'inscription."""
from datetime import datetime

import uuid

from sqlalchemy import Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ClasseSalle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "core_classes_salles"
    __table_args__ = (
        CheckConstraint("quota_max >= 0", name="quota_max_positif"),
        CheckConstraint("quota_actuel >= 0", name="quota_actuel_positif"),
    )

    nom: Mapped[str] = mapped_column(String(100), unique=True)  # ex. « L1 AP A »
    quota_max: Mapped[int] = mapped_column(Integer)
    # Compteur incrémenté de façon ATOMIQUE (UPDATE conditionnel) à chaque inscription : pas de dépassement
    # possible même avec des centaines d'inscriptions simultanées.
    quota_actuel: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Drapeau de déblocage posé par la Section : les inscriptions passent malgré le quota atteint
    quota_debloque: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    quota_debloque_le: Mapped[datetime | None]
    # Périmètre propriétaire (pour la Présence : la section). NULL = pas encore rattachée.
    perimetre_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    est_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
