"""Logique métier du noyau : connexion, rotation des refresh tokens, inscription étudiant, invitations.

Les routes (auth_routes.py) restent minces ; tout ce qui touche à la base et aux règles métier est ici.
Chaque fonction gère sa propre transaction (commit/rollback).
"""
import secrets
import uuid
from datetime import timedelta

import jwt
from fastapi import HTTPException, status
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import limiteur
from app.core.base import maintenant
from app.core.config import settings
from app.core.identity import verify_student_identity
from app.core.models import (AlerteInscription, ClasseSalle, Invitation, RefreshToken, Role, RoleCode,
                             StatutAlerte, TypeAlerteInscription, Utilisateur)
from app.core.schemas import (ActivationProfesseur, InscriptionEtudiant, InvitationCreate, InvitationCreee, TokenPair)
from app.core.security import (HASH_FACTICE, creer_access_token, creer_refresh_token, decoder_token,
                               hacher_jeton_opaque, hacher_mot_de_passe, verifier_mot_de_passe)


def _http(code: int, detail: str) -> HTTPException:
    return HTTPException(code, detail)


def _non_authentifie(detail: str = "Identifiants invalides") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


async def charger_role(db: AsyncSession, code: RoleCode | str) -> Role:
    valeur = code.value if isinstance(code, RoleCode) else code
    role = (await db.execute(select(Role).where(Role.code == valeur))).scalar_one_or_none()
    if role is None:  # ne doit jamais arriver : les rôles sont créés au démarrage
        raise _http(500, f"Rôle système manquant : {valeur}")
    return role


# ======================================================================================
# AUTHENTIFICATION (JWT)
# ======================================================================================
async def authentifier(db: AsyncSession, email: str, mot_de_passe: str) -> Utilisateur:
    """Vérifie email + mot de passe. Même message d'erreur quelle que soit la cause (anti-énumération)."""
    user = (await db.execute(select(Utilisateur).where(Utilisateur.email == email.lower()))).scalar_one_or_none()
    hash_a_verifier = user.mot_de_passe_hash if user and user.mot_de_passe_hash else HASH_FACTICE
    mot_de_passe_ok = await verifier_mot_de_passe(mot_de_passe, hash_a_verifier)
    if not (user and user.mot_de_passe_hash and mot_de_passe_ok and user.est_actif):
        raise _non_authentifie()
    user.derniere_connexion = maintenant()
    return user


