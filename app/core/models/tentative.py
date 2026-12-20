"""Échecs de connexion par clé (« email:… » ou « ip:… ») : limitation des tentatives, partagée entre workers."""
from datetime import datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.base import Base


class TentativeConnexion(Base):
    __tablename__ = "core_tentatives_connexion"

    cle: Mapped[str] = mapped_column(String(320), primary_key=True)
    echecs: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    debut: Mapped[datetime]  # début de la fenêtre de comptage
    bloque_jusqua: Mapped[datetime | None]
