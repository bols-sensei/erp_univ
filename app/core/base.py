"""Base déclarative SQLAlchemy 2.0 partagée par le noyau ET tous les modules."""
import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Enum, MetaData, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Convention de nommage : indispensable pour des migrations Alembic propres
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


class UUIDPrimaryKeyMixin:
    """Clé primaire UUID (pas d'énumération possible, sûr pour une API publique)."""
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    """Dates de création / modification gérées côté base."""
    # Valeurs calculées côté Python : disponibles immédiatement après flush (pas de refresh async nécessaire)
    created_at: Mapped[datetime] = mapped_column(default=maintenant, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant, server_default=func.now())


def colonne_enum(enum_cls: type[enum.Enum], longueur: int = 30) -> Enum:
    """Enum stocké en VARCHAR (pas d'ENUM natif PostgreSQL → migrations beaucoup plus simples)."""
    return Enum(
        enum_cls, native_enum=False, length=longueur,
        values_callable=lambda e: [m.value for m in e],
    )
