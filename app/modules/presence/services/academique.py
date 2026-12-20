"""Situation académique d'un étudiant (classe, niveau, section, année courante), fournie au noyau pour les autres modules."""
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.academique import ProfilEtudiant
from app.core.models import Role, RoleCode, Utilisateur
from app.modules.presence.models import Classe, Section
from app.modules.presence.services.contexte import annee_courante


def _nom_complet(u: Utilisateur) -> str:
    return " ".join(x for x in (u.nom, u.postnom, u.prenom) if x)


class FournisseurAcademiqueBDD:
    async def _requete(self, db: AsyncSession):
        annee = await annee_courante(db)
        annee_id = annee.id if annee else uuid.UUID(int=0)
        q = (select(Utilisateur, Classe.nom, Classe.niveau, Classe.section_id, Section.code)
             .outerjoin(Classe, and_(Classe.classe_salle_id == Utilisateur.classe_salle_id, Classe.annee_id == annee_id))
             .outerjoin(Section, Section.id == Classe.section_id)
             .where(Utilisateur.roles.any(Role.code == RoleCode.ETUDIANT.value)))
        return q, (annee.libelle if annee else None)

    @staticmethod
    def _profil(ligne, annee: str | None) -> ProfilEtudiant:
        u, classe, niveau, section_id, section_code = ligne
        return ProfilEtudiant(utilisateur_id=u.id, nom_complet=_nom_complet(u), email=u.email, classe_nom=classe,
                              niveau=niveau.value if niveau is not None else None, section_id=section_id,
                              section_code=section_code, annee_libelle=annee)

    async def profil(self, db: AsyncSession, utilisateur_id: uuid.UUID) -> ProfilEtudiant | None:
        q, annee = await self._requete(db)
        ligne = (await db.execute(q.where(Utilisateur.id == utilisateur_id))).first()
        return self._profil(ligne, annee) if ligne else None

    async def rechercher(self, db: AsyncSession, q_texte: str, limite: int = 20) -> list[ProfilEtudiant]:
        q, annee = await self._requete(db)
        motif = f"%{q_texte.strip()}%"
        lignes = (await db.execute(q.where(Utilisateur.est_actif.is_(True),
                                           or_(Utilisateur.nom.ilike(motif), Utilisateur.postnom.ilike(motif),
                                               Utilisateur.prenom.ilike(motif), Utilisateur.email.ilike(motif)))
                                   .order_by(Utilisateur.nom, Utilisateur.prenom).limit(limite))).all()
        return [self._profil(l, annee) for l in lignes]
