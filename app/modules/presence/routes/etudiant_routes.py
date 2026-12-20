"""Espace Étudiant : emploi du temps, prochain cours, pointage QR/code + GPS, historique."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.dependencies import get_db, require_role
from app.core.models import RoleCode, Utilisateur
from app.modules.presence.enums import StatutPresence, StatutSeance
from app.modules.presence.models import (Classe, Cours, CreneauHoraire, PresenceEtudiant, ProfesseurSection, Seance, Section, Semestre)
from app.modules.presence.schemas import (EntreeEmploiDuTemps, Historique, HistoriqueItem, PointageReponse, PointageRequest, ProchainCours, SeancePlanning)
from app.modules.presence.services import planning_avance, seances
from app.modules.presence.services.contexte import annee_courante, classe_de_salle, maintenant_local
from app.modules.presence.services.seances import PRESENTS

router = APIRouter(prefix="/etudiant")
exige_etudiant = require_role([RoleCode.ETUDIANT])
_Prof = aliased(Utilisateur)


async def _classe(db: AsyncSession, user: Utilisateur) -> Classe | None:
    annee = await annee_courante(db)
    if annee is None or user.classe_salle_id is None:
        return None
    return await classe_de_salle(db, user.classe_salle_id, annee.id)


async def _creneaux(db: AsyncSession, classe: Classe):
    """Créneaux de la classe avec leur semestre (bornes) et le professeur."""
    return (await db.execute(
        select(CreneauHoraire, Cours.code, Cours.intitule, Cours.id, Utilisateur.prenom, Utilisateur.nom, Section.code,
               Semestre.date_debut, Semestre.date_fin)
        .join(Cours, Cours.id == CreneauHoraire.cours_id).join(Semestre, Semestre.id == Cours.semestre_id)
        .join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
        .outerjoin(Utilisateur, Utilisateur.id == Cours.professeur_id)
        .where(Cours.classe_id == classe.id, CreneauHoraire.est_actif.is_(True))
        .order_by(CreneauHoraire.jour_semaine, CreneauHoraire.heure_debut)
    )).all()


@router.get("/emploi-du-temps", response_model=list[EntreeEmploiDuTemps])
async def emploi_du_temps(user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    classe = await _classe(db, user)
    if classe is None:
        return []
    jour = maintenant_local().date()
    return [EntreeEmploiDuTemps(creneau_id=c.id, cours_id=cid, code_cours=code, intitule=intit, jour_semaine=c.jour_semaine,
                                heure_debut=c.heure_debut, heure_fin=c.heure_fin, classe_nom=classe.nom, section_code=sec,
                                professeur_nom=" ".join(filter(None, [pp, pn])) or None)
            for c, code, intit, cid, pp, pn, sec, sd, sf in await _creneaux(db, classe) if sd <= jour <= sf]


@router.get("/prochain-cours", response_model=ProchainCours | None)
async def prochain_cours(user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    """Premier créneau à venir (ou en cours) dans les 7 prochains jours."""
    classe = await _classe(db, user)
    if classe is None:
        return None
    maint = maintenant_local()
    # Une séance OUVERTE de ma classe passe avant tout : c'est celle qu'il faut pointer maintenant
    ouverte = (await db.execute(
        select(Seance, Cours.id, Cours.code, Cours.intitule, Utilisateur.prenom, Utilisateur.nom)
        .join(Cours, Cours.id == Seance.cours_id).outerjoin(Utilisateur, Utilisateur.id == Cours.professeur_id)
        .where(Cours.classe_id == classe.id, Seance.statut == StatutSeance.OUVERTE, Seance.date_seance == maint.date())
        .order_by(Seance.heure_debut_prevue).limit(1))).first()
    if ouverte:
        s, cid, code, intitule, pp, pn = ouverte
        return ProchainCours(cours_id=cid, code_cours=code, intitule=intitule, professeur_nom=" ".join(filter(None, [pp, pn])) or None,
                             date=s.date_seance, heure_debut=s.heure_debut_prevue, heure_fin=s.heure_fin_prevue, en_cours=True,
                             seance_id=s.id, seance_ouverte=True)
    creneaux = await _creneaux(db, classe)
    candidat = None
    for decalage in range(8):
        jour = maint.date() + timedelta(days=decalage)
        for c, code, intit, cid, pp, pn, sec, sd, sf in creneaux:
            if c.jour_semaine != jour.isoweekday() or not sd <= jour <= sf:
                continue
            if decalage == 0 and c.heure_fin <= maint.time():
                continue
            s = (await db.execute(select(Seance.id, Seance.statut, _Prof.prenom, _Prof.nom).outerjoin(_Prof, _Prof.id == Seance.professeur_id)
                                  .where(Seance.creneau_id == c.id, Seance.date_seance == jour))).first()
            if s and s[1] == StatutSeance.ANNULEE:
                continue  # séance annulée : le prochain cours est le suivant
            prof = " ".join(filter(None, [s[2], s[3]])) if s and (s[2] or s[3]) else " ".join(filter(None, [pp, pn]))  # remplaçant si désigné
            candidat = ProchainCours(cours_id=cid, code_cours=code, intitule=intit, professeur_nom=prof or None,
                                     date=jour, heure_debut=c.heure_debut, heure_fin=c.heure_fin,
                                     en_cours=decalage == 0 and c.heure_debut <= maint.time(),
                                     seance_id=s[0] if s else None, seance_ouverte=bool(s and s[1] == StatutSeance.OUVERTE))
            break
        if candidat:
            break
    # Rattrapage planifié : il passe devant si plus proche
    rat = (await db.execute(
        select(Seance, Cours.id, Cours.code, Cours.intitule, _Prof.prenom, _Prof.nom).join(Cours, Cours.id == Seance.cours_id)
        .outerjoin(_Prof, _Prof.id == Seance.professeur_id)
        .where(Cours.classe_id == classe.id, Seance.est_rattrapage.is_(True), Seance.statut == StatutSeance.PLANIFIEE,
               Seance.date_seance.between(maint.date(), maint.date() + timedelta(days=7)),
               or_(Seance.date_seance > maint.date(), Seance.heure_fin_prevue > maint.time()))
        .order_by(Seance.date_seance, Seance.heure_debut_prevue).limit(1))).first()
    if rat and (candidat is None or (rat[0].date_seance, rat[0].heure_debut_prevue) < (candidat.date, candidat.heure_debut)):
        s, cid, code, intit, pp, pn = rat
        return ProchainCours(cours_id=cid, code_cours=code, intitule=intit, professeur_nom=" ".join(filter(None, [pp, pn])) or None,
                             date=s.date_seance, heure_debut=s.heure_debut_prevue, heure_fin=s.heure_fin_prevue,
                             en_cours=s.date_seance == maint.date() and s.heure_debut_prevue <= maint.time(), seance_id=s.id, seance_ouverte=False)
    return candidat


@router.get("/agenda", response_model=list[SeancePlanning])
async def agenda(du: date | None = None, au: date | None = None, user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    """Séances réelles de ma classe (14 jours par défaut) : annulations, remplaçants et rattrapages inclus."""
    classe = await _classe(db, user)
    if classe is None:
        return []
    du = du or maintenant_local().date()
    return await planning_avance.agenda_classe(db, classe, du, au or du + timedelta(days=13))


@router.post("/pointer", response_model=PointageReponse, status_code=status.HTTP_201_CREATED)
async def pointer(data: PointageRequest, user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    """Pointage par QR (« <seance_id>:<code> ») ou par code, avec vérification du périmètre GPS."""
    if not data.code and not data.seance_id:
        raise HTTPException(422, "Code ou QR requis")
    p = await seances.pointer(db, user, data)
    return PointageReponse(seance_id=p.seance_id, statut=p.statut, mode_pointage=p.mode_pointage, pointe_le=p.pointe_le,
                           distance_metres=p.distance_metres)


@router.get("/historique", response_model=Historique)
async def historique(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
                     user: Utilisateur = Depends(exige_etudiant), db: AsyncSession = Depends(get_db)):
    PE = PresenceEtudiant
    r = (await db.execute(select(
        func.count(), func.count(case((PE.statut.in_(PRESENTS), 1))), func.count(case((PE.statut == StatutPresence.ABSENT, 1))),
    ).where(PE.etudiant_id == user.id))).one()
    total, presents, absents = r
    lignes = (await db.execute(
        select(Seance.id, Seance.date_seance, Seance.heure_debut_prevue, Cours.code, Cours.intitule, PE.statut, PE.mode_pointage)
        .join(PE, PE.seance_id == Seance.id).join(Cours, Cours.id == Seance.cours_id).where(PE.etudiant_id == user.id)
        .order_by(Seance.date_seance.desc(), Seance.heure_debut_prevue.desc()).limit(limit).offset(offset))).all()
    comptees = presents + absents
    return Historique(total=total, presents=presents, absents=absents,
                      taux_presence=round(100 * presents / comptees, 1) if comptees else None,
                      items=[HistoriqueItem(seance_id=i, date_seance=d, heure_debut=h, code_cours=c, intitule=n, statut=st, mode_pointage=m)
                             for i, d, h, c, n, st, m in lignes])
