"""Environnement Alembic asynchrone — découvre automatiquement les modèles du noyau et des modules actifs."""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.base import Base
from app.core.config import settings
from app.core.modules import charger_modeles

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)

charger_modeles()  # importe core + modèles de chaque module actif
target_metadata = Base.metadata


def _configurer(connection=None, url=None):
    context.configure(
        connection=connection, url=url, target_metadata=target_metadata,
        compare_type=True, literal_binds=connection is None,
    )


def run_migrations_offline() -> None:
    _configurer(url=settings.DATABASE_URL)
    with context.begin_transaction():
        context.run_migrations()


def _executer(connection) -> None:
    _configurer(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.connect() as conn:
        await conn.run_sync(_executer)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
