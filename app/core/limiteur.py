"""Limitation des tentatives de connexion (anti-devinage de mot de passe).

État en base (table `core_tentatives_connexion`) : les compteurs sont donc communs à tous les workers gunicorn.
Deux clés : l'email saisi (existant ou non : aucune fuite d'information) et l'adresse IP.
Derrière un proxy, lancer uvicorn avec `--proxy-headers` pour que l'IP vue soit celle du client.
"""
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base import maintenant
from app.core.config import settings
from app.core.models import TentativeConnexion


def cles(email: str, ip: str | None) -> list[tuple[str, int]]:
    """(clé, seuil d'échecs) à surveiller pour une tentative."""
    res = [(f"email:{email.strip().lower()}"[:320], settings.LOGIN_MAX_ECHECS_EMAIL)]
    if ip:
        res.append((f"ip:{ip}", settings.LOGIN_MAX_ECHECS_IP))
    return res


async def verifier(db: AsyncSession, surveillees: list[tuple[str, int]]) -> None:
    """429 si une des clés est bloquée (même avec le bon mot de passe)."""
    maint = maintenant()
    fin = await db.scalar(select(TentativeConnexion.bloque_jusqua).where(
        TentativeConnexion.cle.in_([c for c, _ in surveillees]), TentativeConnexion.bloque_jusqua > maint)
        .order_by(TentativeConnexion.bloque_jusqua.desc()).limit(1))
    if fin is not None:
        reste = max(1, int((fin - maint).total_seconds()))
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Trop de tentatives. Réessayez dans {max(1, -(-reste // 60))} min.",
                            headers={"Retry-After": str(reste)})


async def enregistrer_echec(db: AsyncSession, surveillees: list[tuple[str, int]]) -> None:
    """Compte un échec par clé (fenêtre glissante) ; au seuil, bloque la clé. Un seul INSERT … ON CONFLICT par clé."""
    maint = maintenant()
    ancienne = maint - timedelta(minutes=settings.LOGIN_FENETRE_MINUTES)
    for cle, seuil in surveillees:
        T = TentativeConnexion
        echecs = (await db.execute(
            insert(T).values(cle=cle, echecs=1, debut=maint)
            .on_conflict_do_update(index_elements=[T.cle], set_={
                "echecs": case((T.debut < ancienne, 1), else_=T.echecs + 1),
                "debut": case((T.debut < ancienne, maint), else_=T.debut)})
            .returning(T.echecs))).scalar_one()
        if echecs >= seuil:
            await db.execute(update(T).where(T.cle == cle).values(
                echecs=0, bloque_jusqua=maint + timedelta(minutes=settings.LOGIN_BLOCAGE_MINUTES)))


async def reinitialiser(db: AsyncSession, cle: str) -> None:
    """Connexion réussie : l'email repart de zéro (le compteur IP, lui, n'est pas remis à zéro)."""
    await db.execute(delete(TentativeConnexion).where(TentativeConnexion.cle == cle))
