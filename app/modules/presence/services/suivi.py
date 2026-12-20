"""Vision claire des présences, étudiant par étudiant.

Champ d'action :
  - professeur : les cours dont il est responsable + les séances qu'il a assurées (remplacements, rattrapages) ;
  - section / administrateur : tous les cours de leurs sections (l'administrateur en lecture).
Seules les séances CLÔTURÉES comptent (les séances annulées ou non lancées n'ont pas de présences).
Taux de présence = présents / (présents + absents) ; les excusés ne comptent ni pour ni contre.
"""
import uuid
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, case, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.dependencies import Perimetre, perimetre_de
from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.enums import StatutPresence, StatutSeance
from app.modules.presence.models import Classe, Cours, PresenceEtudiant, Seance, Section
from app.modules.presence.schemas import CoursEtudiant, CoursSuivi, EtudiantSuivi, FicheEtudiant, LigneSeanceEtudiant, SuiviCours
from app.modules.presence.services.contexte import annee_courante, classe_de_salle, maintenant_local
from app.modules.presence.services.seances import PRESENTS

PE = PresenceEtudiant
_Prof = aliased(Utilisateur)
Portee = tuple[str, "uuid.UUID | Perimetre"]   # ("prof", id du professeur) ou ("section", périmètre)


async def portee_de(db: AsyncSession, user: Utilisateur) -> Portee:
    codes = set(user.codes_roles)
    if codes & {RoleCode.SECTION.value, RoleCode.ADMIN.value}:
        return "section", await perimetre_de(db, user)
    if RoleCode.PROFESSEUR.value in codes:
        return "prof", user.id
    raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")


def _cond_cours(portee: Portee):
    kind, val = portee
    if kind == "prof":
        return or_(Cours.professeur_id == val, Cours.id.in_(select(Seance.cours_id).where(Seance.professeur_id == val)))
    return val.condition(Classe.section_id)


def _cond_seance(portee: Portee):
    kind, val = portee
    return or_(Cours.professeur_id == val, Seance.professeur_id == val) if kind == "prof" else val.condition(Classe.section_id)


def _taux(presents: int, absents: int) -> float | None:
    return round(100 * presents / (presents + absents), 1) if presents + absents else None


async def _periode(db: AsyncSession, du: date | None, au: date | None) -> tuple[date, date]:
    annee = await annee_courante(db)
    au = au or maintenant_local().date()
    du = du or (annee.date_debut if annee else au - timedelta(days=90))
    if du > au or (au - du).days > 800:
        raise HTTPException(422, "Période invalide")
    return du, au


def _comptes():
    return (func.count(case((PE.statut.in_(PRESENTS), 1))), func.count(case((PE.statut == StatutPresence.ABSENT, 1))),
            func.count(case((PE.statut == StatutPresence.EXCUSE, 1))))


async def lister_cours(db: AsyncSession, portee: Portee, du: date | None, au: date | None) -> list[CoursSuivi]:
    du, au = await _periode(db, du, au)
    annee = await annee_courante(db)
    if annee is None:
        return []
    cours = (await db.execute(
        select(Cours, Classe, Section.code, _Prof.prenom, _Prof.nom).join(Classe, Classe.id == Cours.classe_id)
        .join(Section, Section.id == Classe.section_id).outerjoin(_Prof, _Prof.id == Cours.professeur_id)
        .where(Classe.annee_id == annee.id, _cond_cours(portee)).order_by(Classe.nom, Cours.intitule))).all()
    pres, abs_, _ = _comptes()
    stats = {cid: (s, p, a) for cid, s, p, a in (await db.execute(
        select(Cours.id, func.count(distinct(Seance.id)), pres, abs_)
        .select_from(PE).join(Seance, Seance.id == PE.seance_id).join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .where(Seance.statut == StatutSeance.CLOTUREE, Seance.date_seance.between(du, au), _cond_seance(portee)).group_by(Cours.id))).all()}
    res = []
    for c, classe, section, pp, pn in cours:
        s, p, a = stats.get(c.id, (0, 0, 0))
        res.append(CoursSuivi(cours_id=c.id, code_cours=c.code, intitule=c.intitule, classe_id=classe.id, classe_nom=classe.nom, section_code=section,
                              professeur_nom=" ".join(x for x in (pp, pn) if x) or None, seances=s, taux_presence=_taux(p, a)))
    return res


