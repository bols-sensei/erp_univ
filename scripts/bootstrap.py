"""Initialisation idempotente pour un hébergement SANS terminal (Render gratuit, etc.) : à lancer à chaque démarrage.

Variables d'environnement lues (toutes facultatives ; sans elles le script ne fait rien) :
  ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NOM, ADMIN_PRENOM      → crée le premier administrateur s'il n'existe pas
  ANNEE_LIBELLE (2026-2027), ANNEE_DEBUT, ANNEE_FIN, ANNEE_FIN_S1, ANNEE_DEBUT_S2 (AAAA-MM-JJ)
                                                             → crée les sections AP/Réseau et l'année courante si absentes
Les rôles du noyau sont toujours synchronisés. Usage : python -m scripts.bootstrap
"""
import asyncio
import os
from datetime import date

from fastapi import HTTPException

from app.core import auth_service
from app.core.database import SessionLocal, engine
from app.core.models import RoleCode
from app.core.modules import charger_modules, synchroniser_roles
from scripts import initialiser_annee


async def main() -> None:
    modules = charger_modules()
    async with SessionLocal() as db:
        await synchroniser_roles(db, modules)
        email, mdp = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
        if email and mdp:
            try:
                user = await auth_service.creer_compte_prive(
                    db, email=email, mot_de_passe=mdp, nom=os.environ.get("ADMIN_NOM", "Admin"),
                    prenom=os.environ.get("ADMIN_PRENOM", "Système"), postnom=None, role=RoleCode.ADMIN)
                print(f"Admin créé : {user.email}")
            except HTTPException as e:
                print(f"Admin ignoré : {e.detail}")
        else:
            print("ADMIN_EMAIL / ADMIN_PASSWORD absents : aucun admin créé")
    cles = ("ANNEE_LIBELLE", "ANNEE_DEBUT", "ANNEE_FIN", "ANNEE_FIN_S1", "ANNEE_DEBUT_S2")
    if all(os.environ.get(k) for k in cles):
        v = {k: os.environ[k] for k in cles}
        await initialiser_annee.main(v["ANNEE_LIBELLE"], *(date.fromisoformat(v[k]) for k in cles[1:]))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
