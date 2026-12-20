"""Annonces de la Section (diffusées aux étudiants et/ou professeurs d'une section ou d'une classe)."""
import uuid

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, colonne_enum
from app.modules.presence.enums import CibleAnnonce


class Annonce(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "presence_annonces"
    __table_args__ = (Index("ix_presence_annonce_section_date", "section_id", "created_at"),)

    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("presence_sections.id", ondelete="CASCADE"))
    classe_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("presence_classes.id", ondelete="CASCADE"))  # NULL = toute la section
    auteur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="SET NULL"))
    cible: Mapped[CibleAnnonce] = mapped_column(colonne_enum(CibleAnnonce), default=CibleAnnonce.TOUS)
    titre: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(String(2000))
