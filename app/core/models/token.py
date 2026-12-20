"""Refresh tokens persistés : rotation + révocation (déconnexion, vol de jeton)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base import Base, UUIDPrimaryKeyMixin
from app.core.models.user import Utilisateur


class RefreshToken(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "core_refresh_tokens"
    __table_args__ = (Index("ix_refresh_utilisateur_actif", "utilisateur_id", "revoque_le"),)

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core_utilisateurs.id", ondelete="CASCADE"))
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # identifiant du JWT
    # SHA-256 du jeton : on ne stocke jamais le jeton brut (une fuite de base ne permet pas de l'utiliser)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    famille_id: Mapped[uuid.UUID] = mapped_column(index=True)  # détection de réutilisation après rotation
    cree_le: Mapped[datetime] = mapped_column(server_default=func.now())
    expire_le: Mapped[datetime]
    est_revoque: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    revoque_le: Mapped[datetime | None]
    remplace_par_jti: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    adresse_ip: Mapped[str | None] = mapped_column(String(45))

    utilisateur: Mapped[Utilisateur] = relationship(back_populates="refresh_tokens", lazy="raise")
