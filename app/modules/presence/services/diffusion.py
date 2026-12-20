"""Qui prévenir ? Destinataires d'une classe ou d'une section (étudiants actifs, professeurs affectés)."""
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.models import Classe, Cours, ProfesseurSection


async def ids_etudiants(db: AsyncSession, classes: Iterable[Classe]) -> list[uuid.UUID]:
    salles = [c.classe_salle_id for c in classes]
    if not salles:
        return []
    return list((await db.execute(select(Utilisateur.id).where(
        Utilisateur.classe_salle_id.in_(salles), Utilisateur.est_actif.is_(True),
        Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)))).scalars().all())


async def ids_professeurs_section(db: AsyncSession, section_id: uuid.UUID) -> list[uuid.UUID]:
    return list((await db.execute(select(ProfesseurSection.professeur_id).join(Utilisateur, Utilisateur.id == ProfesseurSection.professeur_id)
                                  .where(ProfesseurSection.section_id == section_id, ProfesseurSection.est_actif.is_(True),
                                         Utilisateur.est_actif.is_(True)))).scalars().all())


async def ids_professeurs_classe(db: AsyncSession, classe_id: uuid.UUID) -> list[uuid.UUID]:
    """Professeurs qui enseignent au moins un cours de la classe."""
    return list((await db.execute(select(Cours.professeur_id).where(Cours.classe_id == classe_id, Cours.professeur_id.is_not(None))
                                  .distinct())).scalars().all())
