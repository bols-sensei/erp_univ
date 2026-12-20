"""Espace Professeur : emploi du temps coloré, séances du jour, lancement/QR, appel manuel, validation."""
import uuid
from datetime import date, timedelta

import segno
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, perimetre_de, require_role
from app.core.models import RoleCode, Utilisateur
from app.modules.presence.enums import StatutPresence
from app.modules.presence.models import (Classe, Cours, CreneauHoraire, PresenceEtudiant, ProfesseurSection, Seance, Section, Semestre)
from app.modules.presence.schemas import (EntreeEmploiDuTemps, HistoriqueProfesseur, SeancePlanning, LigneRoster, ResultatValidation, Roster,
                                          SeanceHistorique, SeanceJour, SeanceLancee, SeanceLancement, ValidationListe)
from app.modules.presence.services import planning_avance, seances
from app.modules.presence.services.contexte import annee_courante, maintenant_local

router = APIRouter(prefix="/professeur")
exige_prof = require_role([RoleCode.PROFESSEUR])


@router.get("/emploi-du-temps", response_model=list[EntreeEmploiDuTemps])
async def emploi_du_temps(prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """Créneaux du semestre en cours, avec la couleur de la section de chaque cours."""
    jour = maintenant_local().date()
    lignes = (await db.execute(
        select(CreneauHoraire, Cours.code, Cours.intitule, Classe.nom, Section.code, ProfesseurSection.couleur)
        .join(Cours, Cours.id == CreneauHoraire.cours_id).join(Semestre, Semestre.id == Cours.semestre_id)
        .join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
        .outerjoin(ProfesseurSection, (ProfesseurSection.professeur_id == prof.id) & (ProfesseurSection.section_id == Section.id))
        .where(Cours.professeur_id == prof.id, CreneauHoraire.est_actif.is_(True), Semestre.date_debut <= jour, Semestre.date_fin >= jour)
        .order_by(CreneauHoraire.jour_semaine, CreneauHoraire.heure_debut)
    )).all()
    return [EntreeEmploiDuTemps(creneau_id=c.id, cours_id=c.cours_id, code_cours=code, intitule=intit, jour_semaine=c.jour_semaine,
                                heure_debut=c.heure_debut, heure_fin=c.heure_fin, classe_nom=classe, section_code=sec, couleur=couleur)
            for c, code, intit, classe, sec, couleur in lignes]


@router.get("/agenda", response_model=list[SeancePlanning])
async def agenda(du: date | None = None, au: date | None = None, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """Mes séances réelles (14 jours par défaut) : remplacements, rattrapages et annulations inclus."""
    du = du or maintenant_local().date()
    return await planning_avance.agenda_professeur(db, prof.id, du, au or du + timedelta(days=13))


@router.get("/seances", response_model=list[SeanceJour])
async def seances_du_jour(jour: date | None = None, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    jour = jour or maintenant_local().date()
    if await annee_courante(db):
        await seances.generer_seances(db, jour, jour)  # garantit que les séances du jour existent
        await db.commit()
    presents = (select(func.count()).where(PresenceEtudiant.seance_id == Seance.id,
                PresenceEtudiant.statut.in_(seances.PRESENTS)).scalar_subquery())
    lignes = (await db.execute(
        select(Seance, Cours.code, Cours.intitule, Classe.nom, Section.code, ProfesseurSection.couleur, presents)
        .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
        .outerjoin(ProfesseurSection, (ProfesseurSection.professeur_id == prof.id) & (ProfesseurSection.section_id == Section.id))
        .where(Seance.professeur_id == prof.id, Seance.date_seance == jour).order_by(Seance.heure_debut_prevue)
    )).all()
    return [SeanceJour(id=s.id, date_seance=s.date_seance, heure_debut_prevue=s.heure_debut_prevue, heure_fin_prevue=s.heure_fin_prevue,
                       statut=s.statut, mode_appel=s.mode_appel, code_pointage=s.code_pointage, liste_validee=s.liste_validee,
                       code_cours=code, intitule=intit, classe_nom=classe, section_code=sec, couleur=couleur, nb_presents=nb or 0,
                       est_rattrapage=s.est_rattrapage, motif_annulation=s.motif_annulation)
            for s, code, intit, classe, sec, couleur, nb in lignes]


@router.post("/seances/{seance_id}/lancer", response_model=SeanceLancee)
async def lancer(seance_id: uuid.UUID, data: SeanceLancement, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """Ouvre la séance : génère le code et le contenu du QR. Le professeur est marqué présent."""
    s = await seances.lancer_seance(db, seance_id, prof, data.mode_appel)
    return SeanceLancee(id=s.id, statut=s.statut, mode_appel=s.mode_appel, code_pointage=s.code_pointage,
                        qr_payload=f"{s.id}:{s.code_pointage}", ouverte_le=s.ouverte_le)


@router.get("/seances/{seance_id}/presences", response_model=Roster)
async def liste_presences(seance_id: uuid.UUID, user: Utilisateur = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Liste de la classe avec les pointages. Lecture seule pour la Section ; le professeur de la séance la modifie."""
    s = await db.get(Seance, seance_id)
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if s.professeur_id != user.id:  # autre que le professeur : section (ses classes) ou administrateur, en lecture seule
        if not set(user.codes_roles) & {RoleCode.SECTION.value, RoleCode.ADMIN.value}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
        section_id = await db.scalar(select(Classe.section_id).join(Cours, Cours.classe_id == Classe.id).where(Cours.id == s.cours_id))
        if not (await perimetre_de(db, user)).autorise(section_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    lignes = await seances.roster(db, s)
    return Roster(seance_id=s.id, statut_seance=s.statut, total=len(lignes),
                  presents=sum(1 for l in lignes if l["statut"] in seances.PRESENTS), lignes=[LigneRoster(**l) for l in lignes])


@router.put("/seances/{seance_id}/presences", response_model=Roster)
async def appel_manuel(seance_id: uuid.UUID, data: ValidationListe, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """Appel manuel : le professeur coche présents / absents / excusés (séance ouverte uniquement)."""
    s = await seances.appel_manuel(db, seance_id, prof, data.presences)
    lignes = await seances.roster(db, s)
    return Roster(seance_id=s.id, statut_seance=s.statut, total=len(lignes),
                  presents=sum(1 for l in lignes if l["statut"] in seances.PRESENTS), lignes=[LigneRoster(**l) for l in lignes])


@router.post("/seances/{seance_id}/valider", response_model=ResultatValidation)
async def valider(seance_id: uuid.UUID, data: ValidationListe, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """Valide la liste finale : les non-pointés deviennent absents, la séance est clôturée."""
    return await seances.valider_liste(db, seance_id, prof, data.presences)


# ---------------------------------------------------------------- Détail, QR et historique
async def _seance_du_prof(db: AsyncSession, prof: Utilisateur, seance_id: uuid.UUID) -> SeanceJour:
    presents = (select(func.count()).where(PresenceEtudiant.seance_id == Seance.id, PresenceEtudiant.statut.in_(seances.PRESENTS)).scalar_subquery())
    ligne = (await db.execute(
        select(Seance, Cours.code, Cours.intitule, Classe.nom, Section.code, ProfesseurSection.couleur, presents)
        .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
        .outerjoin(ProfesseurSection, (ProfesseurSection.professeur_id == prof.id) & (ProfesseurSection.section_id == Section.id))
        .where(Seance.id == seance_id, Seance.professeur_id == prof.id))).first()
    if ligne is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    s, code, intit, classe, sec, couleur, nb = ligne
    return SeanceJour(id=s.id, date_seance=s.date_seance, heure_debut_prevue=s.heure_debut_prevue, heure_fin_prevue=s.heure_fin_prevue,
                      statut=s.statut, mode_appel=s.mode_appel, code_pointage=s.code_pointage, liste_validee=s.liste_validee,
                      code_cours=code, intitule=intit, classe_nom=classe, section_code=sec, couleur=couleur, nb_presents=nb or 0)


@router.get("/seances/{seance_id}", response_model=SeanceJour)
async def detail_seance(seance_id: uuid.UUID, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    return await _seance_du_prof(db, prof, seance_id)


@router.get("/seances/{seance_id}/qr")
async def qr_seance(seance_id: uuid.UUID, prof: Utilisateur = Depends(exige_prof), db: AsyncSession = Depends(get_db)):
    """QR de pointage (SVG) d'une séance OUVERTE : contenu « <seance_id>:<code> ». Généré côté serveur."""
    s = await db.get(Seance, seance_id)
    if s is None or s.professeur_id != prof.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if s.statut != seances.StatutSeance.OUVERTE or not s.code_pointage:
        raise HTTPException(status.HTTP_409_CONFLICT, "La séance n'est pas ouverte")
    svg = segno.make(f"{s.id}:{s.code_pointage}", error="q").svg_inline(scale=8, border=2, dark="#0f172a", light="#ffffff", omitsize=True)
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/historique", response_model=HistoriqueProfesseur)
async def historique(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), prof: Utilisateur = Depends(exige_prof),
                     db: AsyncSession = Depends(get_db)):
    """Séances clôturées ou non lancées, de la plus récente à la plus ancienne, avec le bilan de présence."""
    PE = PresenceEtudiant
    clos = (seances.StatutSeance.CLOTUREE, seances.StatutSeance.NON_LANCEE)
    base = (Seance.professeur_id == prof.id, Seance.statut.in_(clos))
    total = await db.scalar(select(func.count()).select_from(Seance).where(*base)) or 0
    non_lancees = await db.scalar(select(func.count()).select_from(Seance).where(Seance.professeur_id == prof.id, Seance.statut == seances.StatutSeance.NON_LANCEE)) or 0
    lignes = (await db.execute(
        select(Seance, Cours.code, Cours.intitule, Classe.nom, Section.code, ProfesseurSection.couleur,
               func.count(case((PE.statut.in_(seances.PRESENTS), 1))), func.count(case((PE.statut == StatutPresence.ABSENT, 1))), func.count(PE.id))
        .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id).join(Section, Section.id == Classe.section_id)
        .outerjoin(ProfesseurSection, (ProfesseurSection.professeur_id == prof.id) & (ProfesseurSection.section_id == Section.id))
        .outerjoin(PE, PE.seance_id == Seance.id).where(*base)
        .group_by(Seance.id, Cours.code, Cours.intitule, Classe.nom, Section.code, ProfesseurSection.couleur)
        .order_by(Seance.date_seance.desc(), Seance.heure_debut_prevue.desc()).limit(limit).offset(offset))).all()
    return HistoriqueProfesseur(total=total, non_lancees=non_lancees, items=[
        SeanceHistorique(id=s.id, date_seance=s.date_seance, heure_debut_prevue=s.heure_debut_prevue, heure_fin_prevue=s.heure_fin_prevue,
                         statut=s.statut, code_cours=c, intitule=i, classe_nom=cl, section_code=sc, couleur=col, presents=p, absents=a, total=t)
        for s, c, i, cl, sc, col, p, a, t in lignes])
