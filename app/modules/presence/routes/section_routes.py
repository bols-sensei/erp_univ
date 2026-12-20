"""Section : statistiques et alertes. Lecture seule : la Section ne modifie jamais les présences."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core.dependencies import Perimetre, get_db, get_perimetre, get_perimetre_section
from app.modules.presence.enums import StatutPresence, StatutSeance
from app.core.models import Utilisateur
from app.modules.presence.models import AlerteSection, Classe, Cours, PresenceEtudiant, PresenceProfesseur, Seance, Section
from app.modules.presence.schemas import AlerteRead, StatClasse, StatProfesseur, Statistiques
from app.modules.presence.services.contexte import maintenant_local
from app.modules.presence.services.seances import PRESENTS

router = APIRouter()


@router.get("/statistiques", response_model=Statistiques)
async def statistiques(jours: int = Query(30, ge=1, le=365), p: Perimetre = Depends(get_perimetre), db: AsyncSession = Depends(get_db)):
    depuis = maintenant_local().date() - timedelta(days=jours)
    PE = PresenceEtudiant
    classes = (await db.execute(
        select(Classe.nom, Section.code, func.count(func.distinct(Seance.id)),
               func.count(case((PE.statut.in_(PRESENTS), 1))), func.count(case((PE.statut == StatutPresence.ABSENT, 1))))
        .select_from(Seance).join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .join(Section, Section.id == Classe.section_id).outerjoin(PE, PE.seance_id == Seance.id)
        .where(Seance.statut == StatutSeance.CLOTUREE, Seance.date_seance >= depuis, p.condition(Classe.section_id))
        .group_by(Classe.id, Classe.nom, Section.code).order_by(Classe.nom))).all()
    profs = (await db.execute(
        select(Utilisateur.id, Utilisateur.prenom, Utilisateur.nom, func.count())
        .select_from(PresenceProfesseur).join(Seance, Seance.id == PresenceProfesseur.seance_id)
        .join(Utilisateur, Utilisateur.id == PresenceProfesseur.professeur_id)
        .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .where(PresenceProfesseur.statut == StatutPresence.ABSENT, Seance.date_seance >= depuis, p.condition(Classe.section_id))
        .group_by(Utilisateur.id, Utilisateur.prenom, Utilisateur.nom).order_by(func.count().desc()).limit(20))).all()
    return Statistiques(
        depuis=depuis,
        classes=[StatClasse(classe_nom=n, section_code=sc, seances=s, presents=p, absents=a,
                            taux_presence=round(100 * p / (p + a), 1) if p + a else None) for n, sc, s, p, a in classes],
        professeurs_absents=[StatProfesseur(professeur_id=i, nom=f"{pr} {n}", absences=c) for i, pr, n, c in profs])


@router.get("/alertes", response_model=list[AlerteRead])
async def alertes(lue: bool | None = False, limit: int = Query(50, ge=1, le=200), p: Perimetre = Depends(get_perimetre),
                  db: AsyncSession = Depends(get_db)):
    q = select(AlerteSection).where(p.condition(AlerteSection.section_id)).order_by(AlerteSection.created_at.desc()).limit(limit)
    if lue is not None:
        q = q.where(AlerteSection.lue.is_(lue))
    return (await db.execute(q)).scalars().all()


@router.post("/alertes/{alerte_id}/lue", response_model=AlerteRead)
async def marquer_lue(alerte_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    a = await db.get(AlerteSection, alerte_id)
    if a is None or not p.autorise(a.section_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alerte introuvable")
    a.lue, a.lue_le = True, maintenant()
    await db.commit()
    return a
