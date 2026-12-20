"""Hachage Argon2 (passlib) et jetons JWT (access + refresh)."""
import asyncio
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from passlib.context import CryptContext

from app.core.config import settings

TypeToken = Literal["access", "refresh"]

pwd_context = CryptContext(
    schemes=["argon2"], deprecated="auto",
    argon2__memory_cost=65536, argon2__time_cost=3, argon2__parallelism=2,
)


# Argon2 est volontairement coûteux (CPU) : on le sort de la boucle d'événements
async def hacher_mot_de_passe(mot_de_passe: str) -> str:
    return await asyncio.to_thread(pwd_context.hash, mot_de_passe)


async def verifier_mot_de_passe(mot_de_passe: str, hash_stocke: str) -> bool:
    return await asyncio.to_thread(pwd_context.verify, mot_de_passe, hash_stocke)


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


def _encoder(claims: dict) -> str:
    return jwt.encode(claims, settings.JWT_SECRET_KEY.get_secret_value(), algorithm=settings.JWT_ALGORITHME)


def creer_access_token(utilisateur_id: uuid.UUID, roles: list[str]) -> str:
    """Jeton court (15 min par défaut) : porte l'identité et les rôles."""
    maintenant = _maintenant()
    return _encoder({
        "sub": str(utilisateur_id), "roles": roles, "type": "access",
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    })


def creer_refresh_token(utilisateur_id: uuid.UUID, jti: str | None = None) -> tuple[str, str, datetime]:
    """Jeton long, révocable : son `jti` est enregistré en base (table core_refresh_tokens)."""
    maintenant = _maintenant()
    jti = jti or uuid.uuid4().hex
    expire = maintenant + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_JOURS)
    token = _encoder({"sub": str(utilisateur_id), "type": "refresh", "jti": jti, "iat": maintenant, "exp": expire})
    return token, jti, expire


def decoder_token(token: str, type_attendu: TypeToken) -> dict:
    """Décode et valide un JWT. Lève jwt.PyJWTError si invalide/expiré/mauvais type."""
    claims = jwt.decode(token, settings.JWT_SECRET_KEY.get_secret_value(), algorithms=[settings.JWT_ALGORITHME])
    if claims.get("type") != type_attendu:
        raise jwt.InvalidTokenError("Type de jeton inattendu")
    return claims


def hacher_jeton_opaque(valeur: str) -> str:
    """SHA-256 pour stocker les jetons d'invitation (on ne stocke jamais la valeur en clair)."""
    return hashlib.sha256(valeur.encode()).hexdigest()


# Hash factice : vérifié quand l'email n'existe pas, pour que la durée de réponse du login ne révèle
# pas si un compte existe (protection contre l'énumération d'utilisateurs).
HASH_FACTICE: str = pwd_context.hash("mot-de-passe-factice")
