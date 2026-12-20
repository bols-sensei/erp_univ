"""Création à la demande des profils métier (professeur, étudiant) greffés sur les utilisateurs du noyau."""
import uuid

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.models import Classe, EtudiantProfil, ProfesseurProfil, ProfesseurSection

PALETTE = ["#2563EB", "#16A34A", "#EA580C", "#9333EA", "#DB2777", "#0891B2", "#CA8A04", "#4F46E5"]


async def assurer_profil_professeur(db: AsyncSession, utilisateur_id: uuid.UUID) -> None:
    await db.execute(insert(ProfesseurProfil).values(utilisateur_id=utilisateur_id).on_conflict_do_nothing())


async def assurer_profil_etudiant(db: AsyncSession, user: Utilisateur, classe: Classe) -> None:
    """Profil d'un seul étudiant (utilisé au pointage : requête minimale sous forte charge)."""
    await db.execute(insert(EtudiantProfil).values(
        utilisateur_id=user.id, classe_id=classe.id, identite_conforme=user.est_verifie).on_conflict_do_nothing())


async def assurer_profils_etudiants(db: AsyncSession, classe: Classe) -> None:
    """Crée en une requête les profils manquants de tous les étudiants de la classe (INSERT ... SELECT)."""
    source = select(Utilisateur.id, literal(classe.id), Utilisateur.est_verifie).where(
        Utilisateur.classe_salle_id == classe.classe_salle_id,
        Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value),
    )
    await db.execute(
        insert(EtudiantProfil)
        .from_select(["utilisateur_id", "classe_id", "identite_conforme"], source, include_defaults=False)
        .on_conflict_do_nothing(index_elements=["utilisateur_id"])
    )


async def affecter_professeur(db: AsyncSession, professeur_id: uuid.UUID, section_id: uuid.UUID, couleur: str | None = None) -> str:
    """Affecte un professeur à une section (crée son profil si besoin) et retourne la couleur de cette affectation.
    Sans couleur imposée, la prochaine couleur libre de la palette est choisie."""
    await assurer_profil_professeur(db, professeur_id)
    existante = await db.scalar(select(ProfesseurSection.couleur).where(
        ProfesseurSection.professeur_id == professeur_id, ProfesseurSection.section_id == section_id))
    if existante is None:
        nb = await db.scalar(select(func.count()).select_from(ProfesseurSection).where(ProfesseurSection.professeur_id == professeur_id)) or 0
        couleur = couleur or PALETTE[nb % len(PALETTE)]
        await db.execute(insert(ProfesseurSection).values(professeur_id=professeur_id, section_id=section_id, couleur=couleur))
        return couleur
    if couleur and couleur != existante:
        await db.execute(update(ProfesseurSection).where(ProfesseurSection.professeur_id == professeur_id, ProfesseurSection.section_id == section_id)
                         .values(couleur=couleur, est_actif=True))
        return couleur
    return existante
