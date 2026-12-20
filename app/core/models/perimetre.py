"""Périmètres d'un utilisateur (cloisonnement). Le noyau ignore ce qu'est un périmètre : pour le module Présence,
c'est une section. Un responsable de section ne voit et ne gère que les données de ses périmètres."""
from sqlalchemy import Column, ForeignKey, Table
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.core.base import Base

perimetres_utilisateur = Table(
    "core_perimetres_utilisateur",
    Base.metadata,
    Column("utilisateur_id", ForeignKey("core_utilisateurs.id", ondelete="CASCADE"), primary_key=True),
    Column("perimetre_id", PG_UUID(as_uuid=True), primary_key=True),
)
