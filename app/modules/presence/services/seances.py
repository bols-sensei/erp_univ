"""Cycle de vie des séances : génération, lancement, pointage, validation, marquage automatique des absences."""
import secrets
import uuid
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core import parametres
from app.core.config import settings
from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.enums import (ModeAppel, ModePointage, StatutPresence, StatutSeance, TypeAlerte)
from app.modules.presence.models import (AlerteSection, Classe, Cours, CreneauHoraire, EtudiantProfil, PresenceEtudiant,
                                         PresenceProfesseur, Seance, Semestre)
from app.modules.presence.schemas import PointageRequest, PresenceManuelleItem
from app.modules.presence.services.contexte import (annee_courante, classe_de_salle, distance_metres,
                                                    maintenant_local)
from app.modules.presence.services.profils import assurer_profil_etudiant, assurer_profils_etudiants

ALPHABET_CODE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sans 0/O/1/I : saisie à la main sans ambiguïté
PRESENTS = (StatutPresence.PRESENT, StatutPresence.RETARD)  # RETARD : anciennes données, comptées comme présentes


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(code, detail)


def _horodatage(jour: date, heure, tz) -> datetime:
    return datetime.combine(jour, heure, tzinfo=tz)


# ======================================================================================
# GÉNÉRATION des séances à partir de l'emploi du temps
# ======================================================================================
async def generer_seances(db: AsyncSession, date_debut: date, date_fin: date, section_ids: set[uuid.UUID] | None = None) -> int:
    """Crée (si absentes) les séances de chaque créneau actif entre deux dates. Idempotent. Retourne le nombre créé."""
    annee = await annee_courante(db)
    if annee is None:
        return 0
    requete = (select(CreneauHoraire, Cours.professeur_id, Semestre.date_debut, Semestre.date_fin)
               .join(Cours, Cours.id == CreneauHoraire.cours_id).join(Semestre, Semestre.id == Cours.semestre_id)
               .join(Classe, Classe.id == Cours.classe_id)
               .where(Semestre.annee_id == annee.id, CreneauHoraire.est_actif.is_(True)))
    if section_ids is not None:  # une section ne génère que les séances de ses classes
        requete = requete.where(Classe.section_id.in_(section_ids))
    lignes = (await db.execute(requete)).all()
    a_creer: list[dict] = []
    for cr, prof_id, sem_debut, sem_fin in lignes:
        jour, limite = max(date_debut, sem_debut), min(date_fin, sem_fin)
        jour += timedelta(days=(cr.jour_semaine - jour.isoweekday()) % 7)
        while jour <= limite:
            a_creer.append(dict(
                id=uuid.uuid4(), creneau_id=cr.id, cours_id=cr.cours_id, professeur_id=prof_id, date_seance=jour,
                heure_debut_prevue=cr.heure_debut, heure_fin_prevue=cr.heure_fin, statut=StatutSeance.PLANIFIEE,
                liste_validee=False, created_at=maintenant(), updated_at=maintenant()))
            jour += timedelta(days=7)
    crees = 0
    for i in range(0, len(a_creer), 500):
        res = await db.execute(insert(Seance).values(a_creer[i:i + 500])
                               .on_conflict_do_nothing(index_elements=["creneau_id", "date_seance"]))
        crees += res.rowcount or 0
    return crees


# ======================================================================================
# PROFESSEUR : lancer / valider
# ======================================================================================
async def _classe_de_seance(db: AsyncSession, seance: Seance) -> Classe:
    return (await db.execute(select(Classe).join(Cours, Cours.classe_id == Classe.id).where(Cours.id == seance.cours_id))).scalar_one()