def _emettre_paire(db: AsyncSession, user: Utilisateur, famille_id: uuid.UUID | None,
                   user_agent: str | None, ip: str | None) -> tuple[TokenPair, str]:
    """Crée access + refresh token ; le refresh est enregistré (hashé) pour pouvoir être révoqué."""
    acces = creer_access_token(user.id, user.codes_roles)
    refresh, jti, expire = creer_refresh_token(user.id)
    db.add(RefreshToken(
        utilisateur_id=user.id, jti=jti, token_hash=hacher_jeton_opaque(refresh),
        famille_id=famille_id or uuid.uuid4(), expire_le=expire,
        user_agent=(user_agent or "")[:255] or None, adresse_ip=ip,
    ))
    paire = TokenPair(access_token=acces, refresh_token=refresh,
                      expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return paire, jti


async def connecter(db: AsyncSession, email: str, mot_de_passe: str,
                    user_agent: str | None, ip: str | None) -> TokenPair:
    surveillees = limiteur.cles(email, ip)
    await limiteur.verifier(db, surveillees)  # 429 si l'email ou l'IP est bloqué
    try:
        user = await authentifier(db, email, mot_de_passe)
    except HTTPException as e:
        if e.status_code == status.HTTP_401_UNAUTHORIZED:
            await limiteur.enregistrer_echec(db, surveillees)
            await db.commit()  # le compteur doit survivre à l'erreur
        raise
    await limiteur.reinitialiser(db, surveillees[0][0])
    paire, _ = _emettre_paire(db, user, None, user_agent, ip)
    await db.commit()
    return paire


async def rafraichir(db: AsyncSession, refresh_token: str, user_agent: str | None, ip: str | None) -> TokenPair:
    """Rotation : l'ancien refresh token est révoqué, un nouveau couple est émis.

    Si un refresh token DÉJÀ révoqué est présenté (rejeu = vol probable), toute sa « famille » est révoquée.
    Le verrou de ligne (FOR UPDATE) empêche deux rotations simultanées du même jeton.
    """
    try:
        decoder_token(refresh_token, "refresh")
    except jwt.PyJWTError:
        raise _non_authentifie("Refresh token invalide ou expiré")

    ligne = (await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hacher_jeton_opaque(refresh_token)).with_for_update()
    )).scalar_one_or_none()
    if ligne is None:
        raise _non_authentifie("Refresh token inconnu")

    maint = maintenant()
    if ligne.est_revoque:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.famille_id == ligne.famille_id, RefreshToken.est_revoque.is_(False))
            .values(est_revoque=True, revoque_le=maint)
        )
        await db.commit()
        raise _non_authentifie("Refresh token révoqué")
    if ligne.expire_le <= maint:
        raise _non_authentifie("Refresh token expiré")

    user = await db.get(Utilisateur, ligne.utilisateur_id)
    if user is None or not user.est_actif:
        raise _non_authentifie("Compte désactivé")

    ligne.est_revoque, ligne.revoque_le = True, maint
    paire, nouveau_jti = _emettre_paire(db, user, ligne.famille_id, user_agent, ip)
    ligne.remplace_par_jti = nouveau_jti
    await db.commit()
    return paire


async def deconnecter(db: AsyncSession, refresh_token: str) -> None:
    """Révoque le refresh token (idempotent : un jeton inconnu ou déjà révoqué ne provoque pas d'erreur)."""
    ligne = (await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hacher_jeton_opaque(refresh_token)).with_for_update()
    )).scalar_one_or_none()
    if ligne and not ligne.est_revoque:
        ligne.est_revoque, ligne.revoque_le = True, maintenant()
    await db.commit()


# ======================================================================================
# INSCRIPTION ÉTUDIANT (self-service)
# ======================================================================================
async def _alerte_quota_bloque(db: AsyncSession, data: InscriptionEtudiant, classe: ClasseSalle) -> None:
    """Trace la tentative bloquée pour la Section (une seule alerte en attente par email et par classe)."""
    email = data.email.lower()
    deja = await db.scalar(
        select(AlerteInscription.id).where(
            AlerteInscription.type == TypeAlerteInscription.QUOTA_DEPASSE,
            AlerteInscription.statut == StatutAlerte.EN_ATTENTE,
            AlerteInscription.classe_salle_id == classe.id,
            AlerteInscription.donnees["email"].astext == email,
        ).limit(1)
    )
    if deja is None:
        db.add(AlerteInscription(
            classe_salle_id=classe.id, type=TypeAlerteInscription.QUOTA_DEPASSE,
            message=f"Quota atteint pour {classe.nom} : inscription de {data.prenom} {data.nom} bloquée.",
            donnees={"email": email, "nom": data.nom, "prenom": data.prenom, "postnom": data.postnom},
        ))


