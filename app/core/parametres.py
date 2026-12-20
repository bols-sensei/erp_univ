"""Paramètres de l'application réglables depuis l'écran administrateur (périmètre GPS, ouverture des séances).

Valeurs par défaut = fichier .env ; une valeur enregistrée en base la remplace. Cache mémoire de 20 s par processus :
un pointage ne coûte pas une requête de plus, et un changement est pris en compte partout en moins de 20 s.
"""
import time
from dataclasses import asdict, dataclass

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core.config import settings
from app.core.models import Parametre, Utilisateur

TTL_S = 20


@dataclass(frozen=True)
class Parametres:
    gps_latitude: float
    gps_longitude: float
    gps_rayon_metres: int
    ouverture_avant_minutes: int


class ParametresUpdate(BaseModel):
    gps_latitude: float | None = Field(default=None, ge=-90, le=90)
    gps_longitude: float | None = Field(default=None, ge=-180, le=180)
    gps_rayon_metres: int | None = Field(default=None, ge=10, le=5000)
    ouverture_avant_minutes: int | None = Field(default=None, ge=0, le=120)


def _defauts() -> dict:
    return {"gps_latitude": settings.GPS_LATITUDE, "gps_longitude": settings.GPS_LONGITUDE, "gps_rayon_metres": settings.GPS_RAYON_METRES,
            "ouverture_avant_minutes": settings.OUVERTURE_AVANT_MINUTES}


_cache: tuple[float, Parametres] | None = None


def invalider() -> None:
    global _cache
    _cache = None


async def charger(db: AsyncSession) -> Parametres:
    global _cache
    if _cache and time.monotonic() - _cache[0] < TTL_S:
        return _cache[1]
    valeurs = _defauts()
    for p in (await db.execute(select(Parametre))).scalars():
        if p.cle in valeurs:
            valeurs[p.cle] = p.valeur
    _cache = (time.monotonic(), Parametres(**valeurs))
    return _cache[1]


async def enregistrer(db: AsyncSession, data: ParametresUpdate, par: Utilisateur) -> Parametres:
    for cle, valeur in data.model_dump(exclude_none=True).items():
        ins = insert(Parametre).values(cle=cle, valeur=valeur, updated_at=maintenant(), updated_by_id=par.id)
        await db.execute(ins.on_conflict_do_update(index_elements=["cle"], set_={"valeur": valeur, "updated_at": maintenant(), "updated_by_id": par.id}))
    await db.flush()
    invalider()
    return await charger(db)


def en_dict(p: Parametres) -> dict:
    return asdict(p)
