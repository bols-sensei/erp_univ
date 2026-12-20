"""Suivi des présences par cours et par étudiant : professeurs (leurs cours) et section (leurs sections)."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, require_role
from app.core.models import RoleCode, Utilisateur
from app.modules.presence.schemas import CoursSuivi, FicheEtudiant, SuiviCours
from app.modules.presence.services import suivi

router = APIRouter(prefix="/suivi", tags=["suivi des présences"])
exige_suivi = require_role([RoleCode.PROFESSEUR, RoleCode.SECTION, RoleCode.ADMIN])


@router.get("/cours", response_model=list[CoursSuivi])
async def mes_cours(du: date | None = None, au: date | None = None, user: Utilisateur = Depends(exige_suivi), db: AsyncSession = Depends(get_db)):
    """Cours de l'année en cours dans mon champ d'action, avec taux de présence (séances clôturées de la période)."""
    return await suivi.lister_cours(db, await suivi.portee_de(db, user), du, au)


@router.get("/cours/{cours_id}", response_model=SuiviCours)
async def etudiants_du_cours(cours_id: uuid.UUID, du: date | None = None, au: date | None = None, user: Utilisateur = Depends(exige_suivi),
                             db: AsyncSession = Depends(get_db)):
    """Chaque étudiant de la classe : présences, absences, excusés et taux sur ce cours (les plus absents d'abord)."""
    return await suivi.suivi_cours(db, await suivi.portee_de(db, user), cours_id, du, au)


@router.get("/etudiants/{etudiant_id}", response_model=FicheEtudiant)
async def fiche(etudiant_id: uuid.UUID, du: date | None = None, au: date | None = None, user: Utilisateur = Depends(exige_suivi),
                db: AsyncSession = Depends(get_db)):
    """Fiche d'un étudiant : cours par cours, séance par séance, limitée à mon champ d'action."""
    return await suivi.fiche_etudiant(db, await suivi.portee_de(db, user), etudiant_id, du, au)
