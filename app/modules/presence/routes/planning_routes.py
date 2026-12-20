"""Planning avancé (Section) : séances réelles, conflits, annulation, remplacement, rattrapage."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Perimetre, get_db, get_perimetre, get_perimetre_section
from app.modules.presence.schemas import (AnnulationRequest, ConflitPaire, RattrapageRequest, RemplacementRequest,
                                          SeancePlanning)
from app.modules.presence.services import planning_avance as svc

router = APIRouter(prefix="/planning", tags=["planning avancé"])


@router.get("/seances", response_model=list[SeancePlanning])
async def seances(du: date, au: date, classe_id: uuid.UUID | None = None, professeur_id: uuid.UUID | None = None,
                  p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Séances réelles de la période (35 jours max), avec statut, remplaçant, rattrapage et conflit."""
    return await svc.lister_seances(db, p, du, au, classe_id, professeur_id)


@router.get("/conflits", response_model=list[ConflitPaire])
async def conflits(du: date, au: date, p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    svc._verifier_periode(du, au)
    return await svc.lister_conflits(db, p, du, au)


@router.post("/seances/{seance_id}/annuler", response_model=SeancePlanning)
async def annuler(seance_id: uuid.UUID, data: AnnulationRequest, p: Perimetre = Depends(get_perimetre_section),
                  db: AsyncSession = Depends(get_db)):
    return await svc.annuler(db, p, seance_id, data.motif)


@router.post("/seances/{seance_id}/remplacer", response_model=SeancePlanning)
async def remplacer(seance_id: uuid.UUID, data: RemplacementRequest, p: Perimetre = Depends(get_perimetre_section),
                    db: AsyncSession = Depends(get_db)):
    return await svc.remplacer(db, p, seance_id, data.professeur_id, data.forcer)


@router.post("/rattrapages", response_model=SeancePlanning, status_code=201)
async def rattrapage(data: RattrapageRequest, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    return await svc.creer_rattrapage(db, p, data)
