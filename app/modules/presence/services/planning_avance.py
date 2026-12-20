"""Planning avancé de la Section : lecture des séances réelles, conflits, annulations, remplacements, rattrapages.

Règles :
  - seule une séance PLANIFIEE peut être annulée ou remplacée (une séance ouverte/clôturée fait foi) ;
  - une séance annulée n'est jamais comptée comme absence (pas de présence professeur, pas d'absents) ;
  - un conflit = même professeur OU même classe, même jour, horaires qui se chevauchent (séances non annulées) ;
  - créer un rattrapage / désigner un remplaçant en conflit est refusé (409) sauf `forcer=true`.
"""
import uuid
from datetime import date, time

from fastapi import HTTPException, status
from sqlalchemy import and_, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import auditer
from app.core.base import maintenant
from app.core.dependencies import Perimetre
from app.core.models import Utilisateur
from app.core.notifications import notifier
from app.modules.presence.enums import StatutSeance
from app.modules.presence.models import Classe, Cours, ProfesseurSection, Section, Seance, Semestre
from app.modules.presence.schemas import ConflitPaire, RattrapageRequest, SeancePlanning
from app.modules.presence.services import diffusion
from app.modules.presence.services.contexte import maintenant_local
from app.modules.presence.services.seances import generer_seances

MAX_JOURS = 35
_Prof, _Tit = aliased(Utilisateur), aliased(Utilisateur)


