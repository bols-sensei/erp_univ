"""Mécanisme de branchement des modules sur le noyau.

Un module = un package `app/modules/<nom>/` dont le `__init__.py` expose une variable `module`
(instance de `ModuleErp`). Il suffit d'ajouter son nom dans MODULES_ACTIFS pour l'activer :
AUCUNE modification du code des autres modules ni de main.py n'est nécessaire.
"""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from importlib import import_module

from fastapi import APIRouter
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings


# État des tâches de fond (dernière exécution / erreur), affiché dans l'aperçu administrateur
ETAT_TACHES: dict[str, dict] = {}


@dataclass(frozen=True)
class RoleDef:
    """Rôle que le module apporte à l'ERP."""
    code: str
    libelle: str
    description: str = ""
    creable_par_admin: bool = False   # l'administrateur peut créer des comptes de ce rôle (écran Comptes)


@dataclass(frozen=True)
class CarteModule:
    """Carte du module sur l'écran d'accueil « Modules » : où mène-t-elle selon le rôle de la personne.
    `routes` = ((code_rôle, "#/route"), …) ; un rôle absent de la liste ne voit PAS la carte (ex. un professeur
    n'a pas la carte Paiements). Si la personne a plusieurs rôles, le premier de ROLES_PRIORITE qui correspond décide."""
    titre: str
    description: str
    icone: str
    routes: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class TachePeriodique:
    """Tâche de fond d'un module, exécutée toutes les `intervalle_s` secondes (doit être IDEMPOTENTE :
    plusieurs workers peuvent l'exécuter en parallèle)."""
    nom: str
    intervalle_s: int
    fonction: Callable[[AsyncSession], Awaitable[None]]


@dataclass(frozen=True)
class ModuleErp:
    nom: str                      # identifiant technique, ex. "presence"
    prefixe: str                  # préfixe d'URL, ex. "/api/presence"
    router: APIRouter
    modeles: str                  # chemin du package de modèles, ex. "app.modules.presence.models"
    roles: tuple[RoleDef, ...] = field(default_factory=tuple)
    description: str = ""
    taches: tuple[TachePeriodique, ...] = field(default_factory=tuple)
    cartes: tuple[CarteModule, ...] = field(default_factory=tuple)

ROLES_PRIORITE = ("admin", "section", "caissier", "professeur", "etudiant")
ROLES_CREABLES_BASE = frozenset({"section", "admin"})


def charger_modules() -> list[ModuleErp]:
    """Importe dynamiquement chaque module actif (et donc ses modèles)."""
    modules: list[ModuleErp] = []
    for nom in settings.MODULES_ACTIFS:
        paquet = import_module(f"app.modules.{nom}")
        module: ModuleErp = getattr(paquet, "module")
        import_module(module.modeles)
        modules.append(module)
    return modules


def roles_creables() -> set[str]:
    """Rôles dont l'administrateur peut créer les comptes : section, admin + ceux que les modules actifs autorisent."""
    return set(ROLES_CREABLES_BASE) | {r.code for m in charger_modules() for r in m.roles if r.creable_par_admin}


def cartes_pour(codes_roles: set[str]) -> list[dict]:
    """Cartes des modules actifs visibles par ces rôles, avec la route propre au rôle prioritaire."""
    res = []
    for m in charger_modules():
        for c in m.cartes:
            routes = dict(c.routes)
            role = next((r for r in ROLES_PRIORITE if r in codes_roles and r in routes), None)
            if role:
                res.append({"module": m.nom, "titre": c.titre, "description": c.description, "icone": c.icone, "route": routes[role]})
    return res


def charger_modeles() -> None:
    """Enregistre tous les modèles (noyau + modules actifs) dans Base.metadata — utilisé par Alembic."""
    import_module("app.core.models")
    charger_modules()


async def synchroniser_roles(session: AsyncSession, modules: list[ModuleErp]) -> None:
    """Crée en base les rôles déclarés par les modules (idempotent)."""
    from app.core.models import ROLES_NOYAU, Role

    # Rôles du noyau (étudiant, professeur, section, admin)
    for code, (libelle, description) in ROLES_NOYAU.items():
        await session.execute(
            insert(Role).values(code=code.value, libelle=libelle, description=description, module=None)
            .on_conflict_do_nothing(index_elements=["code"])
        )
    # Rôles additionnels apportés par les modules (ex. « caissier »)
    for mod in modules:
        for r in mod.roles:
            await session.execute(
                insert(Role)
                .values(code=r.code, libelle=r.libelle, description=r.description, module=mod.nom)
                .on_conflict_do_nothing(index_elements=["code"])
            )
    await session.commit()