async def lancer_seance(db: AsyncSession, seance_id: uuid.UUID, prof: Utilisateur, mode: ModeAppel) -> Seance:
    s = await db.get(Seance, seance_id, with_for_update=True)
    if s is None or s.professeur_id != prof.id:
        raise _http(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if s.statut == StatutSeance.OUVERTE:
        return s  # idempotent : relancer renvoie le même code
    if s.statut != StatutSeance.PLANIFIEE:
        raise _http(status.HTTP_409_CONFLICT, "Cette séance ne peut plus être lancée")
    prm = await parametres.charger(db)
    maint = maintenant_local()
    if s.date_seance != maint.date():
        raise _http(status.HTTP_409_CONFLICT, "Cette séance n'est pas prévue aujourd'hui")
    debut, fin = _horodatage(s.date_seance, s.heure_debut_prevue, maint.tzinfo), _horodatage(s.date_seance, s.heure_fin_prevue, maint.tzinfo)
    if maint < debut - timedelta(minutes=prm.ouverture_avant_minutes):
        raise _http(status.HTTP_409_CONFLICT, "Trop tôt : la séance pourra être lancée peu avant son début")
    if maint > fin:
        raise _http(status.HTTP_409_CONFLICT, "L'heure de la séance est passée")

    s.statut, s.mode_appel, s.ouverte_le = StatutSeance.OUVERTE, mode, maintenant()
    s.code_pointage = "".join(secrets.choice(ALPHABET_CODE) for _ in range(6))
    s.qr_secret = secrets.token_hex(16)
    # Présence du professeur : calculée automatiquement, présent dès qu'il lance la séance
    db.add(PresenceProfesseur(seance_id=s.id, professeur_id=prof.id, statut=StatutPresence.PRESENT, calcule_le=maintenant()))
    await assurer_profils_etudiants(db, await _classe_de_seance(db, s))
    await db.commit()
    return s


async def roster(db: AsyncSession, seance: Seance) -> list[dict]:
    """Tous les étudiants de la classe avec leur statut pour cette séance (None = pas encore pointé)."""
    classe = await _classe_de_seance(db, seance)
    lignes = (await db.execute(
        select(Utilisateur.id, Utilisateur.nom, Utilisateur.postnom, Utilisateur.prenom, PresenceEtudiant.statut,
               PresenceEtudiant.mode_pointage, PresenceEtudiant.pointe_le, PresenceEtudiant.gps_valide)
        .outerjoin(PresenceEtudiant, and_(PresenceEtudiant.etudiant_id == Utilisateur.id, PresenceEtudiant.seance_id == seance.id))
        .where(Utilisateur.classe_salle_id == classe.classe_salle_id, Utilisateur.est_actif.is_(True),
               Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value))
        .order_by(Utilisateur.nom, Utilisateur.prenom)
    )).all()
    return [dict(etudiant_id=i, nom=n, postnom=p, prenom=pr, statut=st, mode_pointage=m, pointe_le=t, gps_valide=g)
            for i, n, p, pr, st, m, t, g in lignes]


async def _appliquer_manuel(db: AsyncSession, seance: Seance, items: list[PresenceManuelleItem]) -> None:
    if not items:
        return
    ids_classe = {r["etudiant_id"] for r in await roster(db, seance)}
    inconnus = [i.etudiant_id for i in items if i.etudiant_id not in ids_classe]
    if inconnus:
        raise _http(422, "Certains étudiants n'appartiennent pas à cette classe")
    await assurer_profils_etudiants(db, await _classe_de_seance(db, seance))
    for it in items:
        ins = insert(PresenceEtudiant).values(
            seance_id=seance.id, etudiant_id=it.etudiant_id, statut=it.statut, mode_pointage=ModePointage.MANUEL, pointe_le=maintenant())
        await db.execute(ins.on_conflict_do_update(
            index_elements=["seance_id", "etudiant_id"],
            set_={"statut": it.statut, "mode_pointage": ModePointage.MANUEL, "updated_at": maintenant()}))