def _http(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _quand(jour: date, debut: time) -> str:
    return f"{jour:%d/%m/%Y} à {debut:%H:%M}"


def _nom(prenom: str | None, nom: str | None) -> str | None:
    return " ".join(x for x in (prenom, nom) if x) or None


# ----------------------------------------------------------------------------- lecture
def _requete():
    return (select(Seance, Cours.code, Cours.intitule, Classe.id, Classe.nom, Section.code,
                   _Prof.prenom, _Prof.nom, _Tit.prenom, _Tit.nom)
            .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
            .join(Section, Section.id == Classe.section_id)
            .outerjoin(_Prof, _Prof.id == Seance.professeur_id).outerjoin(_Tit, _Tit.id == Seance.professeur_titulaire_id))


def _fiche(ligne, en_conflit: frozenset[uuid.UUID] = frozenset()) -> SeancePlanning:
    s, code, intitule, classe_id, classe_nom, section_code, pp, pn, tp, tn = ligne
    return SeancePlanning(
        id=s.id, date_seance=s.date_seance, heure_debut_prevue=s.heure_debut_prevue, heure_fin_prevue=s.heure_fin_prevue,
        statut=s.statut, cours_id=s.cours_id, code_cours=code, intitule=intitule, classe_id=classe_id, classe_nom=classe_nom, section_code=section_code,
        professeur_id=s.professeur_id, professeur_nom=_nom(pp, pn), titulaire_nom=_nom(tp, tn), est_rattrapage=s.est_rattrapage,
        motif_annulation=s.motif_annulation, en_conflit=s.id in en_conflit)


def _verifier_periode(du: date, au: date) -> None:
    if au < du or (au - du).days > MAX_JOURS:
        raise _http(422, f"Période invalide (au plus {MAX_JOURS} jours)")


async def _generer_a_venir(db: AsyncSession, du: date, au: date, section_ids: set[uuid.UUID] | None) -> None:
    """Crée les séances manquantes, mais jamais dans le passé (elles seraient aussitôt comptées « non lancées »)."""
    debut = max(du, maintenant_local().date())
    if debut <= au:
        await generer_seances(db, debut, au, section_ids)
        await db.commit()


async def lister_seances(db: AsyncSession, p: Perimetre, du: date, au: date, classe_id: uuid.UUID | None = None,
                         professeur_id: uuid.UUID | None = None) -> list[SeancePlanning]:
    _verifier_periode(du, au)
    await _generer_a_venir(db, du, au, None if p.tous else set(p.ids))
    q = _requete().where(Seance.date_seance.between(du, au), p.condition(Classe.section_id))
    if classe_id:
        q = q.where(Classe.id == classe_id)
    if professeur_id:
        q = q.where(or_(Seance.professeur_id == professeur_id, Seance.professeur_titulaire_id == professeur_id))
    lignes = (await db.execute(q.order_by(Seance.date_seance, Seance.heure_debut_prevue, Classe.nom).limit(1500))).all()
    conflits = frozenset(i for c in await lister_conflits(db, p, du, au) for i in (c.seance_a, c.seance_b))
    return [_fiche(l, conflits) for l in lignes]


async def agenda_classe(db: AsyncSession, classe: Classe, du: date, au: date) -> list[SeancePlanning]:
    """Agenda d'un étudiant : séances réelles de sa classe (annulations et rattrapages compris)."""
    _verifier_periode(du, au)
    await _generer_a_venir(db, du, au, {classe.section_id})
    lignes = (await db.execute(_requete().where(Classe.id == classe.id, Seance.date_seance.between(du, au))
                               .order_by(Seance.date_seance, Seance.heure_debut_prevue))).all()
    return [_fiche(l) for l in lignes]


async def agenda_professeur(db: AsyncSession, prof_id: uuid.UUID, du: date, au: date) -> list[SeancePlanning]:
    """Agenda d'un professeur : ses séances (remplacements et rattrapages compris, annulations signalées)."""
    _verifier_periode(du, au)
    sections = set((await db.execute(select(ProfesseurSection.section_id).where(
        ProfesseurSection.professeur_id == prof_id, ProfesseurSection.est_actif.is_(True)))).scalars().all())
    if sections:
        await _generer_a_venir(db, du, au, sections)
    lignes = (await db.execute(_requete().where(
        Seance.date_seance.between(du, au), or_(Seance.professeur_id == prof_id, Seance.professeur_titulaire_id == prof_id))
        .order_by(Seance.date_seance, Seance.heure_debut_prevue))).all()
    return [_fiche(l) for l in lignes]


# ----------------------------------------------------------------------------- conflits
def _chevauche(a, b_debut: time, b_fin: time):
    return and_(a.heure_debut_prevue < b_fin, a.heure_fin_prevue > b_debut)


async def lister_conflits(db: AsyncSession, p: Perimetre, du: date, au: date) -> list[ConflitPaire]:
    """Paires de séances non annulées qui se chevauchent pour un même professeur ou une même classe."""
    s2, c2, k2 = aliased(Seance), aliased(Cours), aliased(Classe)
    lignes = (await db.execute(
        select(Seance, Cours.code, Classe.nom, s2, c2.code, k2.nom, k2.section_id)
        .select_from(Seance).join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .join(s2, and_(s2.date_seance == Seance.date_seance, s2.id > Seance.id))
        .join(c2, c2.id == s2.cours_id).join(k2, k2.id == c2.classe_id)
        .where(Seance.date_seance.between(du, au), p.condition(Classe.section_id),
               Seance.statut != StatutSeance.ANNULEE, s2.statut != StatutSeance.ANNULEE,
               Seance.heure_debut_prevue < s2.heure_fin_prevue, s2.heure_debut_prevue < Seance.heure_fin_prevue,
               or_(and_(Seance.professeur_id.is_not(None), Seance.professeur_id == s2.professeur_id), c2.classe_id == Cours.classe_id))
        .order_by(Seance.date_seance, Seance.heure_debut_prevue).limit(500))).all()
    res = []
    for a, code_a, classe_a, b, code_b, classe_b, section_b in lignes:
        raison = "professeur" if a.professeur_id and a.professeur_id == b.professeur_id else "classe"
        libelle_b = f"{code_b} ({classe_b})" if p.autorise(section_b) else "séance d'une autre section"
        res.append(ConflitPaire(date_seance=a.date_seance, raison=raison, seance_a=a.id, seance_b=b.id,
                                libelle_a=f"{code_a} ({classe_a}) {a.heure_debut_prevue:%H:%M}-{a.heure_fin_prevue:%H:%M}",
                                libelle_b=f"{libelle_b} {b.heure_debut_prevue:%H:%M}-{b.heure_fin_prevue:%H:%M}"))
    return res


async def _conflits_pour(db: AsyncSession, p: Perimetre, jour: date, debut: time, fin: time, professeur_id: uuid.UUID | None,
                         classe_id: uuid.UUID | None, exclure: uuid.UUID | None = None) -> list[str]:
    """Séances non annulées qui chevauchent ce créneau pour ce professeur et/ou cette classe (None = ne pas vérifier)."""
    criteres = []
    if professeur_id:
        criteres.append(Seance.professeur_id == professeur_id)
    if classe_id:
        criteres.append(Cours.classe_id == classe_id)
    if not criteres:
        return []
    q = (select(Seance, Cours.code, Cours.classe_id, Classe.nom, Classe.section_id).join(Cours, Cours.id == Seance.cours_id)
         .join(Classe, Classe.id == Cours.classe_id)
         .where(Seance.date_seance == jour, Seance.statut != StatutSeance.ANNULEE, _chevauche(Seance, debut, fin), or_(*criteres)))
    if exclure:
        q = q.where(Seance.id != exclure)
    textes = []
    for s, code, c_id, classe, section_id in (await db.execute(q)).all():
        qui = [t for t, ok in (("le professeur", professeur_id is not None and s.professeur_id == professeur_id),
                               ("la classe", classe_id is not None and c_id == classe_id)) if ok]
        lieu = f"{code} ({classe})" if p.autorise(section_id) else "une autre section"
        textes.append(f"{' et '.join(qui)} est déjà pris par {lieu}, {s.heure_debut_prevue:%H:%M}-{s.heure_fin_prevue:%H:%M}")
    return textes


def _refuser_si_conflit(textes: list[str], forcer: bool) -> None:
    if textes and not forcer:
        raise _http(status.HTTP_409_CONFLICT, "Conflit d'horaire : " + " ; ".join(textes))


# ----------------------------------------------------------------------------- actions
async def _seance_du_perimetre(db: AsyncSession, p: Perimetre, seance_id: uuid.UUID) -> tuple[Seance, Cours, Classe]:
    ligne = (await db.execute(select(Seance, Cours, Classe).join(Cours, Cours.id == Seance.cours_id)
                              .join(Classe, Classe.id == Cours.classe_id).where(Seance.id == seance_id)
                              .with_for_update(of=Seance))).first()
    if ligne is None or not p.autorise(ligne[2].section_id):
        raise _http(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    return ligne


async def _professeur_de_section(db: AsyncSession, prof_id: uuid.UUID, section_id: uuid.UUID) -> Utilisateur:
    user = await db.get(Utilisateur, prof_id)
    affecte = await db.scalar(select(ProfesseurSection.professeur_id).where(
        ProfesseurSection.professeur_id == prof_id, ProfesseurSection.section_id == section_id, ProfesseurSection.est_actif.is_(True)))
    if user is None or not user.est_actif or affecte is None:
        raise _http(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ce professeur n'est pas affecté à cette section")
    return user


async def _prevenir(db: AsyncSession, classe: Classe, profs: list[uuid.UUID | None], type_: str, titre: str, message: str) -> None:
    await notifier(db, await diffusion.ids_etudiants(db, [classe]), type_, titre, message, "#/mon-planning")
    await notifier(db, profs, type_, titre, message, "#/planning")


async def fiche(db: AsyncSession, p: Perimetre, seance_id: uuid.UUID) -> SeancePlanning:
    ligne = (await db.execute(_requete().where(Seance.id == seance_id).execution_options(populate_existing=True))).one()
    return _fiche(ligne)


async def annuler(db: AsyncSession, p: Perimetre, seance_id: uuid.UUID, motif: str) -> SeancePlanning:
    s, cours, classe = await _seance_du_perimetre(db, p, seance_id)
    if s.statut != StatutSeance.PLANIFIEE:
        raise _http(status.HTTP_409_CONFLICT, "Seule une séance planifiée peut être annulée")
    s.statut, s.motif_annulation, s.annulee_le = StatutSeance.ANNULEE, motif.strip(), maintenant()
    auditer(db, p.user, "seance.annulee", cible_type="seance", cible_id=s.id, details={"motif": s.motif_annulation})
    await _prevenir(db, classe, [s.professeur_id, s.professeur_titulaire_id], "seance_annulee", "Séance annulée",
                    f"{cours.intitule} du {_quand(s.date_seance, s.heure_debut_prevue)} est annulé(e). Motif : {s.motif_annulation}")
    await db.commit()
    return await fiche(db, p, s.id)


async def remplacer(db: AsyncSession, p: Perimetre, seance_id: uuid.UUID, professeur_id: uuid.UUID, forcer: bool) -> SeancePlanning:
    s, cours, classe = await _seance_du_perimetre(db, p, seance_id)
    if s.statut != StatutSeance.PLANIFIEE:
        raise _http(status.HTTP_409_CONFLICT, "Seule une séance planifiée peut être confiée à un remplaçant")
    if professeur_id == s.professeur_id:
        raise _http(status.HTTP_409_CONFLICT, "Ce professeur assure déjà cette séance")
    nouveau = await _professeur_de_section(db, professeur_id, classe.section_id)
    _refuser_si_conflit(await _conflits_pour(db, p, s.date_seance, s.heure_debut_prevue, s.heure_fin_prevue, professeur_id, None,
                                             exclure=s.id), forcer)
    ancien = s.professeur_id
    titulaire = s.professeur_titulaire_id or ancien
    s.professeur_id = professeur_id
    s.professeur_titulaire_id = None if professeur_id == titulaire else titulaire  # retour du titulaire : plus de remplacement
    auditer(db, p.user, "seance.remplacee", cible_type="seance", cible_id=s.id,
            details={"ancien": str(ancien) if ancien else None, "nouveau": str(professeur_id), "force": forcer})
    quand = _quand(s.date_seance, s.heure_debut_prevue)
    await notifier(db, [professeur_id], "seance_remplacee", "Remplacement", f"Vous assurez {cours.intitule} ({classe.nom}) le {quand}.", "#/prof")
    await notifier(db, [ancien], "seance_remplacee", "Remplacement", f"{cours.intitule} ({classe.nom}) du {quand} est confié(e) à {nouveau.prenom} {nouveau.nom}.", "#/planning")
    await notifier(db, await diffusion.ids_etudiants(db, [classe]), "seance_remplacee", "Changement de professeur",
                   f"{cours.intitule} du {quand} sera assuré(e) par {nouveau.prenom} {nouveau.nom}.", "#/mon-planning")
    await db.commit()
    return await fiche(db, p, s.id)


async def creer_rattrapage(db: AsyncSession, p: Perimetre, data: RattrapageRequest) -> SeancePlanning:
    ligne = (await db.execute(select(Cours, Classe, Semestre).join(Classe, Classe.id == Cours.classe_id)
                              .join(Semestre, Semestre.id == Cours.semestre_id).where(Cours.id == data.cours_id))).first()
    if ligne is None or not p.autorise(ligne[1].section_id):
        raise _http(status.HTTP_404_NOT_FOUND, "Cours introuvable")
    cours, classe, semestre = ligne
    maint = maintenant_local()
    if data.date_seance < maint.date() or (data.date_seance == maint.date() and data.heure_fin <= maint.time()):
        raise _http(422, "Le rattrapage doit être dans le futur")
    if not semestre.date_debut <= data.date_seance <= semestre.date_fin:
        raise _http(422, "La date doit être comprise dans le semestre du cours")
    prof_id = data.professeur_id or cours.professeur_id
    if prof_id is None:
        raise _http(422, "Aucun professeur : précisez un professeur pour ce rattrapage")
    prof = await _professeur_de_section(db, prof_id, classe.section_id)
    if data.seance_origine_id:
        origine = await db.get(Seance, data.seance_origine_id)
        if origine is None or origine.cours_id != cours.id or origine.statut != StatutSeance.ANNULEE:
            raise _http(422, "La séance d'origine doit être une séance annulée de ce cours")
    _refuser_si_conflit(await _conflits_pour(db, p, data.date_seance, data.heure_debut, data.heure_fin, prof_id, classe.id), data.forcer)
    s = Seance(creneau_id=None, cours_id=cours.id, professeur_id=prof_id, date_seance=data.date_seance, heure_debut_prevue=data.heure_debut,
               heure_fin_prevue=data.heure_fin, statut=StatutSeance.PLANIFIEE, est_rattrapage=True, seance_origine_id=data.seance_origine_id,
               liste_validee=False)
    db.add(s)
    await db.flush()
    auditer(db, p.user, "seance.rattrapage", cible_type="seance", cible_id=s.id, details={"cours": cours.code, "force": data.forcer})
    await _prevenir(db, classe, [prof_id], "rattrapage", "Séance de rattrapage",
                    f"Rattrapage de {cours.intitule} ({classe.nom}) le {_quand(s.date_seance, s.heure_debut_prevue)} avec {prof.prenom} {prof.nom}.")
    await db.commit()
    return await fiche(db, p, s.id)
