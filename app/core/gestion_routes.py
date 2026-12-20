"""Gestion du noyau, avec séparation des rôles :
  - SECTION : quotas, alertes d'inscription et étudiants de SES périmètres uniquement ;
  - ADMIN   : comptes (tous rôles), lecture globale. Aucun rôle ne remplace l'autre.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import auth_service
from app.core.audit import auditer
from app.core.base import maintenant
from app.core.dependencies import Perimetre, get_db, get_perimetre, get_perimetre_section, require_role
from app.core.models import (AlerteInscription, ClasseSalle, Invitation, RefreshToken, Role, RoleCode, StatutAlerte,
                             TypeAlerteInscription, Utilisateur)
from app.core.schemas import (ActifUpdate, AlerteInscriptionRead, ClasseSalleCreate, ClasseSalleQuotaUpdate, ClasseSalleRead,
                              CompteCreate, CompteItem, ComptePage, CompteUpdate, EtudiantItem, EtudiantPage, InvitationCreee,
                              NouveauMotDePasse, UtilisateurRead)
from app.core.modules import roles_creables
from app.core.security import hacher_mot_de_passe

router = APIRouter(tags=["gestion"])
exige_admin = require_role([RoleCode.ADMIN])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# ---------------------------------------------------------------- Classes / salles & quotas
@router.get("/classes", response_model=list[ClasseSalleRead])
async def lister_classes(db: AsyncSession = Depends(get_db)):
    """Liste publique des classes ouvertes (alimente le choix de classe du formulaire d'inscription).
    Seules les classes rattachées à une section sont proposées."""
    res = await db.execute(select(ClasseSalle).where(ClasseSalle.est_active.is_(True), ClasseSalle.perimetre_id.is_not(None))
                           .order_by(ClasseSalle.nom))
    return res.scalars().all()


@router.post("/classes", response_model=ClasseSalleRead, status_code=status.HTTP_201_CREATED)
async def creer_classe(data: ClasseSalleCreate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    """Création « nue » (administrateur). Une section crée ses classes via /presence/classes."""
    classe = ClasseSalle(nom=data.nom, quota_max=data.quota_max)
    db.add(classe)
    try:
        await db.flush()
        auditer(db, admin, "classe.creee", cible_type="classe", cible_id=classe.id, details={"nom": data.nom, "quota_max": data.quota_max})
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Une classe porte déjà ce nom")
    return classe


@router.patch("/classes/{classe_id}/quota", response_model=ClasseSalleRead)
async def modifier_quota(classe_id: uuid.UUID, data: ClasseSalleQuotaUpdate, p: Perimetre = Depends(get_perimetre_section),
                         db: AsyncSession = Depends(get_db)):
    """La section relève le quota et/ou DÉBLOQUE les inscriptions de SES classes."""
    classe = await db.get(ClasseSalle, classe_id, with_for_update=True)
    if classe is None or not p.autorise(classe.perimetre_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Classe/salle introuvable")
    if data.quota_max is not None:
        classe.quota_max = data.quota_max
    if data.quota_debloque is not None:
        classe.quota_debloque = data.quota_debloque
        classe.quota_debloque_le = maintenant() if data.quota_debloque else None
    auditer(db, p.user, "quota.modifie", cible_type="classe", cible_id=classe.id, details=data.model_dump(exclude_none=True))
    await db.commit()
    return classe


# ---------------------------------------------------------------- Alertes d'inscription (cloisonnées)
def _alerte_visible(p: Perimetre):
    """Une alerte est visible si sa classe appartient au périmètre de l'utilisateur (l'admin voit tout)."""
    return p.condition(ClasseSalle.perimetre_id)


@router.get("/alertes", response_model=list[AlerteInscriptionRead])
async def lister_alertes(
    statut: StatutAlerte | None = Query(default=StatutAlerte.EN_ATTENTE),
    type: TypeAlerteInscription | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    p: Perimetre = Depends(get_perimetre),
    db: AsyncSession = Depends(get_db),
):
    stmt = (select(AlerteInscription).outerjoin(ClasseSalle, ClasseSalle.id == AlerteInscription.classe_salle_id)
            .where(_alerte_visible(p)).order_by(AlerteInscription.created_at.desc()).limit(limit).offset(offset))
    if statut:
        stmt = stmt.where(AlerteInscription.statut == statut)
    if type:
        stmt = stmt.where(AlerteInscription.type == type)
    return (await db.execute(stmt)).scalars().all()


@router.post("/alertes/{alerte_id}/resoudre", response_model=AlerteInscriptionRead)
async def resoudre_alerte(alerte_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    alerte = await db.get(AlerteInscription, alerte_id, with_for_update=True)
    classe = await db.get(ClasseSalle, alerte.classe_salle_id) if alerte and alerte.classe_salle_id else None
    if alerte is None or classe is None or not p.autorise(classe.perimetre_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alerte introuvable")
    if alerte.statut == StatutAlerte.EN_ATTENTE:
        alerte.statut, alerte.resolu_le, alerte.resolu_par_id = StatutAlerte.RESOLU, maintenant(), p.user.id
        await db.commit()
    return alerte


# ---------------------------------------------------------------- Étudiants (cloisonnés)
def _item(user: Utilisateur, classe_nom: str | None) -> EtudiantItem:
    return EtudiantItem(
        id=user.id, nom=user.nom, postnom=user.postnom, prenom=user.prenom, email=user.email,
        est_actif=user.est_actif, est_verifie=user.est_verifie, classe_salle_id=user.classe_salle_id,
        classe_nom=classe_nom, created_at=user.created_at,
    )


@router.get("/etudiants", response_model=EtudiantPage)
async def lister_etudiants(
    q: str | None = Query(default=None, max_length=100, description="Recherche nom, post-nom, prénom, email"),
    classe_id: uuid.UUID | None = None,
    statut: Literal["verifie", "a_verifier"] | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    p: Perimetre = Depends(get_perimetre),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)]
    if not p.tous:  # section : uniquement les étudiants de ses classes
        conditions.append(Utilisateur.classe_salle_id.in_(select(ClasseSalle.id).where(p.condition(ClasseSalle.perimetre_id))))
    if q and q.strip():
        motif = f"%{q.strip()}%"
        conditions.append(or_(Utilisateur.nom.ilike(motif), Utilisateur.postnom.ilike(motif),
                              Utilisateur.prenom.ilike(motif), Utilisateur.email.ilike(motif)))
    if classe_id:
        conditions.append(Utilisateur.classe_salle_id == classe_id)
    if statut:
        conditions.append(Utilisateur.est_verifie.is_(statut == "verifie"))
    total = await db.scalar(select(func.count()).select_from(Utilisateur).where(*conditions)) or 0
    lignes = (await db.execute(
        select(Utilisateur, ClasseSalle.nom).outerjoin(ClasseSalle, ClasseSalle.id == Utilisateur.classe_salle_id)
        .where(*conditions).order_by(Utilisateur.nom, Utilisateur.prenom).limit(limit).offset(offset)
    )).all()
    return EtudiantPage(items=[_item(u, nom_classe) for u, nom_classe in lignes], total=total)


@router.post("/etudiants/{etudiant_id}/verifier", response_model=EtudiantItem)
async def confirmer_identite(etudiant_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    """La section confirme l'identité d'un étudiant de SES classes : `est_verifie=True`, alertes NOM_INCOHERENT résolues."""
    user = await db.get(Utilisateur, etudiant_id)
    classe = await db.get(ClasseSalle, user.classe_salle_id) if user and user.classe_salle_id else None
    if user is None or RoleCode.ETUDIANT.value not in user.codes_roles or classe is None or not p.autorise(classe.perimetre_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Étudiant introuvable")
    user.est_verifie = True
    await db.execute(
        update(AlerteInscription)
        .where(AlerteInscription.utilisateur_id == user.id, AlerteInscription.type == TypeAlerteInscription.NOM_INCOHERENT,
               AlerteInscription.statut == StatutAlerte.EN_ATTENTE)
        .values(statut=StatutAlerte.RESOLU, resolu_le=maintenant(), resolu_par_id=p.user.id)
        .execution_options(synchronize_session=False)
    )
    auditer(db, p.user, "identite.confirmee", cible_type="utilisateur", cible_id=user.id)
    await db.commit()
    return _item(user, classe.nom)


# ---------------------------------------------------------------- Comptes (ADMINISTRATEUR uniquement)
def _statut(u: Utilisateur) -> str:
    return "en_attente" if u.mot_de_passe_hash is None else ("actif" if u.est_actif else "desactive")


def _compte(u: Utilisateur, expire=None) -> CompteItem:
    return CompteItem(
        id=u.id, nom=u.nom, postnom=u.postnom, prenom=u.prenom, email=u.email, telephone=u.telephone,
        roles=u.codes_roles, statut=_statut(u), est_actif=u.est_actif, invitation_expire_le=expire,
        derniere_connexion=u.derniere_connexion, created_at=u.created_at,
    )


async def _item_compte(db: AsyncSession, u: Utilisateur) -> CompteItem:
    expire = await db.scalar(select(func.max(Invitation.expire_le)).where(
        Invitation.utilisateur_id == u.id, Invitation.utilise_le.is_(None)))
    return _compte(u, expire if u.mot_de_passe_hash is None else None)


async def _cible(db: AsyncSession, compte_id: uuid.UUID) -> Utilisateur:
    user = await db.get(Utilisateur, compte_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Compte introuvable")
    return user


async def _revoquer_sessions(db: AsyncSession, utilisateur_id: uuid.UUID) -> None:
    await db.execute(update(RefreshToken).where(RefreshToken.utilisateur_id == utilisateur_id, RefreshToken.est_revoque.is_(False))
                     .values(est_revoque=True, revoque_le=maintenant()).execution_options(synchronize_session=False))


@router.get("/comptes", response_model=ComptePage)
async def lister_comptes(
    role: str = Query(default="professeur", max_length=40),
    q: str | None = Query(default=None, max_length=100),
    statut: Literal["actif", "en_attente", "desactive"] | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Utilisateur = Depends(exige_admin),
    db: AsyncSession = Depends(get_db),
):
    if role != "professeur" and role not in roles_creables():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Rôle inconnu")
    conditions = [Utilisateur.roles.any(Role.code == role)]
    if q and q.strip():
        motif = f"%{q.strip()}%"
        conditions.append(or_(Utilisateur.nom.ilike(motif), Utilisateur.postnom.ilike(motif),
                              Utilisateur.prenom.ilike(motif), Utilisateur.email.ilike(motif)))
    if statut == "actif":
        conditions.append(Utilisateur.est_actif.is_(True))
    elif statut == "en_attente":
        conditions.append(Utilisateur.mot_de_passe_hash.is_(None))
    elif statut == "desactive":
        conditions += [Utilisateur.est_actif.is_(False), Utilisateur.mot_de_passe_hash.is_not(None)]
    expire = (select(func.max(Invitation.expire_le))
              .where(Invitation.utilisateur_id == Utilisateur.id, Invitation.utilise_le.is_(None)).scalar_subquery())
    total = await db.scalar(select(func.count()).select_from(Utilisateur).where(*conditions)) or 0
    lignes = (await db.execute(select(Utilisateur, expire).where(*conditions)
                               .order_by(Utilisateur.nom, Utilisateur.prenom).limit(limit).offset(offset))).all()
    return ComptePage(items=[_compte(u, e if u.mot_de_passe_hash is None else None) for u, e in lignes], total=total)


@router.post("/comptes", response_model=UtilisateurRead, status_code=status.HTTP_201_CREATED)
async def creer_compte(data: CompteCreate, request: Request, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    """L'ADMIN crée les comptes SECTION et ADMIN, et ceux des rôles de modules « créables » (caissier…)."""
    if data.role not in roles_creables():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ce rôle ne peut pas être créé ici")
    user = await auth_service.creer_compte_prive(
        db, email=data.email, mot_de_passe=data.mot_de_passe, nom=data.nom, prenom=data.prenom,
        postnom=data.postnom, role=data.role, telephone=data.telephone,
    )
    auditer(db, admin, "compte.cree", cible_type="utilisateur", cible_id=user.id, details={"role": data.role, "email": user.email}, ip=_ip(request))
    await db.commit()
    return user


