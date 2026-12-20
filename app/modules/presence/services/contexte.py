"""Contexte temporel et académique partagé par les services du module Présence."""
import math
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.presence.models import AnneeAcademique, Classe, Semestre


def maintenant_local() -> datetime:
    """Heure actuelle dans le fuseau de l'université (les horaires de cours sont des heures locales)."""
    return datetime.now(ZoneInfo(settings.TIMEZONE))


def distance_metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance de Haversine entre deux points GPS, en mètres."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


async def annee_courante(db: AsyncSession) -> AnneeAcademique | None:
    return (await db.execute(select(AnneeAcademique).where(AnneeAcademique.est_courante.is_(True)))).scalar_one_or_none()


async def semestre_du_jour(db: AsyncSession, annee_id: uuid.UUID, jour: date) -> Semestre | None:
    return (await db.execute(
        select(Semestre).where(Semestre.annee_id == annee_id, Semestre.date_debut <= jour, Semestre.date_fin >= jour)
    )).scalar_one_or_none()


async def classe_de_salle(db: AsyncSession, classe_salle_id: uuid.UUID, annee_id: uuid.UUID) -> Classe | None:
    return (await db.execute(
        select(Classe).where(Classe.classe_salle_id == classe_salle_id, Classe.annee_id == annee_id)
    )).scalar_one_or_none()
