"""Section : rapports d'absences (JSON, Excel, PDF) et suivi en direct. Lecture seule."""
import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import Perimetre, get_db, get_perimetre
from app.modules.presence.schemas import RapportAbsences, SuiviDirect
from app.modules.presence.services import rapports
from app.modules.presence.services.contexte import maintenant_local

router = APIRouter(tags=["rapports"])


def _periode(du: date | None, au: date | None) -> tuple[date, date]:
    au = au or maintenant_local().date()
    du = du or au - timedelta(days=30)
    if du > au or (au - du).days > 366:
        raise HTTPException(422, "Période invalide (366 jours au plus)")
    return du, au


@router.get("/rapports/absences", response_model=RapportAbsences)
async def rapport_absences(du: date | None = None, au: date | None = None, seuil: int = Query(3, ge=1, le=200),
                           classe_id: uuid.UUID | None = None, section_id: uuid.UUID | None = None,
                           p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    du, au = _periode(du, au)
    return await rapports.absences(db, p, du, au, seuil, classe_id, section_id)


@router.get("/rapports/absences/export")
async def exporter_absences(format: Literal["xlsx", "pdf"] = "xlsx", du: date | None = None, au: date | None = None,
                            seuil: int = Query(3, ge=1, le=200), classe_id: uuid.UUID | None = None, section_id: uuid.UUID | None = None,
                            p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    du, au = _periode(du, au)
    r = await rapports.absences(db, p, du, au, seuil, classe_id, section_id)
    contenu, mime = ((rapports.vers_xlsx(r), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet") if format == "xlsx"
                     else (rapports.vers_pdf(r), "application/pdf"))
    return Response(contenu, media_type=mime, headers={"Content-Disposition": f'attachment; filename="absences_{du}_{au}.{format}"'})


@router.get("/direct", response_model=SuiviDirect)
async def direct(p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    """Séances ouvertes en ce moment (compteurs de présence), à venir aujourd'hui, et non lancées malgré l'heure."""
    return await rapports.suivi_direct(db, p)