@router.patch("/comptes/{compte_id}", response_model=CompteItem)
async def modifier_compte(compte_id: uuid.UUID, data: CompteUpdate, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    user = await _cible(db, compte_id)
    for champ, valeur in data.model_dump(exclude_unset=True).items():
        setattr(user, champ, valeur.strip() if isinstance(valeur, str) else valeur)
    auditer(db, admin, "compte.modifie", cible_type="utilisateur", cible_id=user.id)
    await db.commit()
    return await _item_compte(db, user)


@router.patch("/comptes/{compte_id}/actif", response_model=CompteItem)
async def activer_desactiver(compte_id: uuid.UUID, data: ActifUpdate, request: Request, admin: Utilisateur = Depends(exige_admin),
                             db: AsyncSession = Depends(get_db)):
    """Désactiver coupe l'accès immédiatement et révoque tous les refresh tokens du compte."""
    user = await _cible(db, compte_id)
    if user.id == admin.id and not data.est_actif:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Vous ne pouvez pas désactiver votre propre compte")
    if user.mot_de_passe_hash is None and data.est_actif:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce compte n'est pas encore activé : renvoyez l'invitation")
    user.est_actif = data.est_actif
    if not data.est_actif:
        await _revoquer_sessions(db, user.id)
    auditer(db, admin, "compte.active" if data.est_actif else "compte.desactive", cible_type="utilisateur", cible_id=user.id, ip=_ip(request))
    await db.commit()
    return await _item_compte(db, user)


@router.post("/comptes/{compte_id}/renvoyer-invitation", response_model=InvitationCreee, status_code=status.HTTP_201_CREATED)
async def renvoyer_invitation(compte_id: uuid.UUID, admin: Utilisateur = Depends(exige_admin), db: AsyncSession = Depends(get_db)):
    invitation, jeton = await auth_service.renouveler_invitation(db, compte_id, admin)
    auditer(db, admin, "invitation.renvoyee", cible_type="utilisateur", cible_id=compte_id)
    await db.commit()
    return auth_service.construire_invitation_creee(invitation, jeton)


@router.post("/comptes/{compte_id}/mot-de-passe", status_code=status.HTTP_204_NO_CONTENT)
async def reinitialiser_mot_de_passe(compte_id: uuid.UUID, data: NouveauMotDePasse, admin: Utilisateur = Depends(exige_admin),
                                     db: AsyncSession = Depends(get_db)) -> Response:
    """Définit un nouveau mot de passe (ADMIN) et déconnecte le compte partout."""
    user = await _cible(db, compte_id)
    if user.mot_de_passe_hash is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce compte n'est pas encore activé")
    user.mot_de_passe_hash = await hacher_mot_de_passe(data.mot_de_passe)
    await _revoquer_sessions(db, user.id)
    auditer(db, admin, "compte.mot_de_passe", cible_type="utilisateur", cible_id=user.id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
