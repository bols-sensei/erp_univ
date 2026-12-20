"""Notifications internes (cloche de l'application) : une ligne par destinataire."""
import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "core_notifications"
    __table_args__ = (Index("ix_core_notification_user_lue", "utilisateur_id", "lue_le", "created_at"),)

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(30))  # annonce, seance_annulee, seance_remplacee, rattrapage…
    titre: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(String(500))
    lien: Mapped[str | None] = mapped_column(String(200))  # route de l'application, ex. « #/annonces »
    lue_le: Mapped[datetime | None]