async def appel_manuel(db: AsyncSession, seance_id: uuid.UUID, prof: Utilisateur, items: list[PresenceManuelleItem]) -> Seance:
    s = await db.get(Seance, seance_id, with_for_update=True)
    if s is None or s.professeur_id != prof.id:
        raise _http(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if s.statut != StatutSeance.OUVERTE:
        raise _http(status.HTTP_409_CONFLICT, "La séance doit être ouverte pour faire l'appel")
    await _appliquer_manuel(db, s, items)
    await db.commit()
    return s


async def _cloturer(db: AsyncSession, s: Seance, validee: bool) -> None:
    """Marque ABSENT les étudiants de la classe non pointés et clôture la séance.
    `validee=False` : clôture automatique (le professeur n'a pas validé) → `liste_validee` reste faux."""
    classe = await _classe_de_seance(db, s)
    await assurer_profils_etudiants(db, classe)
    source = select(func.gen_random_uuid(), literal(s.id), Utilisateur.id, literal(StatutPresence.ABSENT.value),
                    literal(ModePointage.MANUEL.value), func.now()).where(
        Utilisateur.classe_salle_id == classe.classe_salle_id, Utilisateur.est_actif.is_(True),
        Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value))
    await db.execute(insert(PresenceEtudiant).from_select(
        ["id", "seance_id", "etudiant_id", "statut", "mode_pointage", "pointe_le"], source, include_defaults=False)
        .on_conflict_do_nothing(index_elements=["seance_id", "etudiant_id"]))
    s.statut, s.cloturee_le = StatutSeance.CLOTUREE, maintenant()
    if validee:
        s.liste_validee, s.validee_le = True, maintenant()


async def valider_liste(db: AsyncSession, seance_id: uuid.UUID, prof: Utilisateur, items: list[PresenceManuelleItem]) -> dict:
    """Clôture la séance : applique les corrections, marque ABSENT les étudiants non pointés, verrouille la liste."""
    s = await db.get(Seance, seance_id, with_for_update=True)
    if s is None or s.professeur_id != prof.id:
        raise _http(status.HTTP_404_NOT_FOUND, "Séance introuvable")
    if s.statut != StatutSeance.OUVERTE:
        raise _http(status.HTTP_409_CONFLICT, "La séance n'est pas ouverte")
    await _appliquer_manuel(db, s, items)
    await _cloturer(db, s, validee=True)
    await db.commit()
    lignes = await roster(db, s)
    return {"seance_id": s.id, "presents": sum(1 for r in lignes if r["statut"] in PRESENTS),
            "absents": sum(1 for r in lignes if r["statut"] == StatutPresence.ABSENT), "total": len(lignes)}


# ======================================================================================
# ÉTUDIANT : pointage QR / code + GPS
# ======================================================================================
async def pointer(db: AsyncSession, etudiant: Utilisateur, data: PointageRequest) -> PresenceEtudiant:
    annee = await annee_courante(db)
    classe = await classe_de_salle(db, etudiant.classe_salle_id, annee.id) if annee and etudiant.classe_salle_id else None
    if classe is None:
        raise _http(status.HTTP_409_CONFLICT, "Votre classe n'est pas encore configurée pour la présence")

    saisie = (data.code or "").strip().upper()
    seance_id, code = data.seance_id, saisie
    if ":" in saisie:  # contenu d'un QR : « <seance_id>:<code> »
        morceau, code = saisie.split(":", 1)
        try:
            seance_id = uuid.UUID(morceau.lower())
        except ValueError:
            raise _http(status.HTTP_404_NOT_FOUND, "QR code invalide")
    requete = (select(Seance).join(Cours, Cours.id == Seance.cours_id)
               .where(Cours.classe_id == classe.id, Seance.statut == StatutSeance.OUVERTE, Seance.code_pointage == code))
    if seance_id:
        requete = requete.where(Seance.id == seance_id)
    seance = (await db.execute(requete.limit(1))).scalar_one_or_none()
    if seance is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Code invalide ou séance fermée")

    await assurer_profil_etudiant(db, etudiant, classe)  # avant toute alerte : elle référence ce profil
    # --- GPS : un seul périmètre (centre + rayon) défini hors application
    prm = await parametres.charger(db)
    distance = distance_metres(data.latitude, data.longitude, prm.gps_latitude, prm.gps_longitude)
    if distance > prm.gps_rayon_metres:
        db.add(AlerteSection(
            section_id=classe.section_id, type=TypeAlerte.POINTAGE_HORS_PERIMETRE, seance_id=seance.id, etudiant_id=etudiant.id,
            message=f"{etudiant.prenom} {etudiant.nom} a tenté de pointer à {round(distance)} m du périmètre."))
        await db.commit()  # l'alerte survit à l'erreur
        raise _http(status.HTTP_403_FORBIDDEN, f"Vous êtes hors du périmètre autorisé ({round(distance)} m, rayon {prm.gps_rayon_metres} m)")

    # Pas de notion de retard : le code peut être lancé n'importe quand avant la fin du cours (ex. en fin de séance)
    res = await db.execute(insert(PresenceEtudiant).values(
        seance_id=seance.id, etudiant_id=etudiant.id, statut=StatutPresence.PRESENT,
        mode_pointage=ModePointage.QR_CODE if ":" in saisie else ModePointage.CODE, pointe_le=maintenant(),
        pointe_hors_ligne=data.pointe_hors_ligne, latitude=data.latitude, longitude=data.longitude,
        distance_metres=distance, gps_valide=True,
    ).on_conflict_do_nothing(index_elements=["seance_id", "etudiant_id"]).returning(PresenceEtudiant.id))
    if res.scalar_one_or_none() is None:
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Votre présence est déjà enregistrée pour cette séance")
    await db.commit()
    return (await db.execute(select(PresenceEtudiant).where(
        PresenceEtudiant.seance_id == seance.id, PresenceEtudiant.etudiant_id == etudiant.id))).scalar_one()


