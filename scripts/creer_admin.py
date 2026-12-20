"""Crée (ou ignore si existant) le premier compte ADMIN et les rôles du noyau.

Usage : python -m scripts.creer_admin admin@univ.cd 'MotDePasse123' Nom Prenom
"""
import asyncio
import sys

from fastapi import HTTPException

from app.core import auth_service
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import charger_modules, synchroniser_roles


async def main(email: str, mot_de_passe: str, nom: str, prenom: str) -> None:
    modules = charger_modules()
    async with SessionLocal() as db:
        await synchroniser_roles(db, modules)
        try:
            user = await auth_service.creer_compte_prive(
                db, email=email, mot_de_passe=mot_de_passe, nom=nom, prenom=prenom, postnom=None, role=RoleCode.ADMIN
            )
            print(f"Admin créé : {user.email}")
        except HTTPException as e:
            print(f"Ignoré : {e.detail}")
    await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit("Usage : python -m scripts.creer_admin <email> <mot_de_passe> <nom> <prenom>")
    asyncio.run(main(*sys.argv[1:5]))
