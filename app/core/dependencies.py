"""Dépendances FastAPI du noyau : session, utilisateur connecté, contrôle d'accès par rôles (RBAC)."""
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db  # ré-exporté : `from app.core.dependencies import get_db`
from app.core.models import RoleCode, Utilisateur, perimetres_utilisateur
from app.core.security import decoder_token

# tokenUrl : permet le bouton « Authorize » de Swagger (/api/docs)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

__all__ = ["Perimetre", "perimetre_de", "get_current_user", "get_db", "get_perimetre", "get_perimetre_section", "require_role"]


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> Utilisateur:
    """Décode l'access token JWT puis recharge l'utilisateur en base (compte désactivé = accès coupé immédiatement)."""
    erreur = HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise",
                           headers={"WWW-Authenticate": "Bearer"})
    if token is None:
        raise erreur
    try:
        utilisateur_id = uuid.UUID(decoder_token(token, "access")["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise erreur
    user = (await db.execute(select(Utilisateur).where(Utilisateur.id == utilisateur_id))).scalar_one_or_none()
    if user is None or not user.est_actif:
        raise erreur
    return user


def require_role(roles: Sequence[RoleCode | str]) -> Callable[..., Utilisateur]:
    """Fabrique de dépendance : `Depends(require_role([RoleCode.SECTION]))`.

    STRICT : aucun rôle n'en remplace un autre (l'administrateur n'est pas une « super-section »).
    Pour ouvrir une route aux deux, les citer : `require_role([RoleCode.SECTION, RoleCode.ADMIN])`.
    """
    autorises = {r.value if isinstance(r, RoleCode) else r for r in roles}

    async def _verifier(user: Utilisateur = Depends(get_current_user)) -> Utilisateur:
        if not autorises & set(user.codes_roles):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
        return user

    return _verifier


@dataclass(frozen=True)
class Perimetre:
    """Ce qu'un utilisateur a le droit de voir : tout (administrateur, lecture) ou ses périmètres (section)."""
    user: Utilisateur
    tous: bool
    ids: frozenset[uuid.UUID]

    def autorise(self, perimetre_id: uuid.UUID | None) -> bool:
        return self.tous or (perimetre_id is not None and perimetre_id in self.ids)

    def condition(self, colonne):
        """Condition SQL de cloisonnement sur une colonne contenant un identifiant de périmètre."""
        return true() if self.tous else colonne.in_(self.ids)


async def _perimetres(db: AsyncSession, user: Utilisateur, tous: bool) -> Perimetre:
    ids = (await db.execute(select(perimetres_utilisateur.c.perimetre_id)
                            .where(perimetres_utilisateur.c.utilisateur_id == user.id))).scalars().all()
    return Perimetre(user=user, tous=tous, ids=frozenset(ids))


async def get_perimetre(user: Utilisateur = Depends(require_role([RoleCode.SECTION, RoleCode.ADMIN])),
                        db: AsyncSession = Depends(get_db)) -> Perimetre:
    """LECTURE : la section voit ses périmètres, l'administrateur voit tout."""
    return await _perimetres(db, user, tous=RoleCode.ADMIN.value in user.codes_roles)


async def get_perimetre_section(user: Utilisateur = Depends(require_role([RoleCode.SECTION])),
                                db: AsyncSession = Depends(get_db)) -> Perimetre:
    """ÉCRITURE pédagogique : réservée à la section, et seulement dans ses périmètres (jamais « tous »)."""
    return await _perimetres(db, user, tous=False)


async def perimetre_de(db: AsyncSession, user: Utilisateur) -> Perimetre:
    """Périmètre d'un utilisateur déjà authentifié (pour les routes ouvertes à plusieurs rôles)."""
    return await _perimetres(db, user, tous=RoleCode.ADMIN.value in user.codes_roles)