async def inscrire_etudiant(db: AsyncSession, data: InscriptionEtudiant) -> tuple[Utilisateur, bool]:
    """Inscription d'un étudiant. Retourne (utilisateur, identite_verifiee).

    Règles :
      1. Email déjà pris → 409.
      2. QUOTA : réservation d'une place par UN SEUL `UPDATE ... WHERE quota_actuel < quota_max` (atomique).
         Sans place (et sans déblocage par la Section) → alerte QUOTA_DEPASSE + erreur 403.
      3. IDENTITÉ : le triplet Nom/Prénom/Post-nom est comparé à la base de référence. S'il ne correspond pas,
         le compte est créé QUAND MÊME (l'étudiant n'est pas bloqué) avec est_verifie=False, et une alerte
         NOM_INCOHERENT est envoyée à la Section.
      Tout se passe dans une seule transaction : si l'INSERT échoue, la place réservée est restituée.
    """
    email = data.email.lower()
    if await db.scalar(select(Utilisateur.id).where(Utilisateur.email == email)):
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")

    classe = await db.get(ClasseSalle, data.classe_salle_id)
    if classe is None or not classe.est_active:
        raise _http(status.HTTP_404_NOT_FOUND, "Classe/salle introuvable")
    if classe.perimetre_id is None:  # classe pas encore rattachée à une section : personne ne verrait l'étudiant
        raise _http(status.HTTP_409_CONFLICT, "Cette classe n'est pas encore ouverte aux inscriptions")

    identite_ok = await verify_student_identity(data.nom, data.prenom, data.postnom)
    hash_mdp = await hacher_mot_de_passe(data.mot_de_passe)  # avant de réserver la place (verrou plus court)

    # Réservation atomique de la place : sûre même avec des centaines d'inscriptions simultanées
    reservation = await db.execute(
        update(ClasseSalle)
        .where(
            ClasseSalle.id == classe.id,
            or_(ClasseSalle.quota_actuel < ClasseSalle.quota_max, ClasseSalle.quota_debloque.is_(True)),
        )
        .values(quota_actuel=ClasseSalle.quota_actuel + 1)
        .returning(ClasseSalle.id)
        .execution_options(synchronize_session=False)
    )
    if reservation.scalar_one_or_none() is None:
        await _alerte_quota_bloque(db, data, classe)
        await db.commit()  # l'alerte doit survivre à l'erreur 403
        raise _http(status.HTTP_403_FORBIDDEN, "Quota atteint pour cette classe/salle. La section a été prévenue.")

    role = await charger_role(db, RoleCode.ETUDIANT)
    user = Utilisateur(
        email=email, mot_de_passe_hash=hash_mdp, nom=data.nom, postnom=data.postnom, prenom=data.prenom,
        est_actif=True, est_verifie=identite_ok, classe_salle_id=classe.id, roles=[role],
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:  # course : le même email vient d'être inscrit en parallèle
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")

    if not identite_ok:
        db.add(AlerteInscription(
            utilisateur_id=user.id, classe_salle_id=classe.id, type=TypeAlerteInscription.NOM_INCOHERENT,
            message=f"Identité non reconnue : {data.nom} {data.postnom or ''} {data.prenom} ({email}).".replace("  ", " "),
            donnees={"nom": data.nom, "postnom": data.postnom, "prenom": data.prenom, "email": email},
        ))
    await db.commit()
    return user, identite_ok


# ======================================================================================
# PROFESSEURS (sur invitation)
# ======================================================================================
async def creer_invitation(db: AsyncSession, data: InvitationCreate, invite_par: Utilisateur) -> tuple[Invitation, str]:
    """La Section invite un professeur : compte INACTIF créé + jeton d'activation unique (72 h par défaut)."""
    email = data.email.lower()
    if await db.scalar(select(Utilisateur.id).where(Utilisateur.email == email)):
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")

    role = await charger_role(db, RoleCode.PROFESSEUR)
    user = Utilisateur(
        email=email, mot_de_passe_hash=None, nom=data.nom, postnom=data.postnom, prenom=data.prenom,
        est_actif=False, est_verifie=False, roles=[role],
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")

    jeton = secrets.token_urlsafe(32)  # valeur montrée UNE fois ; seul son SHA-256 est stocké
    invitation = Invitation(
        email=email, role_code=RoleCode.PROFESSEUR.value, jeton_hash=hacher_jeton_opaque(jeton),
        expire_le=maintenant() + timedelta(hours=settings.INVITATION_EXPIRE_HEURES),
        utilisateur_id=user.id, invite_par_id=invite_par.id, contexte=data.contexte,
    )
    db.add(invitation)
    await db.commit()
    return invitation, jeton


async def activer_professeur(db: AsyncSession, data: ActivationProfesseur) -> Utilisateur:
    """Le professeur ouvre le lien et choisit son mot de passe : le compte devient actif et vérifié."""
    invitation = (await db.execute(
        select(Invitation).where(Invitation.jeton_hash == hacher_jeton_opaque(data.jeton)).with_for_update()
    )).scalar_one_or_none()
    if invitation is None or invitation.utilisateur_id is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Invitation invalide")
    if invitation.utilise_le is not None:
        raise _http(status.HTTP_409_CONFLICT, "Cette invitation a déjà été utilisée")
    if invitation.expire_le <= maintenant():
        raise _http(status.HTTP_410_GONE, "Invitation expirée : demandez-en une nouvelle à la section")

    user = await db.get(Utilisateur, invitation.utilisateur_id)
    if user is None:
        raise _http(status.HTTP_404_NOT_FOUND, "Invitation invalide")
    user.mot_de_passe_hash = await hacher_mot_de_passe(data.mot_de_passe)
    user.est_actif = True
    user.est_verifie = True
    invitation.utilise_le = maintenant()
    await db.commit()
    return user


# ======================================================================================
# COMPTES PRIVILÉGIÉS (SECTION / ADMIN) — créés par un administrateur ou le script creer_admin
# ======================================================================================
async def creer_compte_prive(db: AsyncSession, *, email: str, mot_de_passe: str, nom: str, prenom: str,
                             postnom: str | None, role: RoleCode | str, telephone: str | None = None) -> Utilisateur:
    email = email.lower()
    if await db.scalar(select(Utilisateur.id).where(Utilisateur.email == email)):
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")
    r = await charger_role(db, role)
    user = Utilisateur(
        email=email, mot_de_passe_hash=await hacher_mot_de_passe(mot_de_passe), nom=nom, postnom=postnom,
        prenom=prenom, telephone=telephone, est_actif=True, est_verifie=True, roles=[r],
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise _http(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet email")
    return user




def construire_invitation_creee(invitation: Invitation, jeton: str) -> InvitationCreee:
    """Réponse de création/renouvellement : le jeton n'est montré qu'une seule fois."""
    return InvitationCreee(
        id=invitation.id, email=invitation.email, role_code=invitation.role_code, expire_le=invitation.expire_le,
        utilise_le=invitation.utilise_le, jeton=jeton,
        lien_activation=f"{settings.FRONTEND_URL.rstrip('/')}/#/activation?jeton={jeton}",
    )


async def renouveler_invitation(db: AsyncSession, utilisateur_id: uuid.UUID, par: Utilisateur) -> tuple[Invitation, str]:
    """Nouveau lien pour un professeur qui n'a pas encore activé son compte ; les anciens liens sont invalidés."""
    user = await db.get(Utilisateur, utilisateur_id)
    if user is None or RoleCode.PROFESSEUR.value not in user.codes_roles:
        raise _http(status.HTTP_404_NOT_FOUND, "Professeur introuvable")
    if user.mot_de_passe_hash is not None:
        raise _http(status.HTTP_409_CONFLICT, "Ce compte est déjà activé")
    await db.execute(update(Invitation).where(Invitation.utilisateur_id == user.id, Invitation.utilise_le.is_(None))
                     .values(expire_le=maintenant()).execution_options(synchronize_session=False))
    jeton = secrets.token_urlsafe(32)
    invitation = Invitation(
        email=user.email, role_code=RoleCode.PROFESSEUR.value, jeton_hash=hacher_jeton_opaque(jeton),
        expire_le=maintenant() + timedelta(hours=settings.INVITATION_EXPIRE_HEURES),
        utilisateur_id=user.id, invite_par_id=par.id,
    )
    db.add(invitation)
    await db.commit()
    return invitation, jeton