# ======================================================================================
# TÂCHE PÉRIODIQUE : séances du jour + professeurs absents
# ======================================================================================
async def marquer_professeurs_absents(db: AsyncSession) -> int:
    """Séance non lancée à la fin de l'heure → NON_LANCEE + professeur ABSENT (calcul automatique) + alerte Section.
    `SKIP LOCKED` : plusieurs workers peuvent exécuter la tâche sans se marcher dessus."""
    maint = maintenant_local()
    lignes = (await db.execute(
        select(Seance, Classe.section_id, Cours.intitule)
        .join(Cours, Cours.id == Seance.cours_id).join(Classe, Classe.id == Cours.classe_id)
        .where(Seance.statut == StatutSeance.PLANIFIEE,
               (Seance.date_seance < maint.date()) | ((Seance.date_seance == maint.date()) & (Seance.heure_fin_prevue <= maint.time())))
        .with_for_update(of=Seance, skip_locked=True).limit(500)
    )).all()
    for s, section_id, intitule in lignes:
        s.statut = StatutSeance.NON_LANCEE
        if s.professeur_id:
            db.add(PresenceProfesseur(seance_id=s.id, professeur_id=s.professeur_id, statut=StatutPresence.ABSENT,
                                      calcule_automatiquement=True, calcule_le=maintenant()))
            db.add(AlerteSection(section_id=section_id, type=TypeAlerte.PROFESSEUR_ABSENT, seance_id=s.id,
                                 message=f"Séance non lancée : {intitule} du {s.date_seance.strftime('%d/%m')} à {s.heure_debut_prevue.strftime('%H:%M')}."))
    await db.commit()
    return len(lignes)


async def cloturer_seances_oubliees(db: AsyncSession) -> int:
    """Séance restée OUVERTE longtemps après son heure de fin (AUTO_CLOTURE_MINUTES) : les non-pointés deviennent
    absents et la séance est clôturée, sans validation du professeur (`liste_validee` = faux). Idempotent, multi-workers."""
    limite = maintenant_local() - timedelta(minutes=settings.AUTO_CLOTURE_MINUTES)
    lignes = (await db.execute(
        select(Seance).where(Seance.statut == StatutSeance.OUVERTE,
                             (Seance.date_seance < limite.date()) | ((Seance.date_seance == limite.date()) & (Seance.heure_fin_prevue <= limite.time())))
        .with_for_update(of=Seance, skip_locked=True).limit(200))).scalars().all()
    for s in lignes:
        await _cloturer(db, s, validee=False)
    await db.commit()
    return len(lignes)


async def tache_seances(db: AsyncSession) -> None:
    jour = maintenant_local().date()
    await generer_seances(db, jour, jour + timedelta(days=1))
    await db.commit()
    await marquer_professeurs_absents(db)
    await cloturer_seances_oubliees(db)