async def suivi_cours(db: AsyncSession, portee: Portee, cours_id: uuid.UUID, du: date | None, au: date | None) -> SuiviCours:
    du, au = await _periode(db, du, au)
    ligne = (await db.execute(
        select(Cours, Classe, Section.code, _Prof.prenom, _Prof.nom).join(Classe, Classe.id == Cours.classe_id)
        .join(Section, Section.id == Classe.section_id).outerjoin(_Prof, _Prof.id == Cours.professeur_id)
        .where(Cours.id == cours_id, _cond_cours(portee)))).first()
    if ligne is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cours introuvable")
    c, classe, section, pp, pn = ligne
    pres, abs_, exc = _comptes()
    agg = (select(PE.etudiant_id.label("eid"), func.count().label("n"), pres.label("p"), abs_.label("a"), exc.label("e"))
           .select_from(PE).join(Seance, Seance.id == PE.seance_id).join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
           .where(Seance.cours_id == cours_id, Seance.statut == StatutSeance.CLOTUREE, Seance.date_seance.between(du, au), _cond_seance(portee))
           .group_by(PE.etudiant_id).subquery())
    lignes = (await db.execute(
        select(Utilisateur.id, Utilisateur.nom, Utilisateur.postnom, Utilisateur.prenom, func.coalesce(agg.c.n, 0), func.coalesce(agg.c.p, 0),
               func.coalesce(agg.c.a, 0), func.coalesce(agg.c.e, 0))
        .outerjoin(agg, agg.c.eid == Utilisateur.id)
        .where(Utilisateur.classe_salle_id == classe.classe_salle_id, Utilisateur.est_actif.is_(True),
               Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)))).all()
    etudiants = sorted((EtudiantSuivi(etudiant_id=i, nom_complet=" ".join(x for x in (n, post, pre) if x), seances=s, presents=p, absents=a, excuses=e,
                                      taux_presence=_taux(p, a)) for i, n, post, pre, s, p, a, e in lignes),
                       key=lambda e: (-e.absents, e.nom_complet))
    total_p, total_a = sum(e.presents for e in etudiants), sum(e.absents for e in etudiants)
    seances = max((e.seances for e in etudiants), default=0)
    return SuiviCours(cours=CoursSuivi(cours_id=c.id, code_cours=c.code, intitule=c.intitule, classe_id=classe.id, classe_nom=classe.nom, section_code=section,
                                       professeur_nom=" ".join(x for x in (pp, pn) if x) or None, seances=seances, taux_presence=_taux(total_p, total_a)),
                      du=du, au=au, etudiants=etudiants)


async def fiche_etudiant(db: AsyncSession, portee: Portee, etudiant_id: uuid.UUID, du: date | None, au: date | None) -> FicheEtudiant:
    du, au = await _periode(db, du, au)
    etu = (await db.execute(select(Utilisateur).where(Utilisateur.id == etudiant_id, Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)))).scalar_one_or_none()
    annee = await annee_courante(db)
    classe = await classe_de_salle(db, etu.classe_salle_id, annee.id) if etu and etu.classe_salle_id and annee else None
    if etu is None or classe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Étudiant introuvable")
    section = await db.scalar(select(Section.code).where(Section.id == classe.section_id))
    visible = await db.scalar(select(Cours.id).join(Classe, Classe.id == Cours.classe_id).where(Cours.classe_id == classe.id, _cond_cours(portee)).limit(1))
    if visible is None:   # ni cours ni séance de cet étudiant dans le champ d'action de la personne
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Étudiant introuvable")
    lignes = (await db.execute(
        select(Seance.id, Seance.date_seance, Seance.heure_debut_prevue, Seance.heure_fin_prevue, Cours.id, Cours.code, Cours.intitule, PE.statut, PE.mode_pointage, PE.pointe_le)
        .select_from(PE).join(Seance, Seance.id == PE.seance_id).join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .where(PE.etudiant_id == etudiant_id, Cours.classe_id == classe.id, Seance.statut == StatutSeance.CLOTUREE,
               Seance.date_seance.between(du, au), _cond_seance(portee))
        .order_by(Seance.date_seance.desc(), Seance.heure_debut_prevue.desc()))).all()
    par_cours: dict[uuid.UUID, CoursEtudiant] = {}
    for sid, d, hd, hf, cid, code, intitule, statut, mode, pointe in lignes:
        statut = StatutPresence.PRESENT if statut == StatutPresence.RETARD else statut
        ce = par_cours.setdefault(cid, CoursEtudiant(cours_id=cid, code_cours=code, intitule=intitule, seances=0, presents=0, absents=0, excuses=0, details=[]))
        ce.seances += 1
        ce.presents += statut == StatutPresence.PRESENT
        ce.absents += statut == StatutPresence.ABSENT
        ce.excuses += statut == StatutPresence.EXCUSE
        ce.details.append(LigneSeanceEtudiant(seance_id=sid, date_seance=d, heure_debut=hd, heure_fin=hf, statut=statut, mode_pointage=mode, pointe_le=pointe))
    for ce in par_cours.values():
        ce.taux_presence = _taux(ce.presents, ce.absents)
    cours = sorted(par_cours.values(), key=lambda c: c.intitule)
    p, a, e = sum(c.presents for c in cours), sum(c.absents for c in cours), sum(c.excuses for c in cours)
    return FicheEtudiant(etudiant_id=etudiant_id, nom_complet=" ".join(x for x in (etu.nom, etu.postnom, etu.prenom) if x), classe_nom=classe.nom, section_code=section,
                         du=du, au=au, seances=sum(c.seances for c in cours), presents=p, absents=a, excuses=e, taux_presence=_taux(p, a), cours=cours)
