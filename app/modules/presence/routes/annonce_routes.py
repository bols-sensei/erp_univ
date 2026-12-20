"""Annonces : la Section publie (étudiants et/ou professeurs d'une section ou d'une classe), chacun lit les siennes."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import auditer
from app.core.dependencies import Perimetre, get_current_user, get_db, get_perimetre_section, perimetre_de
from app.core.models import RoleCode, Utilisateur
from app.core.notifications import notifier
from app.modules.presence.enums import CibleAnnonce
from app.modules.presence.models import Annonce, Classe, Cours, ProfesseurSection, Section
from app.modules.presence.schemas import AnnonceCreate, AnnonceRead
from app.modules.presence.services import diffusion
from app.modules.presence.services.contexte import annee_courante, classe_de_salle

router = APIRouter(prefix="/annonces", tags=["annonces"])
_Auteur = aliased(Utilisateur)


def _lecture(ligne, nb: int | None = None) -> AnnonceRead:
    a, code, classe, prenom, nom = ligne
    return AnnonceRead(id=a.id, section_code=code, classe_nom=classe, cible=a.cible, titre=a.titre, message=a.message,
                       auteur_nom=" ".join(x for x in (prenom, nom) if x) or None, created_at=a.created_at, nb_destinataires=nb)


def _requete():
    return (select(Annonce, Section.code, Classe.nom, _Auteur.prenom, _Auteur.nom).join(Section, Section.id == Annonce.section_id)
            .outerjoin(Classe, Classe.id == Annonce.classe_id).outerjoin(_Auteur, _Auteur.id == Annonce.auteur_id))


@router.post("", response_model=AnnonceRead, status_code=status.HTTP_201_CREATED)
async def publier(data: AnnonceCreate, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)):
    if not p.autorise(data.section_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section introuvable")
    classes: list[Classe] = []
    classe = None
    annee = await annee_courante(db)
    if data.classe_id:
        classe = await db.get(Classe, data.classe_id)
        if classe is None or classe.section_id != data.section_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Classe introuvable dans cette section")
        classes = [classe]
    elif annee:
        classes = list((await db.execute(select(Classe).where(Classe.section_id == data.section_id, Classe.annee_id == annee.id))).scalars().all())
    destinataires: list[uuid.UUID] = []
    if data.cible in (CibleAnnonce.ETUDIANTS, CibleAnnonce.TOUS):
        destinataires += await diffusion.ids_etudiants(db, classes)
    if data.cible in (CibleAnnonce.PROFESSEURS, CibleAnnonce.TOUS):
        destinataires += (await diffusion.ids_professeurs_classe(db, classe.id)) if classe else (await diffusion.ids_professeurs_section(db, data.section_id))
    a = Annonce(section_id=data.section_id, classe_id=data.classe_id, auteur_id=p.user.id, cible=data.cible,
                titre=data.titre.strip(), message=data.message.strip())
    db.add(a)
    await db.flush()
    nb = await notifier(db, destinataires, "annonce", a.titre, a.message, "#/annonces")
    auditer(db, p.user, "annonce.publiee", cible_type="annonce", cible_id=a.id, details={"destinataires": nb, "cible": a.cible.value})
    await db.commit()
    ligne = (await db.execute(_requete().where(Annonce.id == a.id).execution_options(populate_existing=True))).one()
    return _lecture(ligne, nb)


@router.get("", response_model=list[AnnonceRead])
async def lister(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), user: Utilisateur = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)):
    """Section/administrateur : annonces de leur périmètre. Étudiant/professeur : celles qui les concernent."""
    codes = set(user.codes_roles)
    q = _requete()
    if codes & {RoleCode.SECTION.value, RoleCode.ADMIN.value}:
        q = q.where((await perimetre_de(db, user)).condition(Annonce.section_id))
    elif RoleCode.ETUDIANT.value in codes:
        annee = await annee_courante(db)
        classe = await classe_de_salle(db, user.classe_salle_id, annee.id) if annee and user.classe_salle_id else None
        if classe is None:
            return []
        q = q.where(Annonce.section_id == classe.section_id, Annonce.cible.in_([CibleAnnonce.ETUDIANTS, CibleAnnonce.TOUS]),
                    or_(Annonce.classe_id.is_(None), Annonce.classe_id == classe.id))
    elif RoleCode.PROFESSEUR.value in codes:
        sections = select(ProfesseurSection.section_id).where(ProfesseurSection.professeur_id == user.id, ProfesseurSection.est_actif.is_(True))
        enseignees = select(Cours.classe_id).where(Cours.professeur_id == user.id)
        q = q.where(Annonce.section_id.in_(sections), Annonce.cible.in_([CibleAnnonce.PROFESSEURS, CibleAnnonce.TOUS]),
                    or_(Annonce.classe_id.is_(None), Annonce.classe_id.in_(enseignees)))
    else:
        return []
    lignes = (await db.execute(q.order_by(Annonce.created_at.desc()).limit(limit).offset(offset))).all()
    return [_lecture(l) for l in lignes]


@router.delete("/{annonce_id}", status_code=status.HTTP_204_NO_CONTENT)
async def supprimer(annonce_id: uuid.UUID, p: Perimetre = Depends(get_perimetre_section), db: AsyncSession = Depends(get_db)) -> Response:
    a = await db.get(Annonce, annonce_id)
    if a is None or not p.autorise(a.section_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Annonce introuvable")
    await db.delete(a)
    auditer(db, p.user, "annonce.supprimee", cible_type="annonce", cible_id=annonce_id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
